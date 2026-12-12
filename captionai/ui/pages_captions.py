"""Captions page: the last generation, with a tone selector and rewrite."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..config import TONES
from .context import AppContext
from .widgets import CaptionCard, CopyButton, PageHeader, clear_layout
from .workers import GenerateWorker


class CaptionsPage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.worker: GenerateWorker | None = None
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(
            self.ctx.t("captions_page_title"), self.ctx.t("captions_page_sub")
        )
        root.addWidget(self.header)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        tone_label = QLabel(self.ctx.t("tone"))
        tone_label.setObjectName("Muted")
        self.tone_box = QComboBox()
        for tone in TONES:
            self.tone_box.addItem(self.ctx.tone_label(tone), tone)
        index = self.tone_box.findData(self.ctx.settings.tone)
        if index >= 0:
            self.tone_box.setCurrentIndex(index)
        self.regenerate = QPushButton(self.ctx.t("regenerate"))
        self.regenerate.setProperty("variant", "primary")
        self.copy_all = CopyButton(self.ctx.t("copy_all"))
        self.photo_label = QLabel("")
        self.photo_label.setObjectName("Muted")

        controls.addWidget(tone_label)
        controls.addWidget(self.tone_box)
        controls.addWidget(self.regenerate)
        controls.addStretch(1)
        controls.addWidget(self.photo_label)
        controls.addWidget(self.copy_all)
        root.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.list_layout = QVBoxLayout(host)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(10)
        self.scroll.setWidget(host)
        self.empty = QLabel(self.ctx.t("no_captions"))
        self.empty.setObjectName("Muted")
        self.empty.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        root.addWidget(self.empty)
        root.addWidget(self.scroll, 1)

        self.regenerate.clicked.connect(self.rewrite)
        self.tone_box.currentIndexChanged.connect(self._tone_changed)

    def _tone_changed(self) -> None:
        tone = self.tone_box.currentData()
        if tone:
            self.ctx.settings.tone = tone
            self.ctx.persist()

    def rewrite(self) -> None:
        generation = self.ctx.last_generation
        if not generation or self.worker is not None:
            return
        self._tone_changed()
        self.regenerate.setEnabled(False)
        self.regenerate.setText(self.ctx.t("generating"))
        self.worker = GenerateWorker(
            self.ctx.service, generation.info.path, generation.info, parent=self
        )
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_error)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

    def _on_finished(self) -> None:
        self.regenerate.setEnabled(True)
        self.regenerate.setText(self.ctx.t("regenerate"))
        self.worker = None

    def _on_error(self, message: str) -> None:
        self.empty.setText(f"{self.ctx.t('error')}: {message}")
        self.empty.setVisible(True)

    def _on_done(self, generation) -> None:
        self.ctx.remember(generation)
        self.show_generation(generation)

    def show_generation(self, generation) -> None:
        clear_layout(self.list_layout)
        self.empty.setText(self.ctx.t("no_captions"))
        self.empty.setVisible(False)
        self.photo_label.setText(generation.info.filename)
        for index, text in enumerate(generation.captions, start=1):
            self.list_layout.addWidget(
                CaptionCard(index, text, self.ctx.t("copy_caption"))
            )
        self.list_layout.addStretch(1)
        self.copy_all.set_payload(generation.full_text)

    def refresh(self) -> None:
        generation = self.ctx.last_generation
        if generation:
            self.show_generation(generation)
            index = self.tone_box.findData(self.ctx.settings.tone)
            if index >= 0:
                self.tone_box.blockSignals(True)
                self.tone_box.setCurrentIndex(index)
                self.tone_box.blockSignals(False)
        else:
            self.empty.setVisible(True)
            self.copy_all.set_payload("")
