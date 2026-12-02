"""Durable SQLite job state with explicit approval transitions."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class JobTransitionError(RuntimeError):
    """Raised when a requested job-state transition is not permitted."""


@dataclass(frozen=True)
class Job:
    id: str
    status: str
    created_at: str
    updated_at: str
    output_dir: str
    topic: str | None = None
    video_path: str | None = None
    error: str | None = None
    approved_at: str | None = None
    metadata: dict | None = None


_ALLOWED = {
    "queued": {"running", "cancelled"},
    "running": {"awaiting_approval", "failed", "paused"},
    "awaiting_approval": {"approved", "rejected", "paused"},
    "approved": {"published", "rejected", "failed", "paused"},
    "rejected": set(),
    "published": set(),
    "failed": {"queued"},
    "paused": {"queued", "cancelled"},
    "cancelled": set(),
}


class SQLiteJobStore:
    """Small persistent job store; use a durable mounted volume in cloud deployments."""

    def __init__(self, database_path: Path | str) -> None:
        self.database_path = str(database_path)
        self._lock = threading.RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, output_dir TEXT NOT NULL, topic TEXT,
                    video_path TEXT, error TEXT, approved_at TEXT, metadata TEXT
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Job:
        return Job(
            id=row["id"], status=row["status"], created_at=row["created_at"],
            updated_at=row["updated_at"], output_dir=row["output_dir"],
            topic=row["topic"], video_path=row["video_path"], error=row["error"],
            approved_at=row["approved_at"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
        )

    def create(self, output_dir: str, *, metadata: dict | None = None) -> Job:
        now = datetime.now(UTC).isoformat()
        job = Job(
            id=uuid.uuid4().hex, status="queued", created_at=now, updated_at=now,
            output_dir=output_dir, metadata=metadata or {},
        )
        with self._lock, self._connection() as connection:
            connection.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (job.id, job.status, job.created_at, job.updated_at, job.output_dir,
                 None, None, None, None, json.dumps(job.metadata)),
            )
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock, self._connection() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._from_row(row) if row else None

    def list(self, limit: int = 50) -> list[Job]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def transition(
        self, job_id: str, status: str, *, topic: str | None = None,
        video_path: str | None = None, error: str | None = None,
        metadata: dict | None = None,
    ) -> Job:
        now = datetime.now(UTC).isoformat()
        with self._lock, self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            if status not in _ALLOWED.get(row["status"], set()):
                raise JobTransitionError(f"Cannot move job from {row['status']} to {status}.")
            approved_at = now if status == "approved" else row["approved_at"]
            merged = json.loads(row["metadata"]) if row["metadata"] else {}
            if metadata:
                merged.update(metadata)
            connection.execute(
                """UPDATE jobs SET status=?, updated_at=?, topic=COALESCE(?, topic),
                   video_path=COALESCE(?, video_path), error=?, approved_at=?, metadata=?
                   WHERE id=?""",
                (status, now, topic, video_path, error, approved_at,
                 json.dumps(merged), job_id),
            )
            updated = connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._from_row(updated)
