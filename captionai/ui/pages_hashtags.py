"""Hashtags page: the tags of the current photo, with amount control."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..hashtags import build_hashtags, format_tags
from .context import AppContext
from .widgets import Badge, CopyButton, FlowLayout, PageHeader, clear_layout


class HashtagsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.tags: list[str] = []
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(
            self.ctx.t("hashtags_page_title"), self.ctx.t("hashtags_page_sub")
        )
        root.addWidget(self.header)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        count_label = QLabel(self.ctx.t("hashtag_count"))
        count_label.setObjectName("Muted")
        self.count = QSpinBox()
        self.count.setRange(5, 30)
        self.count.setValue(self.ctx.settings.hashtag_count)
        self.regenerate = QPushButton(self.ctx.t("regenerate"))
        self.copy_button = CopyButton(self.ctx.t("copy_tags"))
        self.copy_button.setProperty("variant", "primary")
        self.photo_label = QLabel("")
        self.photo_label.setObjectName("Muted")
        controls.addWidget(count_label)
        controls.addWidget(self.count)
        controls.addWidget(self.regenerate)
        controls.addStretch(1)
        controls.addWidget(self.photo_label)
        controls.addWidget(self.copy_button)
        root.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.grid = FlowLayout(self.host, spacing=8)
        self.grid.setContentsMargins(0, 4, 8, 4)
        self.scroll.setWidget(self.host)
        self.empty = QLabel(self.ctx.t("no_hashtags"))
        self.empty.setObjectName("Muted")
        self.empty.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        root.addWidget(self.empty)
        root.addWidget(self.scroll, 1)

        self.regenerate.clicked.connect(self.rebuild)
        self.count.valueChanged.connect(self.rebuild)

    def rebuild(self) -> None:
        generation = self.ctx.last_generation
        if not generation:
            return
        self.tags = build_hashtags(
            generation.info,
            tone=self.ctx.settings.tone,
            language=self.ctx.settings.language,
            limit=int(self.count.value()),
            extra=generation.hashtags[:1],
            seed=generation.info.path + str(self.count.value()),
        )
        generation.hashtags = list(self.tags)
        if generation.entry_id:
            self.ctx.history.update_hashtags(generation.entry_id, generation.hashtags)
        self.render()

    def render(self) -> None:
        clear_layout(self.grid)
        for tag in self.tags:
            self.grid.addWidget(Badge(f"#{tag}", muted=True))
        self.copy_button.set_payload(format_tags(self.tags))
        self.empty.setVisible(not self.tags)

    def refresh(self) -> None:
        generation = self.ctx.last_generation
        if generation:
            self.tags = list(generation.hashtags)
            self.photo_label.setText(generation.info.filename)
            self.render()
        else:
            self.empty.setVisible(True)
