"""Shared state for all pages: settings, service and history."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..config import Settings, save_settings
from ..languages import t as translate
from ..languages import tone_label as translate_tone
from ..service import CaptionService, Generation
from ..storage import HistoryStore


class AppContext(QObject):
    settingsChanged = Signal()

    def __init__(
        self, settings: Settings, service: CaptionService, history: HistoryStore
    ) -> None:
        super().__init__()
        self.settings = settings
        self.service = service
        self.history = history
        self.last_generation: Generation | None = None
        self.pending_message = ""

    def t(self, key: str, **values) -> str:
        return translate(self.settings.language, key, **values)

    def tone_label(self, tone: str) -> str:
        return translate_tone(self.settings.language, tone)

    def persist(self) -> None:
        """Save settings without asking the window to rebuild its labels."""
        save_settings(self.settings)
        self.service.update_settings(self.settings)

    def save(self) -> None:
        self.persist()
        self.settingsChanged.emit()

    def remember(self, generation: Generation) -> None:
        self.last_generation = generation
