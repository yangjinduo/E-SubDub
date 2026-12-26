"""底部流程进度区：步骤链 + 总进度条 + 日志框。

步骤使用稳定 ID（供流程引擎调用），显示文案按当前界面语言生成；
三种任务窗口共用本面板，各自传入步骤列表（配音与字幕 10 步 /
生成字幕 6 步 / 文本转语音 4 步）。步骤完成后标签可点击
（发射 stage_clicked），用于打开对应流程的结果查看窗口。
"""

from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
)

from app.core.i18n import tr

# 处理流程步骤（顺序固定）：(步骤 ID, i18n key)
# "proofread"（文本审核）= 人工审核（审核动作并入该步骤）；
# "tts_review"（配音复核）= TTS 合成后的复核暂停点；
# 序号由列表顺序自动生成
PIPELINE_STEPS: list[tuple[str, str]] = [
    ("extract", "step.extract"),
    ("separate", "step.separate"),
    ("asr", "step.asr"),
    ("proofread", "step.proofread"),
    ("translate", "step.translate"),
    ("review_translation", "step.review_translation"),
    ("tts", "step.tts"),
    ("tts_review", "step.tts_review"),
    ("mix", "step.mix"),
    ("mux", "step.mux"),
]

# 生成字幕任务（无配音链路）的步骤：末步封装输出把 SRT 归档到 10_封装输出
SUBTITLE_PIPELINE_STEPS: list[tuple[str, str]] = [
    ("extract", "step.extract"),
    ("asr", "step.asr"),
    ("proofread", "step.proofread"),
    ("translate", "step.translate"),
    ("review_translation", "step.review_translation"),
    ("mux", "step.mux"),
]

# 生成字幕任务勾选"人声分离"后的步骤（字幕任务的默认形态）：ASR 用
# 分离出的纯人声识别，背景音较大时准确率更高
SUBTITLE_SEPARATE_PIPELINE_STEPS: list[tuple[str, str]] = [
    ("extract", "step.extract"),
    ("separate", "step.separate"),
    ("asr", "step.asr"),
    ("proofread", "step.proofread"),
    ("translate", "step.translate"),
    ("review_translation", "step.review_translation"),
    ("mux", "step.mux"),
]

# 文本转语音任务的步骤：03 语音复核 = 合成后的试听/删除/重生成暂停点；
# 末步封装输出 = 拼接复核保留句 + 转码 + SRT，成品直落 04_封装输出
TTS_PIPELINE_STEPS: list[tuple[str, str]] = [
    ("tts_text", "step.tts_text"),
    ("tts_synth", "step.tts_synth"),
    ("tts_voice_review", "step.tts_voice_review"),
    ("tts_mux", "step.tts_mux"),
]

# 步骤状态：等待 / 进行中 / 完成
STEP_PENDING = "pending"
STEP_ACTIVE = "active"
STEP_DONE = "done"


