"""Shared types for the AI layer and the parser for model output."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


class AIError(RuntimeError):
    """A problem the user can fix: key, model, quota, network."""


@dataclass
class AIResult:
    captions: list[str] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    note: str = ""
    engine: str = "demo"


_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def _json_candidates(text: str):
    match = _JSON_BLOCK.search(text)
    if match:
        yield match.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        yield text[start : end + 1]


def parse_model_output(text: str, engine: str = "api") -> AIResult:
    """Read the JSON answer of a model, and fall back to plain text."""
    text = (text or "").strip()
    if not text:
        raise AIError("The model returned empty text.")

    for candidate in _json_candidates(text):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        captions = data.get("captions") or []
        if isinstance(captions, str):
            captions = [captions]
        captions = [str(c).strip() for c in captions if str(c).strip()]
        hashtags = data.get("hashtags") or []
        if isinstance(hashtags, str):
            hashtags = re.findall(r"#[^\s#,]+", hashtags) or hashtags.split()
        hashtags = [str(t).strip() for t in hashtags if str(t).strip()]
        note = str(data.get("note") or data.get("reading") or "").strip()
        if captions or hashtags or note:
            return AIResult(captions=captions, hashtags=hashtags, note=note, engine=engine)

    lines = [line.strip(" -*\t") for line in text.splitlines() if line.strip(" -*\t")]
    tags = re.findall(r"#[^\s#,]+", text)
    captions = [line for line in lines if not line.startswith("#") and len(line) > 12]
    return AIResult(captions=captions[:5], hashtags=tags, note="", engine=engine)
