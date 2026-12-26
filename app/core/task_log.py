# -*- coding: utf-8 -*-
"""任务级日志：按任务把模块日志与任务窗口日志写入工作夹根目录的 LOG 子夹。

布局与生命周期：
- 每个实际开始运行的任务（设置「任务日志」开启时）在
  ``<Workspace.dir>/LOG/<YYYYMMDD-HHMMSS>.log`` 新建一份日志，与
  ``01_音频提取``…``10_封装输出`` 同级；每次运行新建文件，不限数量、
  不自动清理（``Workspace.clean_temp()`` 不会触碰 LOG 目录）；
- 设置仅在任务真正开始（TaskManager._start）时读取并固定到该次运行，
  运行中切换开关不影响已在跑的任务；
- 关闭开关时不创建任务日志；任务相关模块日志无论开关是否开启都
  不写入启动日志（关闭时仅丢弃，界面/窗口日志仍照常显示）；全局
  logger（i18n、updater、部署日志 ``esubdub.deploy`` 等）始终只写
  启动日志。

路由方式：
- 任务相关固定 logger（见 ``TASK_LOGGER_PREFIXES``）在任务日志激活期间
  经 root 上的任务 FileHandler 写入任务文件；启动日志 FileHandler 始终
  拒绝任务相关 logger，避免任务日志（以及关闭开关时的推理/流水线
  诊断）混入 ``startup`` 文件；
- 任务窗口日志经 ``append_window_log`` 直接写入当前任务文件（带
  ``[HH:mm:ss]`` 时间戳，前缀完整日期时间），不经 root 广播。
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# 任务相关模块 logger（精确名或子 logger 前缀）：任务日志激活时写入
# 任务日志；无论开关是否开启、会话是否激活，都禁止写入启动日志。
# 注意：所有会在任务执行期间输出诊断的模块 logger 都要列入（如
# sleep_guard 的防休眠生效/解除），其余全局 logger 仍写启动日志。
TASK_LOGGER_PREFIXES: tuple[str, ...] = (
    "app.core.runner",
    "app.core.sleep_guard",
    "app.core.tts_runner",
    "app.core.langid_util",
    "app.pipeline.asr",
    "app.pipeline.mix",
    "app.pipeline.ml_client",
    "app.pipeline.mux",
    "app.pipeline.subtitle",
    "app.pipeline.translate",
    "app.pipeline.tts",
    "app.pipeline.voice_pick",
    "app.pipeline.llm_engine",
    "app.pipeline.ref_separate",
)

# 任务窗口日志专用记录名（不经 root 广播，直接投递给任务 FileHandler）
_WINDOW_LOGGER = "esubdub.task.window"


def is_task_logger(name: str) -> bool:
    """logger 名称是否属于任务相关固定 logger（含子 logger）。"""
    return any(
        name == prefix or name.startswith(prefix + ".")
        for prefix in TASK_LOGGER_PREFIXES
    )


@dataclass
class _Session:
    """一次任务运行的日志会话。"""

    task_id: str
    path: Path
    handler: logging.FileHandler


_lock = threading.RLock()
_sessions: dict[str, _Session] = {}
_active: Optional[_Session] = None
_startup_handlers: list[logging.Handler] = []


class _TaskFileFilter(logging.Filter):
    """只允许任务相关 logger（或窗口专用记录）在会话激活时进入任务文件。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if _active is None:
            return False
        if record.name == _WINDOW_LOGGER:
            return True
        return is_task_logger(record.name)


class _StartupSuppressFilter(logging.Filter):
    """始终阻止任务相关 logger（及窗口记录）写入启动日志。

    任务日志未激活（开关关闭或任务已结束）时这些记录不再落入
    startup 文件；任务日志激活时由任务 FileHandler 单独接收。
    """

    def filter(self, record: logging.LogRecord) -> bool:
        return not (
            record.name == _WINDOW_LOGGER or is_task_logger(record.name)
        )


class _TaskLogFormatter(logging.Formatter):
    """任务日志格式：普通记录带级别与完整时间，窗口日志带面板时间戳。"""

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        if record.name == _WINDOW_LOGGER:
            text = f"{self.formatTime(record, self.datefmt)} {record.getMessage()}"
            if record.exc_info:
                text += "\n" + self.formatException(record.exc_info)
            return text
        return super().format(record)


def register_startup_handler(handler: logging.Handler) -> None:
    """登记启动日志 FileHandler 并加装任务日志隔离过滤器（幂等）。"""
    if handler is None:
        return
    with _lock:
        if any(h is handler for h in _startup_handlers):
            return
        handler.addFilter(_StartupSuppressFilter())
        _startup_handlers.append(handler)


