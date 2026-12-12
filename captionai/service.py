"""One place that turns a photo into captions, hashtags and a history entry."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .ai import AIError, DemoProvider, LocalProvider, OpenAIProvider
from .ai.base import AIResult
from .captions import demo_captions, photographer_note
from .config import Settings
from .hashtags import build_hashtags, format_tags, unique
from .image_meta import PhotoInfo, analyze_photo
from .languages import t
from .local_ai import LOCAL_LANGUAGES, local_ai
from .storage import HistoryStore, make_thumbnail


@dataclass
class Generation:
    info: PhotoInfo
    captions: list[str] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    note: str = ""
    engine: str = "demo"
    warning: str = ""
    entry_id: int | None = None

    @property
    def hashtag_line(self) -> str:
        return format_tags(self.hashtags)

    @property
    def full_text(self) -> str:
        body = "\n\n".join(self.captions)
        return f"{body}\n\n{self.hashtag_line}".strip()


def provider_for(settings: Settings):
    if settings.engine == "api" and settings.api_ready():
        return OpenAIProvider.from_settings(settings)
    if settings.engine == "local":
        return LocalProvider()
    if settings.engine == "auto":
        if settings.api_ready():
            return OpenAIProvider.from_settings(settings)
        if local_ai.is_ready() and settings.language in LOCAL_LANGUAGES:
            return LocalProvider()
    return DemoProvider()


class CaptionService:
    def __init__(self, settings: Settings, history: HistoryStore | None = None) -> None:
        self.settings = settings
        self.history = history if history is not None else HistoryStore()

    def update_settings(self, settings: Settings) -> None:
        self.settings = settings

    def generate(
        self, path: str | Path, save: bool = True, info: PhotoInfo | None = None
    ) -> Generation:
        info = info or analyze_photo(path)
        settings = self.settings
        warning = ""
        if settings.engine == "api" and not settings.api_ready():
            warning = t(settings.language, "api_key_missing")

        provider = provider_for(settings)
        try:
            result: AIResult = provider.generate(info, settings)
            engine = result.engine
        except (AIError, OSError) as exc:  # OSError: the network cut the call
            warning = f"{warning} {exc}".strip()
            result = None
            if not isinstance(provider, LocalProvider) and local_ai.is_ready():
                try:
                    result = LocalProvider().generate(info, settings)
                    engine = "local"
                    warning = (
                        f"{warning} "
                        f"{t(settings.language, 'warning_local_fallback')}"
                    ).strip()
                except AIError as local_exc:
                    warning = f"{warning} {local_exc}".strip()
            if result is None:
                result = DemoProvider().generate(info, settings)
                engine = "demo"

        captions = [text.strip() for text in result.captions if text.strip()]
        if not captions:
            captions = demo_captions(
                info, settings.tone, settings.language, settings.caption_count, seed=info.path
            )
        captions = captions[: settings.caption_count]
        if len(captions) < settings.caption_count and engine != "demo":
            short = t(
                settings.language,
                "captions_short",
                count=len(captions),
                wanted=settings.caption_count,
            )
            warning = f"{warning} {short}".strip()

        tags = unique(result.hashtags)[: settings.hashtag_count]
        if len(tags) < settings.hashtag_count:
            extra = build_hashtags(
                info,
                tone=settings.tone,
                language=settings.language,
                limit=settings.hashtag_count,
                extra=tags,
                seed=info.path,
            )
            tags = unique(tags + extra)[: settings.hashtag_count]

        note = result.note.strip()
        if not note and settings.photographer_mode:
            note = photographer_note(info, settings.language)

        generation = Generation(
            info=info,
            captions=captions,
            hashtags=tags,
            note=note,
            engine=engine,
            warning=warning,
        )

        if save:
            generation.entry_id = self.history.add(
                photo_path=info.path,
                language=settings.language,
                tone=settings.tone,
                engine=engine,
                captions=captions,
                hashtags=tags,
                note=note,
                thumb=make_thumbnail(
                    info.path, rotation=info.rotation, flip=info.flip
                ),
            )
        return generation

    def generate_many(
        self,
        paths: list[str | Path],
        save: bool = True,
        progress: Callable[[int, int, Generation | None, str], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> list[Generation]:
        """Process photos one by one so the caller can show progress and errors."""
        generations: list[Generation] = []
        total = len(paths)
        for index, path in enumerate(paths, start=1):
            if should_stop and should_stop():
                break
            try:
                generation = self.generate(path, save=save)
            except Exception as exc:  # one bad file must not stop the batch
                if progress:
                    progress(index, total, None, f"{Path(path).name}: {exc}")
                continue
            generations.append(generation)
            if progress:
                progress(index, total, generation, "")
        return generations
