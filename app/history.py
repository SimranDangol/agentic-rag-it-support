"""Lightweight SQLite-backed conversation history store.

Stores multi-turn chat transcripts keyed by ``thread_id`` using only Python's
standard-library ``sqlite3`` module so no extra database service is required.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any

from app import config

_lock = threading.Lock()


def _db_path() -> str:
    return config.CONVERSATION_DB_PATH


def _connect() -> sqlite3.Connection:
    path = _db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _lock:
        with _connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS threads (
                    id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (thread_id) REFERENCES threads(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_thread_id
                    ON messages(thread_id, id);
                """
            )


def ensure_thread(thread_id: str) -> None:
    init_db()
    now = time.time()
    with _lock:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO threads (id, created_at, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (thread_id, now, now),
            )


def append_message(
    thread_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    ensure_thread(thread_id)
    now = time.time()
    meta_json = json.dumps(metadata) if metadata else None
    with _lock:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (thread_id, role, content, metadata, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (thread_id, role, content, meta_json, now),
            )
            conn.execute(
                "UPDATE threads SET updated_at = ? WHERE id = ?",
                (now, thread_id),
            )


def get_messages(thread_id: str, limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    with _lock:
        with _connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, metadata, created_at
                FROM messages
                WHERE thread_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (thread_id, limit),
            ).fetchall()

    results: list[dict[str, Any]] = []
    for row in reversed(rows):
        meta = json.loads(row["metadata"]) if row["metadata"] else {}
        item: dict[str, Any] = {
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        if isinstance(meta, dict):
            item.update(meta)
        results.append(item)
    return results


def list_threads(limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    with _lock:
        with _connect() as conn:
            rows = conn.execute(
                """
                SELECT t.id, t.created_at, t.updated_at, COUNT(m.id) AS message_count
                FROM threads t
                LEFT JOIN messages m ON m.thread_id = t.id
                GROUP BY t.id
                ORDER BY t.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [
        {
            "thread_id": row["id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "message_count": row["message_count"],
        }
        for row in rows
    ]


def delete_thread(thread_id: str) -> bool:
    init_db()
    with _lock:
        with _connect() as conn:
            cursor = conn.execute("DELETE FROM threads WHERE id = ?", (thread_id,))
            return cursor.rowcount > 0


def format_history(messages: list[dict[str, Any]], max_messages: int = 6) -> str:
    """Format recent turns into a compact prompt block for multi-turn context."""
    recent = messages[-max_messages:]
    if not recent:
        return ""
    lines: list[str] = []
    for msg in recent:
        label = "User" if msg.get("role") == "user" else "Assistant"
        content = str(msg.get("content", "")).strip()
        if content:
            lines.append(f"{label}: {content[:600]}")
    return "\n".join(lines)
