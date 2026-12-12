"""History page: previous captions, searchable and removable."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..hashtags import format_tags
from .context import AppContext
from .widgets import CopyButton, PageHeader, RowCard, clear_layout


class HistoryPage(QWidget):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.header = PageHeader(self.ctx.t("history_title"), self.ctx.t("history_sub"))
        root.addWidget(self.header)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.ctx.t("search_placeholder"))
        self.search.setClearButtonEnabled(True)
        self.clear_button = QPushButton(self.ctx.t("clear_history"))
        self.clear_button.setProperty("variant", "danger")
        controls.addWidget(self.search, 1)
        controls.addWidget(self.clear_button)
        root.addLayout(controls)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.list_layout = QVBoxLayout(host)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(8)
        self.list_layout.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(host)
        self.empty = QLabel(self.ctx.t("no_history"))
        self.empty.setObjectName("Muted")
        self.empty.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        root.addWidget(self.empty)
        root.addWidget(self.scroll, 1)

        self.search.textChanged.connect(self.reload)
        self.clear_button.clicked.connect(self.clear_all)

    def clear_all(self) -> None:
        answer = QMessageBox.question(
            self,
            self.ctx.t("clear_history"),
            self.ctx.t("confirm_clear"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self.ctx.history.clear()
            self.reload()

    def reload(self) -> None:
        clear_layout(self.list_layout)
        text = self.search.text().strip()
        entries = self.ctx.history.search(text, 200) if text else self.ctx.history.recent(200)
        self.empty.setVisible(not entries)
        for entry in entries:
            self.list_layout.addWidget(self._row(entry))
        self.list_layout.addStretch(1)

    def _row(self, entry) -> RowCard:
        row = RowCard()
        row.title.setText(entry.photo_name)
        first = entry.captions[0] if entry.captions else entry.note
        subtitle = f"{entry.when} · {self.ctx.tone_label(entry.tone)} · {entry.engine.upper()}"
        row.subtitle.setText(f"{subtitle}\n{first[:150]}")

        copy = CopyButton(self.ctx.t("copy_all"))
        payload = "\n\n".join(entry.captions)
        if entry.hashtags:
            payload += "\n\n" + format_tags(entry.hashtags)
        copy.set_payload(payload)
        row.layout.addWidget(copy)

        open_button = QPushButton(self.ctx.t("open_file"))
        open_button.setProperty("variant", "ghost")
        open_button.clicked.connect(
            lambda _=False, path=entry.photo_path: QDesktopServices.openUrl(
                QUrl.fromLocalFile(path)
            )
        )
        row.layout.addWidget(open_button)

        delete = QPushButton("✕")
        delete.setProperty("variant", "danger")
        delete.setToolTip(self.ctx.t("delete_entry"))
        delete.clicked.connect(lambda _=False, ident=entry.id: self._delete(ident))
        row.layout.addWidget(delete)

        row.set_thumbnail(entry.thumb, entry.photo_name)
        return row

    def _delete(self, entry_id: int) -> None:
        self.ctx.history.delete(entry_id)
        self.reload()

    def refresh(self) -> None:
        self.reload()