class StepChip(QLabel):
    """单个流程步骤标签，通过 stepState 动态属性切换样式。

    步骤完成后（done 态）可点击，发射 clicked 信号用于打开结果查看窗口。
    """

    clicked = Signal()

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self._state = STEP_PENDING
        self._clickable = False
        self.setProperty("stepState", STEP_PENDING)

    def set_state(self, state: str) -> None:
        """更新步骤状态（pending / active / done / disabled）。"""
        if state == self._state:
            return
        self._state = state
        self._clickable = state == STEP_DONE
        self.setProperty("stepState", state)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self._clickable
            else Qt.CursorShape.ArrowCursor
        )
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._clickable
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class PipelinePanel(QFrame):
    """底部流程进度面板。"""

    # 点击已完成的流程步骤（参数为步骤 ID），用于打开结果查看窗口
    stage_clicked = Signal(str)

    def __init__(self, steps: list | None = None, parent=None) -> None:
        """steps：本窗口的流程步骤列表 [(step_id, i18n key)]，默认配音与字幕全量步骤。"""
        super().__init__(parent)
        self.setProperty("card", True)

        title = QLabel(tr("pipeline.title"))
        title.setObjectName("sectionTitle")

        # 步骤链：步骤标签带序号（与流程子夹序号对应），之间以箭头分隔
        self._steps = steps if steps is not None else PIPELINE_STEPS
        self._chips: dict[str, StepChip] = {}
        # 日志旁路回调（任务窗口绑定：把展示的原始消息同步写入任务日志）
        self._log_sink = None
        self._steps_row = QHBoxLayout()
        self._steps_row.setContentsMargins(0, 0, 0, 0)
        self._steps_row.setSpacing(4)
        self._rebuild_steps()

        # 总进度条
        progress_row = QHBoxLayout()
        progress_row.setContentsMargins(0, 0, 0, 0)
        progress_row.setSpacing(12)
        progress_caption = QLabel(tr("pipeline.total_progress"))
        progress_caption.setStyleSheet("color: #6B7280;")
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setFormat("%p%")
        self._progress_bar.setTextVisible(False)
        progress_row.addWidget(progress_caption)
        progress_row.addWidget(self._progress_bar, 1)

        # 日志框
        self._log_box = QPlainTextEdit()
        self._log_box.setObjectName("logBox")
        self._log_box.setReadOnly(True)
        self._log_box.setMaximumBlockCount(2000)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addLayout(self._steps_row)
        layout.addLayout(progress_row)
        layout.addWidget(self._log_box, 1)

    def _rebuild_steps(self) -> None:
        """按 self._steps 重建步骤链控件（初建与 set_steps 换装共用）。"""
        while True:
            item = self._steps_row.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._chips = {}
        for index, (step_id, key) in enumerate(self._steps):
            if index > 0:
                arrow = QLabel("→")
                arrow.setObjectName("stepArrow")
                self._steps_row.addWidget(arrow, 0)
            chip = StepChip(f"{index + 1:02d} {tr(key)}")
            chip.clicked.connect(
                lambda sid=step_id: self.stage_clicked.emit(sid)
            )
            self._chips[step_id] = chip
            self._steps_row.addWidget(chip)

    # ------------------------------------------------------------------ 对外接口

    def set_steps(self, steps: list) -> None:
        """切换流程步骤列表（字幕任务"人声分离"开关切换时换装）。

        重建后各步骤回到 pending 态；调用方负责随后按任务当前进度
        重新恢复各步骤状态（_restore_pipeline）。
        """
        if steps == self._steps:
            return
        self._steps = steps
        self._rebuild_steps()

    def set_step_state(self, step_id: str, state: str) -> None:
        """设置指定步骤的状态（供流程引擎调用，参数为步骤 ID）。"""
        chip = self._chips.get(step_id)
        if chip is not None:
            chip.set_state(state)

    def set_progress(self, value: int) -> None:
        """设置总进度（0-100）。"""
        self._progress_bar.setValue(int(value))

    def set_log_sink(self, sink) -> None:
        """设置日志旁路回调：``log()`` 每次追加后以原始消息调用（可 None）。"""
        self._log_sink = sink

    def log(self, message: str, notify_sink: bool = True) -> None:
        """追加一行带时间戳的日志。

        notify_sink=False 用于把已在别处写入任务日志的消息（如 runner
        经 TaskManager 转发的日志）仅回显到界面，避免重复落盘。
        """
        timestamp = QDateTime.currentDateTime().toString("HH:mm:ss")
        self._log_box.appendPlainText(f"[{timestamp}] {message}")
        if notify_sink and self._log_sink is not None:
            try:
                self._log_sink(message)
            except Exception:
                pass

    def log_text(self) -> str:
        """当前全部日志文本（语言切换重建 UI 时保留日志）。"""
        return self._log_box.toPlainText()

    def restore_log(self, text: str) -> None:
        """恢复此前导出的日志文本。"""
        if text:
            self._log_box.setPlainText(text)
