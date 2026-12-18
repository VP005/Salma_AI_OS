from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


RenderHandler = Callable[
    [dict[str, Any], Callable[[float, str], None], Callable[[], bool]],
    dict[str, Any],
]


class RenderQueue:
    """SQLite-backed single-worker queue with persisted progress and cancellation."""

    def __init__(
        self,
        database_path: str | Path,
        handler: RenderHandler,
        idle_timeout: float = 2,
    ) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.handler = handler
        self.idle_timeout = idle_timeout
        self._lock = threading.RLock()
        self._worker: threading.Thread | None = None
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS render_jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL,
                    message TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    result TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL,
                    cancel_requested INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            # A process exit during rendering is retryable; shot chunks are on disk.
            connection.execute(
                """
                UPDATE render_jobs
                SET status='queued', message='Resuming after process restart',
                    updated_at=?
                WHERE status='running'
                """,
                (_now(),),
            )

    def enqueue(self, payload: dict[str, Any]) -> dict[str, Any]:
        job_id = f"render_{uuid.uuid4().hex[:16]}"
        payload = {**payload, "render_job_id": job_id}
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO render_jobs
                (job_id,status,progress,message,payload,result,error,attempts,
                 cancel_requested,created_at,updated_at)
                VALUES (?, 'queued', 0, 'Queued', ?, NULL, NULL, 0, 0, ?, ?)
                """,
                (job_id, json.dumps(payload, ensure_ascii=False), now, now),
            )
        self._ensure_worker()
        return self.get(job_id)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM render_jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Render job not found: {job_id}")
        return _decode(row)

    def list(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM render_jobs ORDER BY created_at DESC"
            ).fetchall()
        return [_decode(row) for row in rows]

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE render_jobs
                SET status=CASE WHEN status='queued' THEN 'cancelled' ELSE status END,
                    cancel_requested=1,
                    message=CASE WHEN status='queued' THEN 'Cancelled before start'
                                 ELSE 'Cancellation requested' END,
                    updated_at=?
                WHERE job_id=? AND status IN ('queued','running')
                """,
                (_now(), job_id),
            )
            if cursor.rowcount == 0:
                exists = connection.execute(
                    "SELECT 1 FROM render_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if exists is None:
                    raise KeyError(f"Render job not found: {job_id}")
        return self.get(job_id)

    def retry(self, job_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE render_jobs
                SET status='queued', progress=0, message='Retry queued',
                    error=NULL, result=NULL, cancel_requested=0, updated_at=?
                WHERE job_id=? AND status IN ('failed','cancelled')
                """,
                (_now(), job_id),
            )
            if cursor.rowcount == 0:
                row = connection.execute(
                    "SELECT status FROM render_jobs WHERE job_id=?", (job_id,)
                ).fetchone()
                if row is None:
                    raise KeyError(f"Render job not found: {job_id}")
                raise ValueError(f"Only failed/cancelled jobs can retry (status={row['status']}).")
        self._ensure_worker()
        return self.get(job_id)

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._run,
                    name="salma-render-queue",
                    daemon=True,
                )
                self._worker.start()

    def _run(self) -> None:
        idle_since = time.monotonic()
        while True:
            job = self._next_job()
            if job is None:
                if time.monotonic() - idle_since >= self.idle_timeout:
                    return
                time.sleep(0.05)
                continue
            idle_since = time.monotonic()
            job_id = job["job_id"]

            def progress(value: float, message: str) -> None:
                with self._connect() as connection:
                    connection.execute(
                        """
                        UPDATE render_jobs SET progress=?, message=?, updated_at=?
                        WHERE job_id=? AND status='running'
                        """,
                        (max(0.0, min(100.0, float(value))), message, _now(), job_id),
                    )

            def cancelled() -> bool:
                with self._connect() as connection:
                    row = connection.execute(
                        "SELECT cancel_requested FROM render_jobs WHERE job_id=?",
                        (job_id,),
                    ).fetchone()
                return row is None or bool(row["cancel_requested"])

            try:
                result = self.handler(job["payload"], progress, cancelled)
                with self._connect() as connection:
                    row = connection.execute(
                        "SELECT cancel_requested FROM render_jobs WHERE job_id=?",
                        (job_id,),
                    ).fetchone()
                    status = "cancelled" if row and row["cancel_requested"] else "completed"
                    connection.execute(
                        """
                        UPDATE render_jobs SET status=?, progress=?,
                            message=?, result=?, updated_at=?
                        WHERE job_id=?
                        """,
                        (
                            status,
                            100 if status == "completed" else job["progress"],
                            "Render complete" if status == "completed" else "Cancelled",
                            json.dumps(result, ensure_ascii=False),
                            _now(),
                            job_id,
                        ),
                    )
            except Exception as exc:
                with self._connect() as connection:
                    row = connection.execute(
                        "SELECT cancel_requested FROM render_jobs WHERE job_id=?",
                        (job_id,),
                    ).fetchone()
                    status = "cancelled" if row and row["cancel_requested"] else "failed"
                    connection.execute(
                        """
                        UPDATE render_jobs SET status=?, error=?, message=?, updated_at=?
                        WHERE job_id=?
                        """,
                        (status, str(exc), type(exc).__name__, _now(), job_id),
                    )

    def _next_job(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM render_jobs WHERE status='queued' ORDER BY created_at LIMIT 1"
            ).fetchone()
            if row:
                connection.execute(
                    """
                    UPDATE render_jobs SET status='running', attempts=attempts+1,
                        message='Starting render', updated_at=?
                    WHERE job_id=? AND status='queued'
                    """,
                    (_now(), row["job_id"]),
                )
                row = connection.execute(
                    "SELECT * FROM render_jobs WHERE job_id=?", (row["job_id"],)
                ).fetchone()
            connection.commit()
        return _decode(row) if row else None


def _decode(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    result["payload"] = json.loads(result["payload"])
    result["result"] = json.loads(result["result"]) if result["result"] else None
    result["cancel_requested"] = bool(result["cancel_requested"])
    return result


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
