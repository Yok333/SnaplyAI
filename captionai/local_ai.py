"""Small, offline vision model and the local server that runs it.

The llama.cpp server is bundled with the app. The model files are downloaded
once, on request, into the user's CaptionAI folder. No photo leaves the PC in
this mode.
"""

from __future__ import annotations

import atexit
import hashlib
import os
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import app_dir, resource_path, user_base
from .languages import t

MODEL_NAME = "LFM2.5-VL-450M"
MODEL_FILE = "LFM2.5-VL-450M-Q4_K_M.gguf"
MMPROJ_FILE = "mmproj-LFM2.5-VL-450m-Q8_0.gguf"
MODEL_SIZE = 229_313_568
MMPROJ_SIZE = 102_815_168
MODEL_SHA256 = "1093f1331319199bbcacdbd7ecc9aa6e5678db6b55073948d0f508be90c8ab68"
MMPROJ_SHA256 = "ebfc428baa37efad8bae93864f914b2634a09009f91ad59f974fe1a1565d8561"
MODEL_URL = (
    "https://huggingface.co/LiquidAI/LFM2.5-VL-450M-GGUF/resolve/main/"
    + MODEL_FILE
)
MMPROJ_URL = (
    "https://huggingface.co/LiquidAI/LFM2.5-VL-450M-GGUF/resolve/main/"
    + MMPROJ_FILE
)
LICENSE_URL = (
    "https://huggingface.co/LiquidAI/LFM2.5-VL-450M-GGUF/resolve/main/LICENSE"
)
LOCAL_LANGUAGES = ("es", "en")
TOTAL_BYTES = MODEL_SIZE + MMPROJ_SIZE
SERVER_LOG_NAME = "local_ai.log"


class LocalAIError(RuntimeError):
    """A local engine problem the user can fix (download, model, server)."""


class DownloadCancelled(Exception):
    pass


@dataclass
class LocalStatus:
    server: bool
    model: bool
    ready: bool
    bytes: int
    directory: Path


def _local_dir() -> Path:
    """Folder of the model. The model of the old CaptionAI is reused."""
    override = os.environ.get("LIGHTSEEAI_LOCAL_AI_DIR", "").strip()
    path = Path(override) if override else app_dir() / "local_ai"
    path.mkdir(parents=True, exist_ok=True)
    if not (path / MODEL_FILE).exists() and not (path / MMPROJ_FILE).exists():
        old = user_base() / "CaptionAI" / "local_ai"
        if (old / MODEL_FILE).exists() and (old / MMPROJ_FILE).exists():
            return old
    return path


def _server_dir() -> Path:
    return resource_path("assets", "local_ai")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _valid(path: Path, size: int, digest: str) -> bool:
    try:
        if path.stat().st_size != size:
            return False
        return _sha256(path) == digest
    except OSError:
        return False


