"""Dashboard: recent photos, counters and engine state."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .context import AppContext
from .widgets import Badge, Card, FlowLayout, PageHeader, StatCard, clear_layout, hline


class DashboardPage(QWidget):
    def __init__(self, ctx: AppContext, navigate, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Page")
        self.ctx = ctx
        self.navigate = navigate
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)
        self.header = PageHeader(
            self.ctx.t("dashboard_title"), self.ctx.t("dashboard_sub")
        )
        root.addWidget(self.header)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.stat_photos = StatCard(self.ctx.t("stat_photos"))
        self.stat_captions = StatCard(self.ctx.t("stat_captions"))
        self.stat_total = StatCard(self.ctx.t("stat_total"))
        self.stat_today = StatCard(self.ctx.t("stat_today"))
        for card in (self.stat_photos, self.stat_captions, self.stat_total, self.stat_today):
            stats.addWidget(card, 1)
        root.addLayout(stats)

        engine = Card()
        engine_layout = QHBoxLayout(engine)
        engine_layout.setContentsMargins(20, 16, 20, 16)
        engine_layout.setSpacing(14)
        engine_texts = QVBoxLayout()
        engine_texts.setSpacing(3)
        title = QLabel(self.ctx.t("engine_on"))
        title.setObjectName("SectionTitle")
        self.engine_badge = Badge(self.ctx.settings.engine_label())
        settings = self.ctx.settings
        if settings.engine == "local":
            hint_text = self.ctx.t("engine_local_hint")
        elif settings.engine == "demo":
            hint_text = self.ctx.t("engine_demo_hint")
        elif settings.engine == "api":
            hint_text = self.ctx.t("engine_api_hint")
            if not settings.api_ready():
                hint_text += " " + self.ctx.t("api_key_missing")
        elif settings.api_ready():
            hint_text = self.ctx.t("engine_api_hint")
        else:
            hint_text = self.ctx.t("engine_auto_hint")
        hint = QLabel(hint_text)
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        engine_texts.addWidget(title)
        engine_texts.addWidget(hint)
        engine_layout.addLayout(engine_texts, 1)
        engine_layout.addWidget(self.engine_badge, 0, Qt.AlignTop)
        settings_button = QPushButton(self.ctx.t("settings"))
        settings_button.clicked.connect(lambda: self.navigate("settings"))
        engine_layout.addWidget(settings_button, 0, Qt.AlignTop)
        root.addWidget(engine)

        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(10)
        analyze_button = QPushButton(self.ctx.t("go_analyze"))
        analyze_button.setProperty("variant", "primary")
        analyze_button.clicked.connect(lambda: self.navigate("analyze"))
        batch_button = QPushButton(self.ctx.t("go_batch"))
        batch_button.clicked.connect(lambda: self.navigate("batch"))
        shortcuts.addWidget(analyze_button)
        shortcuts.addWidget(batch_button)
        shortcuts.addStretch(1)
        root.addLayout(shortcuts)

        section = QLabel(self.ctx.t("recent_photos"))
        section.setObjectName("SectionTitle")
        root.addWidget(section)
        root.addWidget(hline())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        container = QWidget()
        body = QVBoxLayout(container)
        body.setContentsMargins(0, 4, 0, 0)
        body.setSpacing(12)
        self.empty_label = QLabel(self.ctx.t("no_recent"))
        self.empty_label.setObjectName("Muted")
        self.empty_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        body.addWidget(self.empty_label)
        self.grid_host = QWidget()
        self.grid = FlowLayout(self.grid_host, spacing=14)
        body.addWidget(self.grid_host)
        body.addStretch(1)
        self.scroll.setWidget(container)
        root.addWidget(self.scroll, 1)

    def refresh(self) -> None:
        stats = self.ctx.history.stats()
        self.stat_photos.set_value(str(stats["photos"]))
        self.stat_captions.set_value(str(stats["captions"]))
        self.stat_total.set_value(str(stats["total"]))
        self.stat_today.set_value(str(stats["today"]))
        self.engine_badge.setText(self.ctx.settings.engine_label())

        clear_layout(self.grid)
        entries = self.ctx.history.recent(80)
        seen: set[str] = set()
        photos = []
        for entry in entries:
            if entry.photo_path in seen:
                continue
            seen.add(entry.photo_path)
            photos.append(entry)
            if len(photos) >= 8:
                break

        self.empty_label.setVisible(not photos)
        for entry in photos:
            self.grid.addWidget(self._thumb(entry))

    def _thumb(self, entry) -> QPushButton:
        button = QPushButton()
        button.setFixedSize(168, 168)
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(
            "QPushButton { background: #1C222D; border: 1px solid #252C39; border-radius: 14px; }"
            "QPushButton:hover { border: 1px solid #B57C35; }"
        )
        button.setToolTip(entry.photo_name)
        if entry.thumb:
            pixmap = QPixmap()
            if pixmap.loadFromData(entry.thumb):
                button.setIcon(QIcon(pixmap))
                button.setIconSize(pixmap.size().scaled(150, 150, Qt.KeepAspectRatio))
        else:
            button.setText(entry.photo_name[:14])
        button.clicked.connect(
            lambda _=False, path=entry.photo_path: self.navigate("analyze", path=path)
        )
        return button
