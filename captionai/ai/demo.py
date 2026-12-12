"""Local engine: writes from measured light, colour, framing and EXIF. No network."""

from __future__ import annotations

from ..captions import demo_captions, photographer_note
from ..config import Settings
from ..hashtags import build_hashtags
from ..image_meta import PhotoInfo
from .base import AIResult


class DemoProvider:
    """Works with no API key. Good enough to use the app on day one."""

    def generate(self, info: PhotoInfo, settings: Settings) -> AIResult:
        captions = demo_captions(
            info,
            tone=settings.tone,
            language=settings.language,
            count=settings.caption_count,
            seed=info.path,
        )
        note = photographer_note(info, settings.language) if settings.photographer_mode else ""
        hashtags = build_hashtags(
            info,
            tone=settings.tone,
            language=settings.language,
            limit=settings.hashtag_count,
            seed=info.path,
        )
        return AIResult(captions=captions, hashtags=hashtags, note=note, engine="demo")
