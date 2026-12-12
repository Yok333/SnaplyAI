"""Batch page: many photos, one card per file."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .context import AppContext
from .widgets import IMAGE_FILTER, PageHeader, RowCard, hline
from .workers import BatchWorker


class BatchPage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.paths: list[str] = []
        self.rows: dict[str, RowCard] = {}
        self.worker: BatchWorker | None = None
        self.generations = []
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(self.ctx.t("batch_title"), self.ctx.t("batch_sub"))
        root.addWidget(self.header)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.add_button = QPushButton(self.ctx.t("add_photos"))
        self.add_button.setProperty("variant", "primary")
        self.run_button = QPushButton(self.ctx.t("run"))
        self.stop_button = QPushButton(self.ctx.t("stop"))
        self.stop_button.setProperty("variant", "danger")
        self.stop_button.setEnabled(False)
        self.export_button = QPushButton(self.ctx.t("export"))
        self.export_button.setEnabled(False)
        controls.addWidget(self.add_button)
        controls.addWidget(self.run_button)
        controls.addWidget(self.stop_button)
        controls.addStretch(1)
        controls.addWidget(self.export_button)
        root.addLayout(controls)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self.progress_label = QLabel(self.ctx.t("progress"))
        self.progress_label.setObjectName("Muted")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        progress_row.addWidget(self.progress_label)
        progress_row.addWidget(self.bar, 1)
        root.addLayout(progress_row)
        root.addWidget(hline())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.list_layout = QVBoxLayout(host)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(8)
        self.list_layout.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(host)
        self.empty = QLabel(self.ctx.t("batch_empty"))
        self.empty.setObjectName("Muted")
        self.empty.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        root.addWidget(self.empty)
        root.addWidget(self.scroll, 1)

        self.add_button.clicked.connect(self.add_photos)
        self.run_button.clicked.connect(self.run_batch)
        self.stop_button.clicked.connect(self.stop_batch)
        self.export_button.clicked.connect(self.export_results)

    def add_photos(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.ctx.t("add_photos"),
            "",
            IMAGE_FILTER,
        )
        self.add_paths(files)

    def add_paths(self, files: list[str]) -> None:
        for path in files:
            if path in self.paths or not Path(path).exists():
                continue
            self.paths.append(path)
            row = RowCard()
            row.title.setText(Path(path).name)
            row.subtitle.setText(self.ctx.t("status_waiting"))
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            image = reader.read()
            if not image.isNull():
                row.thumb.setPixmap(
                    QPixmap.fromImage(image).scaled(
                        64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                )
                row.thumb.setText("")
            else:
                row.set_thumbnail(None, Path(path).name)
            self.rows[path] = row
            self.list_layout.addWidget(row)
        self.empty.setVisible(not self.paths)
        self._set_running(self.worker is not None)

    def run_batch(self) -> None:
        if not self.paths or self.worker is not None:
            return
        for path, row in self.rows.items():
            row.subtitle.setText(self.ctx.t("status_waiting"))
        self.generations = []
        self.bar.setValue(0)
        self.worker = BatchWorker(self.ctx.service, self.paths, parent=self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_all.connect(self._on_finished)
        self.worker.start()
        self._set_running(True)

    def _set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running and bool(self.paths))
        self.add_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def stop_batch(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.stop_button.setEnabled(False)

    def _on_progress(self, index: int, total: int, generation, error: str) -> None:
        self.bar.setValue(int(index / max(1, total) * 100))
        self.progress_label.setText(f"{self.ctx.t('progress')} {index}/{total}")
        path = self.paths[index - 1] if index - 1 < len(self.paths) else ""
        row = self.rows.get(path)
        if not row:
            return
        if generation is None:
            self._set_status(row, f"{self.ctx.t('status_failed')}: {error}", error=True)
        else:
            self.generations.append(generation)
            first = generation.captions[0] if generation.captions else ""
            self._set_status(row, first[:120])

    @staticmethod
    def _set_status(row: RowCard, text: str, error: bool = False) -> None:
        row.subtitle.setText(text)
        row.subtitle.setObjectName("ErrorText" if error else "Muted")
        row.subtitle.style().unpolish(row.subtitle)
        row.subtitle.style().polish(row.subtitle)

    def _on_finished(self, done: int, total: int) -> None:
        self.worker = None
        self._set_running(False)
        self.progress_label.setText(f"{self.ctx.t('batch_done')} {done}/{total}")
        self.export_button.setEnabled(bool(self.generations))

    def export_results(self) -> None:
        if not self.generations:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, self.ctx.t("export"), "captionai-batch.txt", "Text (*.txt)"
        )
        if not path:
            return
        blocks = []
        for generation in self.generations:
            lines = [
                f"# {generation.info.filename}",
                f"# {self.ctx.tone_label(self.ctx.settings.tone)} · {generation.engine}",
            ]
            if generation.note:
                lines += ["", generation.note]
            lines += ["", *generation.captions, "", generation.hashtag_line]
            blocks.append("\n".join(lines))
        Path(path).write_text("\n\n---\n\n".join(blocks), encoding="utf-8")

    def refresh(self) -> None:
        self.empty.setVisible(not self.paths)
