# -*- coding: utf-8 -*-
"""翻译结果人工校对对话框。

逐句核对译文：编辑译文、查看预估朗读匹配提示，并可试听原句人声。
译文列右侧提供每行多步撤销；右侧“在线大模型优化提示词”面板可复制
当前译文 JSON（跳过已标记删除的句子）交在线大模型优化后粘贴回填。
原文/译文列自动换行、行高随内容自适应。Segment 采用鸭子类型，与
app.core.segment.Segment 完全兼容。
"""

from __future__ import annotations

import json
import os

from PySide6.QtCore import (
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QRect,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QFontMetrics, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.core.ai_prompt import extract_json_value, match_ai_items
from app.core.i18n import tr
from app.ui.style import table_qss, tokens
from app.ui.widgets.ai_prompt_panel import AiPromptPanel
from app.ui.widgets.audio_player import AudioPlayerBar


def _row_colors() -> dict:
    """表格行文本 / 背景颜色（按当前主题取令牌，深浅色都清晰）。"""
    c = tokens()
    return {
        "normal": QColor(c["row_text"]),
        "deleted": QColor(c["row_text_deleted"]),
        "bg_normal": QColor(c["row_bg"]),
        "bg_deleted": QColor(c["row_bg_deleted"]),
    }

# 行高自适应：最小行高与原文/译文换行内容上下的留白
_MIN_ROW_HEIGHT = 42
_CELL_V_PAD = 8
# 译文编辑框（QPlainTextEdit）边框 + 文档边距等固定附加高度
_EDITOR_CHROME = 12


def _fmt_time(seconds: float) -> str:
    """秒 → "分:秒.十分位"（如 83.46 → "01:23.4"）。"""
    if seconds < 0:
        seconds = 0.0
    minutes = int(seconds // 60)
    return f"{minutes:02d}:{seconds - minutes * 60:04.1f}"


def _extract_clip(audio_wav: str, start: float, end: float) -> "str | None":
    """用 ffmpeg 从整条音轨切取 [start, end) 片段到临时 wav，失败返回 None。"""
    if not audio_wav or not os.path.isfile(audio_wav):
        return None
    # 延迟导入：与 asr_review_dialog 保持各自独立实现
    import subprocess
    import tempfile

    from app.core.ffmpeg import get_ffmpeg_path

    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        return None
    duration = max(end - start, 0.05)
    fd, tmp_path = tempfile.mkstemp(prefix="subdub_clip_", suffix=".wav")
    os.close(fd)
    cmd = [
        ffmpeg,
        "-ss", f"{start:.3f}",
        "-i", audio_wav,
        "-t", f"{duration:.3f}",
        "-y", tmp_path,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0 and os.path.isfile(tmp_path) and os.path.getsize(tmp_path) > 44:
        return tmp_path
    try:
        os.remove(tmp_path)
    except OSError:
        pass
    return None


def _estimate_match(text: str, duration: float, target_lang: str) -> "tuple[str, str, str]":
    """粗略估算译文朗读时长与句子可容时长的匹配情况。

    中文≈4.5 字/秒，其他语言≈12 音节/秒；预估朗读时长偏离可容时长
    超过 ±30% 时提示偏长/偏短。返回 (状态文本, 前景色, 提示文本)。
    """
    text = text.strip()
    if not text or duration <= 0:
        return (tr("translation_review.match_pending"), "#9CA3AF", "")
    rate = 4.5 if "中" in target_lang else 12.0
    estimated = len(text) / rate
    tip = tr(
        "translation_review.match_tip",
        chars=len(text),
        estimated=estimated,
        duration=duration,
    )
    if estimated > duration * 1.3:
        return (tr("translation_review.match_long"), "#D97706", tip)
    if estimated < duration * 0.7:
        return (tr("translation_review.match_short"), "#2563EB", tip)
    return (tr("translation_review.match_ok"), "#059669", tip)


class TranslationReviewDialog(QDialog):
    """翻译校对对话框：编辑即时回写 Segment，确认后 get_result() 返回原列表。"""

    def __init__(
        self,
        segments: list,
        source_lang: str = "英语",
        target_lang: str = "中文",
        audio_wav: str = "",
        parent=None,
        media_name: str = "",
    ) -> None:
        super().__init__(parent)
        self._segments = segments  # 直接持有原列表，就地修改
        self._source_lang = source_lang
        self._target_lang = target_lang
        self._audio_wav = audio_wav or ""
        self._media_name = media_name or ""
        self._clip_cache: "dict[tuple[float, float], str]" = {}
        self._editors: list[QPlainTextEdit] = []
        # 每行撤销历史（方案 A：按修改历史逐步回退）：
        # _undo_history[row] 存放该行被覆盖前的译文；手动编辑按“一次编辑
        # 动作”入栈，应用大模型结果按一次入栈。
        self._undo_buttons: list[QPushButton] = []
        self._undo_history: list[list[str]] = [[] for _ in segments]
        self._committed_text: list[str] = [
            str(getattr(seg, "target_text", "") or "") for seg in segments
        ]
        self._pending_baseline: list[str | None] = [None for _ in segments]
        self._suspend_history = False
        self._suppress_selection_audio = False

        self.setWindowTitle(tr("translation_review.title"))
        # 右侧新增优化面板：默认尺寸兼顾常见 1366×768 屏幕（含标题栏）
        self.resize(1280, 700)
        self.setMinimumSize(1040, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # 主内容区：左侧表格/试听，右侧在线大模型优化面板；底部按钮行
        # 保持整行在分割器下方。
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(10)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        # 顶部：标题 + 统计
        title_row = QHBoxLayout()
        title = QLabel(
            tr("translation_review.heading", source=source_lang, target=target_lang)
        )
        title.setObjectName("sectionTitle")
        self._stats_label = QLabel("")
        self._stats_label.setStyleSheet("color: #6B7280;")
        title_row.addWidget(title)
        title_row.addStretch(1)
        title_row.addWidget(self._stats_label)
        left_layout.addLayout(title_row)

        # 主表格：译文列右侧新增“撤销”列（0 序号 / 1 时间 / 2 说话人 /
        # 3 原文 / 4 译文 / 5 撤销 / 6 时长 / 7 匹配）
        self._table = QTableWidget(len(self._segments), 8, self)
        self._table.setHorizontalHeaderLabels(
            [
                tr("translation_review.column_index"),
                tr("translation_review.column_time"),
                tr("translation_review.column_speaker"),
                tr("translation_review.column_source"),
                tr("translation_review.column_target"),
                tr("common.undo"),
                tr("translation_review.column_duration"),
                tr("translation_review.column_match"),
            ]
        )
        self._table.setStyleSheet(table_qss())
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(_MIN_ROW_HEIGHT)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setWordWrap(True)
        if self._audio_wav:
            self._table.itemSelectionChanged.connect(self._on_selection_changed)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for col, width in (
            (0, 46), (1, 130), (2, 70), (5, 72), (6, 64), (7, 96)
        ):
            self._table.setColumnWidth(col, width)
        left_layout.addWidget(self._table, stretch=1)

        # 列宽变化（拖拽或窗口缩放）后重算各行的换行行高；拖拽过程中
        # sectionResized 触发频繁，用单发定时器合并
        self._height_timer = QTimer(self)
        self._height_timer.setSingleShot(True)
        self._height_timer.setInterval(40)
        self._height_timer.timeout.connect(self._update_all_row_heights)
        header.sectionResized.connect(lambda *_: self._height_timer.start())

        # 底部试听条（audio_wav 为空时保持禁用）
        self._player = AudioPlayerBar(self)
        left_layout.addWidget(self._player)

        splitter.addWidget(left)

        # 右侧：在线大模型优化提示词面板
        self._ai_panel = AiPromptPanel(
            intro_text=self._default_intro(),
            prompt_text=tr("ai_panel.prompt_default"),
        )
        self._ai_panel.copy_requested.connect(self._on_ai_copy)
        self._ai_panel.apply_requested.connect(self._on_ai_apply)
        splitter.addWidget(self._ai_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([900, 360])
        layout.addWidget(splitter, stretch=1)

        # 按钮行（取消/确认按钮与行为保持原样，整行位于分割器下方）
        button_row = QHBoxLayout()
        button_row.addStretch(1)
        cancel_button = QPushButton(tr("common.cancel"))
        cancel_button.clicked.connect(self.reject)
        ok_button = QPushButton(tr("common.confirm"))
        ok_button.setObjectName("primaryButton")
        ok_button.clicked.connect(self.accept)
        button_row.addWidget(cancel_button)
        button_row.addWidget(ok_button)
        layout.addLayout(button_row)

        self._fill_rows()
        self._refresh_stats()
        # 首次布局完成后按最终列宽校准各行高度（Stretch 列宽此时才确定）
        QTimer.singleShot(0, self._update_all_row_heights)

    # -------------------------------------------------------------- 公开接口

    def get_result(self) -> list:
        """返回修改后的分段列表（即传入的原列表，译文已就地更新）。"""
        return self._segments

    def eventFilter(self, obj, event) -> bool:
        """译文编辑框：拦截回车键保持单行；失焦时提交一次手动编辑历史。"""
        if (
            event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            return True
        if event.type() == QEvent.Type.FocusOut and obj in self._editors:
            self._commit_pending_edit(self._editors.index(obj))
        return super().eventFilter(obj, event)

    # -------------------------------------------------------------- 内部构建

    def _fill_rows(self) -> None:
        center = Qt.AlignmentFlag.AlignCenter
        for row, seg in enumerate(self._segments):
            index_item = QTableWidgetItem(str(row + 1))
            index_item.setTextAlignment(center)
            self._table.setItem(row, 0, index_item)
            self._table.setItem(
                row, 1,
                QTableWidgetItem(
                    f"{_fmt_time(float(seg.start))} - {_fmt_time(float(seg.end))}"
                ),
            )
            self._table.setItem(row, 2, QTableWidgetItem(str(seg.spk)))
            self._table.setItem(row, 3, QTableWidgetItem(str(seg.text)))

            # 译文编辑框：自动换行、无滚动条；内容行数变化时行高自适应
            edit = QPlainTextEdit(str(seg.target_text))
            edit.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            edit.setTabChangesFocus(True)
            edit.installEventFilter(self)  # 拦截回车，避免译文插入换行
            edit.textChanged.connect(lambda r=row: self._on_target_changed(r))
            edit_holder = QWidget()
            holder_layout = QVBoxLayout(edit_holder)
            holder_layout.setContentsMargins(2, 2, 2, 2)
            holder_layout.setSpacing(0)
            holder_layout.addWidget(edit, 0, Qt.AlignmentFlag.AlignVCenter)
            self._editors.append(edit)
            self._table.setCellWidget(row, 4, edit_holder)

            # 撤销按钮：始终显示；未修改时禁用，手动/大模型改过后启用
            undo_button = QPushButton(tr("common.undo"))
            undo_button.setObjectName("undoButton")
            undo_button.setToolTip(tr("common.undo_tooltip"))
            undo_button.setEnabled(False)
            undo_button.clicked.connect(
                lambda _=False, r=row: self._on_undo_clicked(r)
            )
            self._undo_buttons.append(undo_button)
            self._table.setCellWidget(row, 5, undo_button)

            duration_item = QTableWidgetItem(f"{float(seg.duration):.1f}")
            duration_item.setTextAlignment(center)
            self._table.setItem(row, 6, duration_item)

            match_item = QTableWidgetItem()
            match_item.setTextAlignment(center)
            self._table.setItem(row, 7, match_item)

            self._apply_row_state(row)
            self._update_row_height(row)

    def _apply_row_state(self, row: int) -> None:
        """按 deleted 状态刷新整行外观，并重算匹配提示。"""
        seg = self._segments[row]
        deleted = bool(seg.deleted)
        colors = _row_colors()
        for col in (0, 1, 2, 3, 6):
            item = self._table.item(row, col)
            item.setForeground(colors["deleted"] if deleted else colors["normal"])
            item.setBackground(colors["bg_deleted"] if deleted else colors["bg_normal"])

        self._table.cellWidget(row, 4).setEnabled(not deleted)
        if 0 <= row < len(self._undo_buttons):
            self._undo_buttons[row].setEnabled(
                not deleted and bool(self._undo_history[row])
            )

        match_item = self._table.item(row, 7)
        if deleted:
            match_item.setText("—")
            match_item.setForeground(colors["deleted"])
            match_item.setToolTip(tr("translation_review.deleted_tooltip"))
        else:
            self._update_match_item(row)

    def _update_match_item(self, row: int) -> None:
        """按当前译文重算该行的预估朗读匹配提示。"""
        seg = self._segments[row]
        text, color, tip = _estimate_match(
            str(seg.target_text), float(seg.duration), self._target_lang
        )
        match_item = self._table.item(row, 7)
        match_item.setText(text)
        match_item.setForeground(QColor(color))
        match_item.setToolTip(tip)

    def _refresh_stats(self) -> None:
        """刷新顶部统计标签。"""
        total = len(self._segments)
        deleted = sum(1 for seg in self._segments if seg.deleted)
        self._stats_label.setText(
            tr("translation_review.stats", total=total, deleted=deleted)
        )

    # -------------------------------------------------------------- 行高自适应

    def _wrapped_height(self, text: str, width: int) -> int:
        """估算文本按给定宽度自动换行后所需的高度（像素）。"""
        fm = QFontMetrics(self._table.font())
        avail = max(width - 16, 30)  # 扣除单元格左右留白
        rect = fm.boundingRect(QRect(0, 0, avail, 100000), Qt.TextFlag.TextWordWrap, text)
        return rect.height()

    def _update_row_height(self, row: int) -> None:
        """按原文/译文换行后的高度调整行高，并同步译文编辑框高度。"""
        seg = self._segments[row]
        source_h = self._wrapped_height(str(seg.text), self._table.columnWidth(3))
        target_h = self._wrapped_height(
            str(seg.target_text or ""), self._table.columnWidth(4)
        )
        editor_h = target_h + _EDITOR_CHROME
        height = max(_MIN_ROW_HEIGHT, source_h + _CELL_V_PAD, editor_h + _CELL_V_PAD)
        self._table.setRowHeight(row, height)
        self._editors[row].setFixedHeight(min(editor_h, height - _CELL_V_PAD))

    def _update_all_row_heights(self) -> None:
        """按当前列宽重算全部行高（列宽变化/首次布局后调用）。"""
        for row in range(len(self._segments)):
            self._update_row_height(row)

    # -------------------------------------------------------------- 内部槽

    def _on_target_changed(self, row: int) -> None:
        """译文编辑：回写 Segment 并刷新匹配提示、行高与撤销状态。"""
        edit = self._editors[row]
        self._segments[row].target_text = edit.toPlainText()
        if not self._suspend_history and self._pending_baseline[row] is None:
            # 一次手动编辑动作：记住本次编辑开始前的已提交译文
            self._pending_baseline[row] = self._committed_text[row]
        self._update_row_height(row)
        if not self._segments[row].deleted:
            self._update_match_item(row)
        self._refresh_undo_button(row)

    # -------------------------------------------------------------- 撤销历史

    def _default_intro(self) -> str:
        return tr(
            "ai_panel.intro_default",
            media=self._media_name or tr("ai_panel.unknown_media"),
            source=self._source_lang or "—",
            target=self._target_lang or "—",
        )

    def _refresh_undo_button(self, row: int) -> None:
        if not (0 <= row < len(self._undo_buttons)):
            return
        pending = self._pending_baseline[row]
        dirty = pending is not None and pending != self._editors[row].toPlainText()
        self._undo_buttons[row].setEnabled(
            not bool(self._segments[row].deleted)
            and (bool(self._undo_history[row]) or dirty)
        )

    def _commit_pending_edit(self, row: int) -> None:
        """把该行正在进行的编辑动作提交为一步撤销历史。"""
        if not (0 <= row < len(self._pending_baseline)):
            return
        baseline = self._pending_baseline[row]
        if baseline is None:
            return
        self._pending_baseline[row] = None
        current = self._editors[row].toPlainText()
        if current != baseline:
            self._undo_history[row].append(baseline)
        self._committed_text[row] = current
        self._refresh_undo_button(row)

    def _commit_all_pending(self) -> None:
        for row in range(len(self._pending_baseline)):
            self._commit_pending_edit(row)

    def _set_target_text(self, row: int, text: str) -> None:
        """程序化写入译文（撤销/应用大模型结果），不产生新的编辑历史。"""
        edit = self._editors[row]
        if edit.toPlainText() != text:
            self._suspend_history = True
            try:
                edit.setPlainText(text)
            finally:
                self._suspend_history = False
        self._committed_text[row] = text
        self._refresh_undo_button(row)

    def _on_undo_clicked(self, row: int) -> None:
        """撤销该行上一步修改：恢复修改前译文。"""
        self._commit_pending_edit(row)
        history = self._undo_history[row]
        if not history:
            self._refresh_undo_button(row)
            return
        self._set_target_text(row, history.pop())
        self._refresh_undo_button(row)

    # -------------------------------------------------------------- 在线大模型优化

    def _export_items(self) -> list[dict]:
        """导出当前表格的翻译 JSON（跳过已标记删除的行，保留空译文行）。"""
        items = []
        for row, seg in enumerate(self._segments):
            if bool(getattr(seg, "deleted", False)):
                continue
            items.append({
                "id": row + 1,
                "spk": str(getattr(seg, "spk", "")),
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": str(getattr(seg, "text", "") or ""),
                "target_text": str(seg.target_text or ""),
            })
        return items

    def _on_ai_copy(self) -> None:
        items = self._export_items()
        if not items:
            self._ai_panel.set_status(tr("ai_panel.nothing_to_copy"), error=True)
            return
        payload = json.dumps(items, ensure_ascii=False, indent=2)
        parts = [
            self._ai_panel.intro_text().strip(),
            self._ai_panel.prompt_text().strip(),
            f"```json\n{payload}\n```",
        ]
        QApplication.clipboard().setText(
            "\n\n".join(part for part in parts if part)
        )
        self._ai_panel.set_status(tr("ai_panel.copied"))

    def _on_ai_apply(self) -> None:
        raw = self._ai_panel.paste_text().strip()
        if not raw:
            self._ai_panel.set_status(tr("ai_panel.empty"), error=True)
            return
        try:
            data = extract_json_value(raw)
        except ValueError as exc:
            self._ai_panel.set_status(
                tr("ai_panel.invalid", error=str(exc)), error=True
            )
            return

        rows = [
            {
                "row": row,
                "id": row + 1,
                "start": float(seg.start),
                "end": float(seg.end),
                "target_text": str(seg.target_text or ""),
            }
            for row, seg in enumerate(self._segments)
            if not bool(getattr(seg, "deleted", False))
        ]
        matches = match_ai_items(data, rows)
        if not matches:
            self._ai_panel.set_status(tr("ai_panel.no_match"), error=True)
            return

        self._commit_all_pending()
        changed: list[int] = []
        for row, new_text in matches:
            old_text = self._editors[row].toPlainText()
            if new_text == old_text:
                continue
            self._undo_history[row].append(old_text)
            self._set_target_text(row, new_text)
            changed.append(row)

        self._select_rows(changed)
        if changed:
            self._ai_panel.set_status(
                tr("ai_panel.applied", matched=len(matches), changed=len(changed))
            )
        else:
            self._ai_panel.set_status(
                tr("ai_panel.no_changes", matched=len(matches))
            )

    def _select_rows(self, rows: list[int]) -> None:
        """选中所有有变化的行；临时屏蔽“选中即试听”避免自动播放。"""
        if not rows:
            return
        selection_model = self._table.selectionModel()
        if selection_model is None:
            return
        self._suppress_selection_audio = True
        try:
            selection_model.clearSelection()
            selection = QItemSelection()
            model = self._table.model()
            last_col = self._table.columnCount() - 1
            for row in rows:
                selection.select(
                    model.index(row, 0), model.index(row, last_col)
                )
            selection_model.select(
                selection,
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
            self._table.scrollTo(model.index(rows[0], 0))
        finally:
            self._suppress_selection_audio = False

    def _on_selection_changed(self) -> None:
        """选中行后：切取该句人声片段并在底部试听。"""
        if self._suppress_selection_audio:
            return
        if not self._audio_wav:
            return
        row = self._table.currentRow()
        if row < 0 or row >= len(self._segments):
            return
        seg = self._segments[row]
        start, end = float(seg.start), float(seg.end)
        key = (round(start, 3), round(end, 3))
        if key not in self._clip_cache:
            self._clip_cache[key] = _extract_clip(self._audio_wav, start, end) or ""
        clip = self._clip_cache[key]
        if clip:
            self._player.set_source(clip)
            self._player.play()
        else:
            self._player.set_source("")
