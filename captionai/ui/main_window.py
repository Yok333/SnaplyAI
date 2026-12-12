"""Main window: sidebar, pages and navigation."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import resource_path
from .context import AppContext
from .pages_analyze import AnalyzePage
from .pages_batch import BatchPage
from .pages_captions import CaptionsPage
from .pages_dashboard import DashboardPage
from .pages_hashtags import HashtagsPage
from .pages_history import HistoryPage
from .pages_settings import SettingsPage
from .widgets import Badge

NAV_ITEMS = ["dashboard", "analyze", "captions", "hashtags", "batch", "history", "settings"]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.current_key = "dashboard"
        self._language = ctx.settings.language
        self.setWindowTitle("CaptionAI")
        self._fit_to_screen()
        self._build()
        self.ctx.settingsChanged.connect(self._schedule_rebuild)

    def _fit_to_screen(self) -> None:
        """Keep the window inside the screen, also with 125% or 200% scaling."""
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.setMinimumSize(720, 480)
            self.resize(1240, 820)
            return
        area = screen.availableGeometry()
        min_width = max(640, min(960, area.width() - 20))
        min_height = max(420, min(600, area.height() - 40))
        self.setMinimumSize(min_width, min_height)
        width = max(min_width, min(1240, int(area.width() * 0.94)))
        height = max(min_height, min(830, int(area.height() * 0.92)))
        self.resize(width, height)
        self.move(area.x() + (area.width() - width) // 2, area.y() + (area.height() - height) // 2)

    # ------------------------------------------------------------------ ui
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(216)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 20, 16, 16)
        side.setSpacing(4)

        brand = QLabel()
        brand.setObjectName("Brand")
        brand.setTextFormat(Qt.TextFormat.RichText)
        logo_path = resource_path("assets", "captionai-logo.png")
        logo = QPixmap(str(logo_path)) if logo_path.exists() else QPixmap()
        if not logo.isNull():
            brand.setPixmap(logo.scaledToWidth(184, Qt.SmoothTransformation))
        else:
            brand.setText("Caption<span style='color:#E3A65B'>AI</span>")
        tagline = QLabel(self.ctx.t("tagline"))
        tagline.setObjectName("Tagline")
        tagline.setWordWrap(True)
        side.addWidget(brand)
        side.addWidget(tagline)
        side.addSpacing(18)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for key in NAV_ITEMS:
            button = QPushButton(self.ctx.t(key))
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, page=key: self.go(page))
            self.group.addButton(button)
            side.addWidget(button)
            self.buttons[key] = button

        side.addStretch(1)
        self.engine_badge = Badge(self.ctx.settings.engine_label())
        side.addWidget(self.engine_badge)
        version = QLabel("v1.1 · CaptionAI Studio")
        version.setObjectName("Tagline")
        side.addWidget(version)

        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {
            "dashboard": DashboardPage(self.ctx, self.go),
            "analyze": AnalyzePage(self.ctx),
            "captions": CaptionsPage(self.ctx),
            "hashtags": HashtagsPage(self.ctx),
            "batch": BatchPage(self.ctx),
            "history": HistoryPage(self.ctx),
            "settings": SettingsPage(self.ctx),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.go(self.current_key)

    # ------------------------------------------------------------ navigation
    def go(self, key: str, path: str | None = None) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        if path and hasattr(page, "open_path"):
            page.open_path(path, auto=True)
        self.current_key = key
        self.stack.setCurrentWidget(page)
        button = self.buttons.get(key)
        if button:
            button.setChecked(True)
        self._refresh(page)
        self.engine_badge.setText(self.ctx.settings.engine_label())

    # --------------------------------------------------------------- rebuild
    @staticmethod
    def _refresh(page: QWidget) -> None:
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()

    @staticmethod
    def _page_workers(page: QWidget):
        for name in ("worker", "api_worker"):
            worker = getattr(page, name, None)
            if worker is not None:
                yield worker

    def _busy(self) -> bool:
        for page in self.pages.values():
            for worker in self._page_workers(page):
                if getattr(worker, "isRunning", lambda: False)():
                    return True
        return False

    def _schedule_rebuild(self) -> None:
        if self.ctx.settings.language == self._language:
            # Tone, counts and engine change live; only a new language needs new labels.
            self.engine_badge.setText(self.ctx.settings.engine_label())
            page = self.pages.get(self.current_key)
            if page is not None:
                self._refresh(page)
            return
        if self._busy():
            QTimer.singleShot(400, self._schedule_rebuild)
            return
        self._rebuild()

    def _snapshot(self) -> dict:
        analyze = self.pages.get("analyze")
        batch = self.pages.get("batch")
        history = self.pages.get("history")
        return {
            "photo": analyze.photo.path if analyze else "",
            "rotation": getattr(analyze, "_rotation", 0) if analyze else 0,
            "flip": getattr(analyze, "_flip", False) if analyze else False,
            "batch": list(batch.paths) if batch else [],
            "search": history.search.text() if history else "",
        }

    def _restore(self, state: dict) -> None:
        analyze = self.pages.get("analyze")
        if state["photo"] and analyze:
            analyze.load_photo(
                state["photo"],
                auto=False,
                rotation=state.get("rotation", 0),
                flip=state.get("flip", False),
            )
            generation = self.ctx.last_generation
            if generation and generation.info.path == state["photo"]:
                analyze.show_generation(generation)
        batch = self.pages.get("batch")
        if state["batch"] and batch:
            batch.add_paths(state["batch"])
        history = self.pages.get("history")
        if state["search"] and history:
            history.search.setText(state["search"])

    def _rebuild(self) -> None:
        state = self._snapshot()
        key = self.current_key
        old = self.centralWidget()
        self._language = self.ctx.settings.language
        self._build()
        self._restore(state)
        self.go(key)
        if old is not None:
            old.deleteLater()

    def closeEvent(self, event) -> None:
        for page in getattr(self, "pages", {}).values():
            for worker in self._page_workers(page):
                if hasattr(worker, "stop"):
                    worker.stop()
                if getattr(worker, "isRunning", lambda: False)():
                    worker.wait(4000)
                    if getattr(worker, "isRunning", lambda: False)():
                        worker.terminate()
                        worker.wait(1000)
        super().closeEvent(event)
