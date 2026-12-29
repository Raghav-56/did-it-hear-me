"""Storage: one SQLite file and a folder of cached speech."""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS readers (
    id TEXT PRIMARY KEY, created REAL NOT NULL, tz INTEGER NOT NULL DEFAULT 0, goal INTEGER NOT NULL DEFAULT 365,
    access TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, reader TEXT NOT NULL REFERENCES readers ON DELETE CASCADE,
    book TEXT NOT NULL, label TEXT NOT NULL, language TEXT NOT NULL, text TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', created REAL NOT NULL, asked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reads (
    id INTEGER PRIMARY KEY AUTOINCREMENT, page INTEGER NOT NULL REFERENCES pages ON DELETE CASCADE,
    started REAL NOT NULL, finished REAL, day TEXT, state TEXT, report TEXT
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT, page INTEGER NOT NULL REFERENCES pages ON DELETE CASCADE,
    kind TEXT NOT NULL, prompt TEXT NOT NULL, answer TEXT NOT NULL, quote TEXT NOT NULL,
    step INTEGER NOT NULL DEFAULT -1, due TEXT NOT NULL, asked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS spend (
    day TEXT NOT NULL, reader TEXT NOT NULL, product TEXT NOT NULL, rupees REAL NOT NULL, calls INTEGER NOT NULL,
    PRIMARY KEY (day, reader, product)
);
CREATE TABLE IF NOT EXISTS speech (
    name TEXT NOT NULL, page INTEGER NOT NULL REFERENCES pages ON DELETE CASCADE, PRIMARY KEY (name, page)
);
CREATE INDEX IF NOT EXISTS pages_by_reader ON pages (reader);
CREATE INDEX IF NOT EXISTS cards_by_page ON cards (page, due);
CREATE INDEX IF NOT EXISTS reads_by_page ON reads (page);
"""


class Store:
    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.speech = folder / "speech"
        self.speech.mkdir(exist_ok=True)
        self._db = sqlite3.connect(folder / "panna.db", isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        if "access" not in {row["name"] for row in self.all("PRAGMA table_info(readers)")}:  # made before codes
            self.run("ALTER TABLE readers ADD COLUMN access TEXT NOT NULL DEFAULT ''")
        self.sweep_speech()

    def close(self) -> None:
        self._db.close()

    def one(self, sql: str, *args) -> dict | None:
        row = self._db.execute(sql, args).fetchone()
        return dict(row) if row else None

    def all(self, sql: str, *args) -> list[dict]:
        return [dict(row) for row in self._db.execute(sql, args)]

    def run(self, sql: str, *args) -> int:
        return self._db.execute(sql, args).lastrowid

    # --- readers -------------------------------------------------------------

    def reader(self, reader: str, tz: int | None) -> None:
        """Make sure a reader is known, and remember their time zone if the browser gave it."""
        self.run(
            "INSERT INTO readers (id, created, tz) VALUES (?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET tz = COALESCE(?, tz)",
            reader, time.time(), tz or 0, tz,
        )  # fmt: skip

    def today(self, reader: str) -> date:
        row = self.one("SELECT tz FROM readers WHERE id = ?", reader)
        return (datetime.now(UTC) + timedelta(minutes=row["tz"] if row else 0)).date()

    def allow(self, reader: str, code: str) -> None:
        """Remember which access code, by its hash, this reader gave."""
        self.run("UPDATE readers SET access = ? WHERE id = ?", code, reader)

    def access(self, reader: str) -> str:
        row = self.one("SELECT access FROM readers WHERE id = ?", reader)
        return row["access"] if row else ""

    def forget(self, reader: str) -> None:
        """Remove a reader and all that is theirs. What was spent stays counted, against nobody."""
        self.run(
            "INSERT INTO spend SELECT day, 'forgotten', product, rupees, calls FROM spend WHERE reader = ? "
            "ON CONFLICT (day, reader, product) DO UPDATE SET rupees = rupees + excluded.rupees, "
            "calls = calls + excluded.calls",
            reader,
        )
        self.run("DELETE FROM spend WHERE reader = ?", reader)
        self.run("DELETE FROM readers WHERE id = ?", reader)
        self.sweep_speech()

    def sweep_speech(self) -> None:
        """Delete cached speech that no remaining page uses."""
        used = {row["name"] for row in self.all("SELECT DISTINCT name FROM speech")}
        for path in self.speech.glob("*.mp3"):
            if path.stem not in used:
                path.unlink(missing_ok=True)

    # --- reads ---------------------------------------------------------------

    def save_state(self, read: int, state: dict) -> None:
        self.run("UPDATE reads SET state = ? WHERE id = ?", json.dumps(state, ensure_ascii=False), read)

    def finish(self, read: int, report: dict, day: date) -> None:
        self.run(
            "UPDATE reads SET report = ?, finished = ?, day = ? WHERE id = ?",
            json.dumps(report), time.time(), day.isoformat(), read,
        )  # fmt: skip

    # --- spending ------------------------------------------------------------

    def spent(self, day: str, reader: str | None = None) -> float:
        if reader is None:
            row = self.one("SELECT COALESCE(SUM(rupees), 0) AS total FROM spend WHERE day = ?", day)
        else:
            row = self.one(
                "SELECT COALESCE(SUM(rupees), 0) AS total FROM spend WHERE day = ? AND reader = ?", day, reader
            )
        return row["total"]

    def charge(self, day: str, reader: str, product: str, rupees: float) -> None:
        self.run(
            "INSERT INTO spend VALUES (?, ?, ?, ?, 1) ON CONFLICT (day, reader, product) "
            "DO UPDATE SET rupees = rupees + excluded.rupees, calls = calls + 1",
            day, reader, product, rupees,
        )  # fmt: skip
