"""Test the API address, key and model with one small request.

The Settings page uses this, so a new key can be checked without generating a
caption. It sends the same kind of request the app sends when it writes text:
a photo part and a short instruction. It returns the exact answer of the
provider when something fails.
"""

from __future__ import annotations

import base64
import io
import json
import time
import urllib.error
import urllib.request

from PIL import Image

from ..config import DEFAULT_API_BASE, DEFAULT_API_MODEL
from ..languages import t

CHECK_PROMPT = "Reply with the single word OK."
MAX_DETAIL = 240


def _clean(text: str) -> str:
    return " ".join(str(text).split())[:MAX_DETAIL]


def _probe_image() -> str:
    """Return a small JPEG data URL, so the request needs vision support."""
    image = Image.new("RGB", (32, 32))
    pixels = image.load()
    for x in range(32):
        for y in range(32):
            pixels[x, y] = (40 + x * 6, 70 + y * 4, 120)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=70)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _detail(body: str) -> str:
    """Return the message inside an error body, or the body itself."""
    text = (body or "").strip()
    try:
        data = json.loads(text)
    except ValueError:
        return _clean(text)
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict) and str(error.get("message") or "").strip():
            return _clean(error["message"])
        if isinstance(error, str) and error.strip():
            return _clean(error)
        if str(data.get("message") or "").strip():
            return _clean(data["message"])
    return _clean(text)


def _reply_text(content) -> str:
    """Read the assistant text, also when the provider sends a list of parts."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict)
        ]
        return " ".join(part for part in parts if part).strip()
    return ""


def _payload(model: str) -> dict:
    return {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": CHECK_PROMPT},
                    {"type": "image_url", "image_url": {"url": _probe_image()}},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 16,
    }


def check_api(
    base_url: str,
    api_key: str,
    model: str,
    language: str = "en",
    timeout: int = 45,
) -> tuple[bool, str]:
    """Send one small request. Return (works, text to show in Settings)."""
    base = (base_url or DEFAULT_API_BASE).strip().rstrip("/")
    key = (api_key or "").strip()
    name = (model or DEFAULT_API_MODEL).strip()
    if not key:
        return False, t(language, "api_test_no_key")
    if not base.lower().startswith(("http://", "https://")):
        return False, t(language, "api_test_bad_url")

    try:
        request = urllib.request.Request(
            f"{base}/chat/completions",
            data=json.dumps(_payload(name)).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
    except ValueError:
        return False, t(language, "api_test_bad_url")

    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        detail = _detail(body)
        if exc.code in (401, 403):
            head = t(language, "api_test_bad_key")
        elif exc.code == 404:
            head = t(language, "api_test_not_found", model=name)
        elif exc.code == 429:
            head = t(language, "api_test_no_quota")
        else:
            head = t(language, "api_test_http")
        text = f"{head} (HTTP {exc.code})."
        return False, f"{text} {detail}".strip()
    except TimeoutError:
        return False, t(language, "api_test_timeout")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = _clean(getattr(exc, "reason", "") or exc)
        head = t(language, "api_test_no_connection")
        return False, f"{head} {reason}".strip()

    try:
        data = json.loads(body)
        answer = _reply_text(data["choices"][0]["message"]["content"])
    except (ValueError, KeyError, IndexError, TypeError):
        return False, t(language, "api_test_bad_answer")
    if not answer:
        return False, t(language, "api_test_empty")

    seconds = f"{time.monotonic() - started:.1f}"
    return True, t(language, "api_test_ok", model=name, seconds=seconds)
