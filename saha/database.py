"""database.py - SQLite storage: schema, transactions and backups."""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from saha.errors import InvalidInputError

log = logging.getLogger(__name__)
BACKUP_DIR = Path("backups")

SCHEMA = """
CREATE TABLE IF NOT EXISTS pitches (
    id           INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    hourly_price REAL NOT NULL CHECK (hourly_price > 0)
) STRICT;

CREATE TABLE IF NOT EXISTS customers (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    phone    TEXT NOT NULL UNIQUE,
    no_shows INTEGER NOT NULL DEFAULT 0 CHECK (no_shows >= 0)
) STRICT;

CREATE TABLE IF NOT EXISTS bookings (
    id          INTEGER PRIMARY KEY,
    pitch_id    INTEGER NOT NULL REFERENCES pitches(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    start       TEXT NOT NULL,                 -- YYYY-MM-DD HH:00
    hours       INTEGER NOT NULL CHECK (hours IN (1, 2)),
    price       REAL NOT NULL,
    deposit     REAL NOT NULL,
    status      TEXT NOT NULL DEFAULT 'booked'
                CHECK (status IN ('booked', 'played', 'cancelled', 'no_show')),
    refund      REAL NOT NULL DEFAULT 0
) STRICT;
"""


class Database:
    """One SQLite file (or ':memory:' in tests) with foreign keys switched on."""

    def __init__(self, path: str = "sahabook.db") -> None:
        self.conn = sqlite3.connect(path, autocommit=True, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Save everything in the block together, or nothing."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            log.info("Transaction rolled back")
            raise
        self.conn.execute("COMMIT")

    def all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def backup(self, name: str) -> Path:
        """Copy the database into backups/<name>.db. Only plain names are allowed."""
        if not name.replace("-", "").replace("_", "").isalnum():
            raise InvalidInputError("Backup name may only use letters, digits, - and _.")
        BACKUP_DIR.mkdir(exist_ok=True)
        target = BACKUP_DIR / f"{name}.db"
        if target.exists():
            raise InvalidInputError(f"{target} already exists; choose another name.")
        copy = sqlite3.connect(target)
        with copy:
            self.conn.backup(copy)
        copy.close()
        log.info("Backup written to %s", target)
        return target

    def close(self) -> None:
        self.conn.close()
