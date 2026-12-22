# -*- coding: utf-8 -*-
"""右侧“在线大模型优化提示词”面板。

纯剪贴板交互：面板只负责展示/编辑音视频介绍、提示词、粘贴区与按钮，
复制内容怎么拼、粘贴内容怎么解析/回填由所在对话框决定。08 配音复核
与 06 翻译校对共用此面板；08 通过 add_option 放入“自动重新生成”复选框。
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.i18n import tr
from app.ui.style import tokens


class AiPromptPanel(QFrame):
    """在线大模型优化面板：介绍 + 提示词 + 复制 + 粘贴 + 应用。"""

    copy_requested = Signal()
    apply_requested = Signal()

    def __init__(
        self,
        intro_text: str = "",
        prompt_text: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(7)

        title = QLabel(tr("ai_panel.title"))
        title.setObjectName("sectionTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        layout.addWidget(self._field_label(tr("ai_panel.intro_label")))
        self._intro = QPlainTextEdit(intro_text)
        self._intro.setObjectName("aiIntro")
        self._intro.setTabChangesFocus(True)
        self._intro.setFixedHeight(78)
        layout.addWidget(self._intro)

        layout.addWidget(self._field_label(tr("ai_panel.prompt_label")))
        self._prompt = QPlainTextEdit(prompt_text)
        self._prompt.setObjectName("aiPrompt")
        self._prompt.setTabChangesFocus(True)
        self._prompt.setFixedHeight(150)
        layout.addWidget(self._prompt)

        self._copy_button = QPushButton(tr("ai_panel.copy"))
        self._copy_button.setObjectName("aiActionButton")
        self._copy_button.clicked.connect(self._emit_copy)
        layout.addWidget(self._copy_button)

        layout.addWidget(self._field_label(tr("ai_panel.paste_label")))
        self._paste = QPlainTextEdit()
        self._paste.setObjectName("aiPaste")
        self._paste.setPlaceholderText(tr("ai_panel.paste_placeholder"))
        self._paste.setTabChangesFocus(True)
        self._paste.setMinimumHeight(100)
        self._paste.textChanged.connect(self._on_paste_changed)
        layout.addWidget(self._paste, stretch=1)

        # 供对话框追加选项（08 的“应用后自动重新生成”复选框）
        self._options = QVBoxLayout()
        self._options.setContentsMargins(0, 0, 0, 0)
        self._options.setSpacing(6)
        layout.addLayout(self._options)

        self._apply_button = QPushButton(tr("ai_panel.apply"))
        self._apply_button.setObjectName("aiActionButton")
        self._apply_button.clicked.connect(self._emit_apply)
        layout.addWidget(self._apply_button)

        self._status = QLabel("")
        self._status.setObjectName("aiStatus")
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(24)
        layout.addWidget(self._status)

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("aiFieldLabel")
        return label

    # -------------------------------------------------------------- 公开接口

    def intro_text(self) -> str:
        return self._intro.toPlainText()

    def prompt_text(self) -> str:
        return self._prompt.toPlainText()

    def paste_text(self) -> str:
        return self._paste.toPlainText()

    def add_option(self, widget: QWidget) -> None:
        """在粘贴区与应用按钮之间追加选项控件。"""
        self._options.addWidget(widget)

    def set_apply_enabled(self, enabled: bool) -> None:
        self._apply_button.setEnabled(enabled)

    def set_status(self, text: str, error: bool = False) -> None:
        self._status.setText(text)
        color = tokens()["danger_text"] if error else tokens()["viewer_path"]
        self._status.setStyleSheet(f"color: {color}; font-size: 12px;")

    # -------------------------------------------------------------- 内部槽

    def _emit_copy(self) -> None:
        self.copy_requested.emit()

    def _emit_apply(self) -> None:
        self.apply_requested.emit()

    def _on_paste_changed(self) -> None:
        # 用户重新编辑/粘贴后清掉上一次的状态提示，避免旧错误一直挂着
        if self._status.text():
            self._status.setText("")
