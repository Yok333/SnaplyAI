"""Background threads so the window never freezes during analysis."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..ai.api_check import check_api
from ..image_meta import PhotoInfo
from ..local_ai import DownloadCancelled, local_ai
from ..service import CaptionService


class GenerateWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        service: CaptionService,
        path: str,
        info: PhotoInfo | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.path = path
        self.info = info

    def run(self) -> None:
        try:
            self.done.emit(self.service.generate(self.path, save=True, info=self.info))
        except Exception as exc:  # shown to the user as a short message
            self.failed.emit(str(exc))


class LocalDownloadWorker(QThread):
    progress = Signal(str, int, int)
    done = Signal()
    failed = Signal(str)

    def __init__(self, parent=None, language: str = "en") -> None:
        super().__init__(parent)
        self.language = language
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            local_ai.download(
                progress=self.progress.emit,
                should_stop=lambda: self._stop,
                language=self.language,
            )
            self.done.emit()
        except DownloadCancelled:
            pass
        except Exception as exc:
            self.failed.emit(str(exc))


class ApiCheckWorker(QThread):
    done = Signal(bool, str)

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        language: str = "en",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.language = language

    def run(self) -> None:
        try:
            ok, message = check_api(
                self.base_url, self.api_key, self.model, self.language
            )
        except Exception as exc:  # the button must always get an answer
            ok, message = False, str(exc)
        self.done.emit(ok, message)


class BatchWorker(QThread):
    progress = Signal(int, int, object, str)
    finished_all = Signal(int, int)

    def __init__(self, service: CaptionService, paths: list[str], parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.paths = list(paths)
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        generations = self.service.generate_many(
            self.paths,
            progress=self.progress.emit,
            should_stop=lambda: self._stop,
        )
        self.finished_all.emit(len(generations), len(self.paths))
