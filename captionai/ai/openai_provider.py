"""OpenAI-compatible vision client using only the standard library."""

from __future__ import annotations

import base64
import io
import json
import urllib.error
import urllib.request

from PIL import Image

from ..config import DEFAULT_API_BASE, Settings
from ..image_meta import PhotoInfo, apply_orientation
from .base import AIError, AIResult, parse_model_output
from .prompts import build_messages, build_more_messages

MAX_SIDE = 1536


def encode_image(
    path: str,
    max_side: int = MAX_SIDE,
    rotation: int = 0,
    flip: bool = False,
) -> str:
    """Return a JPEG data URL, turned as the user sees it and kept small."""
    with Image.open(path) as source:
        img = apply_orientation(source, rotation, flip).convert("RGB")
        if max(img.size) > max_side:
            img.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        img.save(buffer, "JPEG", quality=85, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


class OpenAIProvider:
    """Calls POST {base_url}/chat/completions with an image part."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 90) -> None:
        if not api_key:
            raise AIError("The API key is missing.")
        self.base_url = (base_url or DEFAULT_API_BASE).rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @classmethod
    def from_settings(cls, settings: Settings) -> "OpenAIProvider":
        return cls(settings.api_base_url, settings.resolved_key(), settings.api_model)

    def complete(
        self,
        messages: list[dict],
        *,
        max_tokens: int = 900,
        temperature: float = 0.8,
    ) -> str:
        """Send messages to the endpoint and return the assistant text."""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            if exc.code in (401, 403):
                raise AIError("The API key is not valid or has no permission.") from exc
            if exc.code == 404:
                raise AIError(
                    f'The model "{self.model}" or the API address does not exist. Check them in Settings.'
                ) from exc
            if exc.code == 429:
                raise AIError("No quota or too many requests. Wait a moment.") from exc
            raise AIError(f"API error {exc.code}. {detail}") from exc
        except urllib.error.URLError as exc:
            raise AIError("No connection to the API. Check the network or the address.") from exc
        except TimeoutError as exc:
            raise AIError("The API took too long to answer.") from exc

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIError("The API response has an unexpected format.") from exc
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if not isinstance(content, str):
            raise AIError("The API response has no text.")
        return content

    def generate(self, info: PhotoInfo, settings: Settings) -> AIResult:
        image = encode_image(info.path, rotation=info.rotation, flip=info.flip)
        content = self.complete(build_messages(info, settings, image))
        result = parse_model_output(content, engine="api")
        captions = _unique_captions(result.captions)
        # Two extra calls at most, and stop early when a call adds nothing.
        for _ in range(2):
            if len(captions) >= settings.caption_count:
                break
            try:
                more = self.complete(
                    build_more_messages(
                        settings,
                        image,
                        captions,
                        settings.caption_count - len(captions),
                    )
                )
            except AIError:
                break
            before = len(captions)
            captions = _unique_captions(
                captions + parse_model_output(more, engine="api").captions
            )
            if len(captions) == before:
                break
        if not captions:
            raise AIError("The model returned no usable captions.")
        result.captions = captions[: settings.caption_count]
        return result


def _unique_captions(texts: list[str]) -> list[str]:
    captions: list[str] = []
    seen: set[str] = set()
    for text in texts:
        clean = str(text).strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            captions.append(clean)
    return captions
