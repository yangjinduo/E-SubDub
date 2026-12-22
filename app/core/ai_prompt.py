# -*- coding: utf-8 -*-
"""在线大模型优化结果的 JSON 提取与回填匹配。

面板只负责复制/粘贴，本模块负责把大模型回复（可能带修改说明、Markdown
代码块）解析成 JSON，并把每项 target_text 映射回表格行。

匹配优先级：id → start/end（0.01s 容差）→ 数量一致时按数组顺序兜底。
"""

from __future__ import annotations

import json
import re
from typing import Any

# 时间容差：按时间匹配用严格容差；校验 id 与时间是否自洽时放宽到 0.1s
_TIME_TOL = 0.01
_ID_TIME_TOL = 0.1
# 单条译文应为单行：换行/连续空白折叠为一个空格
_WS_RE = re.compile(r"\s+")
# 大模型偶尔会把数组包在对象里，兼容这些常见键名
_WRAPPER_KEYS = (
    "segments", "items", "data", "translations", "lines", "rows",
    "results", "result",
)


def normalize_target_text(value: Any) -> str:
    """校验并规范化大模型返回的译文：非空字符串、单行。"""
    if not isinstance(value, str):
        return ""
    return _WS_RE.sub(" ", value).strip()


def _unwrap_items(value: Any) -> list:
    """把数组或 {segments/items/data: [...]} 统一成 list；单条对象也接受。"""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in _WRAPPER_KEYS:
            inner = value.get(key)
            if isinstance(inner, list):
                return inner
        if "target_text" in value:
            return [value]
    return []


def _looks_like_items(value: Any) -> bool:
    """候选是否像逐句结果（列表里含带 target_text 的对象）。"""
    if isinstance(value, list):
        return any(
            isinstance(item, dict) and "target_text" in item for item in value
        )
    if isinstance(value, dict):
        # 注意：单个带 target_text 的对象不算“完整结果”，否则把数组里的
        # 最后一个对象误当成候选；单对象结果由 _unwrap_items 兼容。
        for key in _WRAPPER_KEYS:
            inner = value.get(key)
            if isinstance(inner, list) and any(
                isinstance(item, dict) and "target_text" in item for item in inner
            ):
                return True
    return False


def _iter_json_candidates(text: str):
    """扫描文本中的 [ / {，用 raw_decode 尝试解析出完整 JSON 值。"""
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch not in "[{":
            continue
        try:
            value, _end = decoder.raw_decode(text, i)
        except ValueError:
            continue
        yield value


def extract_json_value(text: str) -> Any:
    """从大模型回复中提取 JSON。

    支持：纯 JSON、Markdown 代码块、前后带修改说明的回复。多个候选中优先
    取包含 target_text 的完整结果：条目最多者优先（说明里可能引用只含
    修改项的小段 JSON），条目数相同时取更靠后的候选；都没有 target_text
    时取最后一个可解析值。
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty")
    candidates: list[Any] = []
    try:
        candidates.append(json.loads(text))
    except ValueError:
        pass
    candidates.extend(_iter_json_candidates(text))
    if not candidates:
        raise ValueError("no json")
    with_items = [c for c in candidates if _looks_like_items(c)]
    if with_items:
        best_index, best_value = max(
            enumerate(with_items),
            key=lambda pair: (len(_unwrap_items(pair[1])), pair[0]),
        )
        return best_value
    return candidates[-1]


def _as_int(value: Any) -> "int | None":
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        # 只接受整数值的浮点数（大模型偶尔输出 1.0），1.5 之类视为无效
        return int(value) if value.is_integer() else None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> "float | None":
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _row_times(row: dict) -> "tuple[float, float] | None":
    """取表格行的 (start, end) 秒数；字段缺失或非法返回 None。"""
    try:
        return float(row["start"]), float(row["end"])
    except (KeyError, TypeError, ValueError):
        return None


def _row_matches_time(row: dict, start: float, end: float, tolerance: float) -> bool:
    times = _row_times(row)
    if times is None:
        return False
    return abs(times[0] - start) <= tolerance and abs(times[1] - end) <= tolerance


def match_ai_items(items: Any, rows: list[dict]) -> list[tuple[int, str]]:
    """把大模型返回的条目匹配到表格行。

    rows 每项：{"row": 表格行号, "id": 表格序号, "start": 秒, "end": 秒,
                "target_text": 当前译文}
    返回 [(表格行号, 新译文), ...]，已去重、只含有效且能匹配的项。

    匹配顺序：先按 id（id 存在但时间明显对不上时视为序号被重排，改走
    时间匹配）→ 再按 start/end（0.01s 容差）→ 条目数与行数一致时，剩余
    条目按剩余行的先后顺序兜底。id 指向已删除/不存在的行时不会直接丢弃
    条目，仍会尝试时间匹配。
    """
    item_list = _unwrap_items(items)
    if not item_list or not rows:
        return []

    by_id = {int(row["id"]): row for row in rows}
    used: set[int] = set()  # 已匹配的表格行号
    matched: list[tuple[int, str]] = []
    pending: list[tuple[Any, str]] = []  # 暂未锚定的有效条目

    for item in item_list:
        if not isinstance(item, dict):
            continue
        new_text = normalize_target_text(item.get("target_text"))
        if not new_text:
            continue
        item_id = _as_int(item.get("id"))
        start = _as_float(item.get("start"))
        end = _as_float(item.get("end"))
        has_time = start is not None and end is not None

        row = None
        candidate = by_id.get(item_id) if item_id is not None else None
        if candidate is not None and candidate["row"] not in used:
            # id 与时间同时存在且严重不自洽：多半是被重排了序号，改按时间
            # 匹配；时间相差在 0.1s 内仍信 id（容忍大模型对时间的小幅取整）。
            if not has_time or _row_matches_time(
                candidate, start, end, _ID_TIME_TOL
            ):
                row = candidate
        if row is None and has_time:
            best = None
            best_diff = None
            for cand in rows:
                if cand["row"] in used:
                    continue
                if not _row_matches_time(cand, start, end, _TIME_TOL):
                    continue
                cand_times = _row_times(cand)
                if cand_times is None:
                    continue
                diff = abs(cand_times[0] - start) + abs(cand_times[1] - end)
                if best_diff is None or diff < best_diff:
                    best = cand
                    best_diff = diff
            row = best

        if row is None:
            pending.append((item, new_text))
            continue
        used.add(row["row"])
        matched.append((row["row"], new_text))

    # 数量一致时，未锚定的条目按剩余行的先后顺序兜底（模型可能只返回
    # target_text 或删掉了 id/时间字段）。数量不一致则不猜，避免错位。
    if pending and len(item_list) == len(rows):
        unused = [row for row in rows if row["row"] not in used]
        if len(pending) == len(unused):
            for (_item, new_text), row in zip(pending, unused):
                used.add(row["row"])
                matched.append((row["row"], new_text))

    matched.sort(key=lambda pair: pair[0])
    return matched