def _download_file(
    url: str,
    target: Path,
    expected: int,
    digest: str,
    progress: Callable[[str, int, int], None] | None,
    should_stop: Callable[[], bool] | None,
    language: str = "en",
) -> None:
    part = target.with_suffix(target.suffix + ".part")
    part.unlink(missing_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "LightSeeAI/2.7 (local model download)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            total = int(response.headers.get("Content-Length", expected) or expected)
            done = 0
            with part.open("wb") as handle:
                while True:
                    if should_stop and should_stop():
                        raise DownloadCancelled
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(target.name, done, max(total, expected))
        if expected and part.stat().st_size != expected:
            raise LocalAIError(
                t(language, "local_download_incomplete", name=target.name)
            )
        if digest and _sha256(part) != digest:
            raise LocalAIError(
                t(language, "local_download_damaged", name=target.name)
            )
        os.replace(part, target)
    except DownloadCancelled:
        part.unlink(missing_ok=True)
        raise
    except LocalAIError:
        part.unlink(missing_ok=True)
        raise
    except Exception as exc:
        part.unlink(missing_ok=True)
        raise LocalAIError(
            t(language, "local_download_failed", name=target.name, error=exc)
        ) from exc


class LocalAI:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._base_url = ""
        self._api_key = ""
        self._port = 0
        self._log_handle = None
        atexit.register(self.stop)

    # --------------------------------------------------------------- status
    def status(self) -> LocalStatus:
        directory = _local_dir()
        server = _server_dir() / "llama-server.exe"
        model = directory / MODEL_FILE
        mmproj = directory / MMPROJ_FILE
        ready = (
            server.exists()
            and model.exists()
            and model.stat().st_size == MODEL_SIZE
            and mmproj.exists()
            and mmproj.stat().st_size == MMPROJ_SIZE
        )
        total = 0
        for path, expected in ((model, MODEL_SIZE), (mmproj, MMPROJ_SIZE)):
            try:
                total += max(0, min(path.stat().st_size, expected))
            except OSError:
                pass
        model_ok = model.exists() and model.stat().st_size == MODEL_SIZE
        mmproj_ok = mmproj.exists() and mmproj.stat().st_size == MMPROJ_SIZE
        return LocalStatus(server.exists(), model_ok and mmproj_ok, ready, total, directory)

    def is_ready(self) -> bool:
        return self.status().ready

    def server_available(self) -> bool:
        return (_server_dir() / "llama-server.exe").exists()

    def total_label(self) -> str:
        return f"{TOTAL_BYTES / 1_000_000:.0f} MB"

    # ------------------------------------------------------------- download
    def download(
        self,
        progress: Callable[[str, int, int], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
        language: str = "en",
    ) -> None:
        with self._lock:
            self.stop()
            directory = _local_dir()
            model = directory / MODEL_FILE
            mmproj = directory / MMPROJ_FILE

            if not _valid(model, MODEL_SIZE, MODEL_SHA256):
                _download_file(
                    MODEL_URL, model, MODEL_SIZE, MODEL_SHA256, progress, should_stop,
                    language
                )
            if not _valid(mmproj, MMPROJ_SIZE, MMPROJ_SHA256):
                _download_file(
                    MMPROJ_URL, mmproj, MMPROJ_SIZE, MMPROJ_SHA256, progress,
                    should_stop, language
                )
            license_file = directory / "LICENSE-LFM.txt"
            if not license_file.exists():
                try:
                    _download_file(
                        LICENSE_URL, license_file, 0, "", progress, should_stop,
                        language
                    )
                except LocalAIError:
                    # A missing licence copy must not block the model. The app
                    # also bundles a copy under assets/local_ai.
                    license_file.unlink(missing_ok=True)

    def remove_model(self) -> None:
        with self._lock:
            self.stop()
            for name in (MODEL_FILE, MMPROJ_FILE):
                (_local_dir() / name).unlink(missing_ok=True)

    # --------------------------------------------------------------- server
    def _free_port(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _healthy(self, port: int) -> bool:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=1.0
            ) as response:
                return response.status == 200
        except Exception:
            return False

    def start(self, language: str = "en") -> tuple[str, str]:
        """Start the local server if needed. Returns (base_url, api_key)."""
        with self._lock:
            if self._process is not None:
                if self._process.poll() is None and self._healthy(self._port):
                    return self._base_url, self._api_key
                self.stop()

            if not self.is_ready():
                raise LocalAIError(t(language, "local_not_ready"))
            server = _server_dir() / "llama-server.exe"
            if not server.exists():
                raise LocalAIError(t(language, "local_server_missing"))

            directory = _local_dir()
            model = directory / MODEL_FILE
            mmproj = directory / MMPROJ_FILE
            port = self._free_port()
            key = secrets.token_hex(24)
            logs = app_dir() / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            self._log_handle = (logs / SERVER_LOG_NAME).open(
                "a", encoding="utf-8", errors="replace"
            )
            self._log_handle.write(
                f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} local server ---\n"
            )
            self._log_handle.flush()

            command = [
                str(server),
                "-m",
                str(model),
                "--mmproj",
                str(mmproj),
                "-c",
                "4096",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-mmproj-offload",
                "-t",
                str(max(1, min(4, os.cpu_count() or 2))),
                "--api-key",
                key,
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                self._process = subprocess.Popen(
                    command,
                    cwd=str(_server_dir()),
                    stdin=subprocess.DEVNULL,
                    stdout=self._log_handle,
                    stderr=subprocess.STDOUT,
                    creationflags=creationflags,
                )
            except OSError as exc:
                self._close_log()
                raise LocalAIError(
                    t(language, "local_start_failed", error=exc)
                ) from exc

            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                if self._process.poll() is not None:
                    detail = self.log_tail()
                    self._close_log()
                    raise LocalAIError(
                        t(language, "local_start_closed")
                        + (f" {detail}" if detail else "")
                    )
                if self._healthy(port):
                    self._port = port
                    self._base_url = f"http://127.0.0.1:{port}/v1"
                    self._api_key = key
                    return self._base_url, self._api_key
                time.sleep(0.25)

            self.stop()
            raise LocalAIError(t(language, "local_start_timeout"))

    def stop(self) -> None:
        with self._lock:
            process = self._process
            self._process = None
            self._port = 0
            self._base_url = ""
            self._api_key = ""
            if process is not None and process.poll() is None:
                try:
                    process.terminate()
                    process.wait(timeout=3)
                except Exception:
                    try:
                        process.kill()
                    except Exception:
                        pass
            self._close_log()

    def _close_log(self) -> None:
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except Exception:
                pass
            self._log_handle = None

    def log_tail(self, lines: int = 12) -> str:
        path = app_dir() / "logs" / SERVER_LOG_NAME
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return " ".join(text.strip().splitlines()[-lines:])[-700:]

    def license_text(self) -> str:
        parts = []
        for name in ("LICENSE-LFM.txt", "LICENSE-llama.cpp.txt", "LICENSE-LLVM-OpenMP"):
            path = _server_dir() / name
            if path.exists():
                parts.append(f"--- {name} ---\n{path.read_text(encoding='utf-8', errors='replace')}")
        return "\n\n".join(parts)


local_ai = LocalAI()
