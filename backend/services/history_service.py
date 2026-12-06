"""SQLite verification history store.

Stores only essential verification metadata and structured verdict reports—never
raw webpage HTML or sensitive browser state.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any


class HistoryService:
    """Thread-safe SQLite repository for verification records."""

    def __init__(self, db_path: str = "factsphere_history.db", enabled: bool = True) -> None:
        self.db_path = db_path
        self.enabled = enabled
        self._lock = threading.Lock()
        self._memory_conn: sqlite3.Connection | None = None
        if self.enabled:
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
            return self._memory_conn
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _close_if_file(self, conn: sqlite3.Connection) -> None:
        if self.db_path != ":memory:":
            conn.close()

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS verifications (
                        verification_id TEXT PRIMARY KEY,
                        mode TEXT NOT NULL,
                        claim TEXT NOT NULL,
                        verdict TEXT NOT NULL,
                        confidence INTEGER NOT NULL,
                        page_url TEXT DEFAULT '',
                        page_title TEXT DEFAULT '',
                        timestamp TEXT NOT NULL,
                        payload_json TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_verifications_timestamp
                    ON verifications(timestamp DESC)
                    """
                )
                conn.commit()
            finally:
                self._close_if_file(conn)

    def save(self, record: dict[str, Any]) -> None:
        if not self.enabled:
            return
        verification_id = str(record.get("verification_id", "")).strip()
        if not verification_id:
            return
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO verifications (
                        verification_id, mode, claim, verdict, confidence,
                        page_url, page_title, timestamp, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        verification_id,
                        str(record.get("mode", "claim")),
                        str(record.get("claim", ""))[:500],
                        str(record.get("verdict", "UNVERIFIED")),
                        int(record.get("confidence", 0)),
                        str(record.get("page_url", ""))[:2048],
                        str(record.get("page_title", ""))[:300],
                        str(record.get("timestamp", "")),
                        json.dumps(record, ensure_ascii=False),
                    ),
                )
                conn.commit()
            finally:
                self._close_if_file(conn)

    def get(self, verification_id: str) -> dict[str, Any] | None:
        if not self.enabled or not verification_id:
            return None
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT payload_json FROM verifications WHERE verification_id = ?",
                    (verification_id,),
                ).fetchone()
                if not row:
                    return None
                return json.loads(row["payload_json"])
            finally:
                self._close_if_file(conn)

    def list_recent(self, limit: int = 30) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        safe_limit = max(1, min(100, int(limit)))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT verification_id, mode, claim, verdict, confidence,
                           page_url, page_title, timestamp
                    FROM verifications
                    ORDER BY timestamp DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                self._close_if_file(conn)

    def delete(self, verification_id: str) -> bool:
        if not self.enabled or not verification_id:
            return False
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "DELETE FROM verifications WHERE verification_id = ?",
                    (verification_id,),
                )
                conn.commit()
                return cur.rowcount > 0
            finally:
                self._close_if_file(conn)

    def clear(self) -> int:
        if not self.enabled:
            return 0
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute("DELETE FROM verifications")
                conn.commit()
                return cur.rowcount
            finally:
                self._close_if_file(conn)
