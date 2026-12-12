"""SQLite history of photos, captions and hashtags."""

from __future__ import annotations

import io
import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from PIL import Image

from .config import app_dir
from .image_meta import apply_orientation

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    photo_path TEXT NOT NULL,
    photo_name TEXT NOT NULL,
    thumb BLOB,
    language TEXT NOT NULL,
    tone TEXT NOT NULL,
    engine TEXT NOT NULL,
    captions TEXT NOT NULL,
    hashtags TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
"""


@dataclass
class HistoryEntry:
    id: int
    created_at: str
    photo_path: str
    photo_name: str
    thumb: bytes | None
    language: str
    tone: str
    engine: str
    captions: list[str] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def when(self) -> str:
        try:
            return datetime.fromisoformat(self.created_at).strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return self.created_at


def make_thumbnail(
    path: str | Path, size: int = 260, rotation: int = 0, flip: bool = False
) -> bytes | None:
    try:
        with Image.open(path) as source:
            img = apply_orientation(source, rotation, flip).convert("RGB")
            img.thumbnail((size, size))
            buffer = io.BytesIO()
            img.save(buffer, "JPEG", quality=82)
            return buffer.getvalue()
    except Exception:
        return None


class HistoryStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else app_dir() / "history.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        """Open a connection, commit and close it, also on Windows."""
        connection = sqlite3.connect(self.path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def add(
        self,
        *,
        photo_path: str,
        language: str,
        tone: str,
        engine: str,
        captions: list[str],
        hashtags: list[str],
        note: str = "",
        thumb: bytes | None = None,
    ) -> int:
        with self._lock, self._db() as db:
            cursor = db.execute(
                """INSERT INTO history
                   (created_at, photo_path, photo_name, thumb, language, tone, engine,
                    captions, hashtags, note)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    datetime.now().isoformat(timespec="seconds"),
                    str(photo_path),
                    Path(photo_path).name,
                    thumb,
                    language,
                    tone,
                    engine,
                    json.dumps(captions, ensure_ascii=False),
                    json.dumps(hashtags, ensure_ascii=False),
                    note,
                ),
            )
            return int(cursor.lastrowid)

    @staticmethod
    def _row(row: sqlite3.Row) -> HistoryEntry:
        def load(value, fallback):
            try:
                return json.loads(value) if value else fallback
            except ValueError:
                return fallback

        return HistoryEntry(
            id=row["id"],
            created_at=row["created_at"],
            photo_path=row["photo_path"],
            photo_name=row["photo_name"],
            thumb=row["thumb"],
            language=row["language"],
            tone=row["tone"],
            engine=row["engine"],
            captions=load(row["captions"], []),
            hashtags=load(row["hashtags"], []),
            note=row["note"] or "",
        )

    def recent(self, limit: int = 50) -> list[HistoryEntry]:
        with self._lock, self._db() as db:
            rows = db.execute(
                "SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row(row) for row in rows]

    def search(self, text: str, limit: int = 100) -> list[HistoryEntry]:
        needle = f"%{text.strip()}%"
        with self._lock, self._db() as db:
            rows = db.execute(
                """SELECT * FROM history
                   WHERE photo_name LIKE ? OR captions LIKE ? OR hashtags LIKE ?
                   ORDER BY id DESC LIMIT ?""",
                (needle, needle, needle, limit),
            ).fetchall()
        return [self._row(row) for row in rows]

    def update_hashtags(self, entry_id: int, hashtags: list[str]) -> None:
        with self._lock, self._db() as db:
            db.execute(
                "UPDATE history SET hashtags = ? WHERE id = ?",
                (json.dumps(hashtags, ensure_ascii=False), entry_id),
            )

    def delete(self, entry_id: int) -> None:
        with self._lock, self._db() as db:
            db.execute("DELETE FROM history WHERE id = ?", (entry_id,))

    def clear(self) -> None:
        with self._lock, self._db() as db:
            db.execute("DELETE FROM history")

    def stats(self) -> dict:
        today = datetime.now().date().isoformat()
        with self._lock, self._db() as db:
            total = db.execute("SELECT COUNT(*) FROM history").fetchone()[0]
            photos = db.execute("SELECT COUNT(DISTINCT photo_path) FROM history").fetchone()[0]
            today_count = db.execute(
                "SELECT COUNT(*) FROM history WHERE created_at LIKE ?", (f"{today}%",)
            ).fetchone()[0]
            captions = db.execute(
                "SELECT captions FROM history ORDER BY id DESC LIMIT 200"
            ).fetchall()
        caption_total = 0
        for row in captions:
            try:
                caption_total += len(json.loads(row["captions"]))
            except ValueError:
                pass
        return {
            "total": total,
            "photos": photos,
            "today": today_count,
            "captions": caption_total,
        }