def _ensure_startup_filters() -> None:
    """兜底扫描 root 上已有的 startup*.log FileHandler 并登记。"""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if not isinstance(handler, logging.FileHandler):
            continue
        if _active is not None and handler is _active.handler:
            continue
        name = Path(getattr(handler, "baseFilename", "") or "").name
        if name.startswith("startup") and name.endswith(".log"):
            register_startup_handler(handler)


def _close_session_locked(session: _Session) -> None:
    """移除并关闭会话 FileHandler（调用方须持有 _lock）。"""
    global _active
    root = logging.getLogger()
    root.removeHandler(session.handler)
    try:
        session.handler.close()
    except Exception:
        pass
    if _active is session:
        _active = None
    if _sessions.get(session.task_id) is session:
        _sessions.pop(session.task_id, None)


def begin_session(task_id: str, workspace_dir: str | Path) -> Optional[Path]:
    """为 task_id 开启任务日志（读取 persist_task_log 开关）。

    返回新建日志文件路径；开关关闭或创建失败返回 None（静默降级，
    不影响任务执行）。同一秒内已有同名文件时递增秒数直到可用文件名。
    """
    global _active
    try:
        from app.core.i18n import get_setting

        enabled = bool(get_setting("persist_task_log", False))
    except Exception:
        enabled = False
    if not enabled:
        return None

    with _lock:
        if _active is not None:
            _close_session_locked(_active)
        old = _sessions.get(task_id)
        if old is not None:
            _close_session_locked(old)

        log_dir = Path(workspace_dir) / "LOG"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            base = datetime.now().replace(microsecond=0)
            path: Optional[Path] = None
            for offset in range(3600):
                stamp = (base + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S")
                candidate = log_dir / f"{stamp}.log"
                try:
                    # 独占创建防覆盖同秒已有日志；FileHandler 随后追加打开
                    with open(candidate, "x", encoding="utf-8"):
                        pass
                    path = candidate
                    break
                except FileExistsError:
                    continue
            if path is None:
                return None

            handler = logging.FileHandler(path, mode="a", encoding="utf-8")
            handler.setFormatter(_TaskLogFormatter())
            handler.setLevel(logging.INFO)
            handler.addFilter(_TaskFileFilter())
            session = _Session(task_id=task_id, path=path, handler=handler)
            _sessions[task_id] = session
            _active = session
            logging.getLogger().addHandler(handler)
            _ensure_startup_filters()
            return path
        except Exception:
            # 日志设施故障绝不阻塞任务：清理可能的半成品
            session = _sessions.get(task_id)
            if session is not None:
                _close_session_locked(session)
            return None


def finish_session(task_id: str) -> None:
    """任务终态：关闭该任务的任务日志并恢复启动日志分流。"""
    with _lock:
        session = _sessions.get(task_id)
        if session is not None:
            _close_session_locked(session)


def close_all() -> None:
    """应用退出兜底：关闭全部任务日志会话。"""
    with _lock:
        for session in list(_sessions.values()):
            _close_session_locked(session)


def is_active(task_id: str | None = None) -> bool:
    """当前是否有激活的任务日志（或指定 task_id 的会话是否激活）。"""
    if _active is None:
        return False
    if task_id is None:
        return True
    return _active.task_id == task_id


def session_path(task_id: str) -> Optional[Path]:
    """返回指定任务当前会话的日志路径（无则 None）。"""
    with _lock:
        session = _sessions.get(task_id)
        return session.path if session is not None else None


def append_window_log(task_id: str, message: str) -> bool:
    """把任务窗口显示的一行日志写入该任务日志（带时间戳）。

    仅在该任务为当前激活会话时写入；返回是否写入成功。未命中时调用方
    （任务窗口）负责暂存，待任务真正启动后再补写。
    """
    if not task_id:
        return False
    with _lock:
        session = _sessions.get(task_id)
        if session is None or _active is not session:
            return False
        try:
            record = logging.LogRecord(
                _WINDOW_LOGGER,
                logging.INFO,
                __file__,
                0,
                "[%s] %s",
                (time.strftime("%H:%M:%S"), message),
                None,
            )
            session.handler.handle(record)
            return True
        except Exception:
            return False


def append_diagnostic(task_id: str, title: str, lines: list[str]) -> None:
    """向任务日志写入一段诊断信息（每条带时间戳）。"""
    append_window_log(task_id, f"=== {title} ===")
    for line in lines:
        append_window_log(task_id, str(line))
