"""Serial build queue for the web app."""

from __future__ import annotations

import json
import queue
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable


@dataclass
class Job:
    id: str
    slug: str
    state: str = "queued"  # queued | running | success | failed
    log: list[str] = field(default_factory=list)
    result: dict | None = None
    error: str = ""
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    started: str | None = None
    finished: str | None = None

    @property
    def active(self) -> bool:
        return self.state in ("queued", "running")

    def add_log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        for line in str(message).splitlines() or [""]:
            self.log.append(f"[{stamp}] {line}")

    def to_dict(self, offset: int = 0) -> dict:
        return {
            "id": self.id,
            "slug": self.slug,
            "state": self.state,
            "active": self.active,
            "error": self.error,
            "created": self.created,
            "started": self.started,
            "finished": self.finished,
            "result": self.result,
            "log": self.log[offset:],
            "offset": len(self.log),
            "total_lines": len(self.log),
        }


class JobQueue:
    """One worker thread: builds are CPU heavy, so they run one at a time."""

    def __init__(self, jobs_dir: Path, runner: Callable[[str, Callable[[str], None]], dict]):
        self.jobs_dir = Path(jobs_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.runner = runner
        self._queue: queue.Queue[str] = queue.Queue()
        self._jobs: dict[str, Job] = {}
        self._latest: dict[str, str] = {}
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._work, name="bookbuild-worker", daemon=True)
        self._thread.start()

    def submit(self, slug: str) -> tuple[Job, bool]:
        with self._lock:
            latest_id = self._latest.get(slug)
            if latest_id:
                existing = self._jobs.get(latest_id)
                if existing and existing.active:
                    return existing, False
            job = Job(id=uuid.uuid4().hex[:12], slug=slug)
            self._jobs[job.id] = job
            self._latest[slug] = job.id
            self._queue.put(job.id)
            self._persist(job)
            return job, True

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def latest(self, slug: str) -> Job | None:
        with self._lock:
            job_id = self._latest.get(slug)
            return self._jobs.get(job_id) if job_id else None

    def _persist(self, job: Job) -> None:
        path = self.jobs_dir / f"{job.id}.json"
        try:
            path.write_text(json.dumps(job.to_dict(), indent=2), encoding="utf-8")
        except OSError:
            pass

    def _work(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                self._run(job_id)
            finally:
                self._queue.task_done()

    def _run(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.state = "running"
            job.started = datetime.now().isoformat(timespec="seconds")
            job.add_log(f"Starting build for {job.slug}")
            self._persist(job)

        try:
            result = self.runner(job.slug, job.add_log)
            with self._lock:
                job.result = result
                job.state = "success"
                job.finished = datetime.now().isoformat(timespec="seconds")
                blocked = int(result.get("blocking", 0)) if result else 0
                job.add_log(
                    "Done. Preflight passed."
                    if not blocked
                    else f"Done with {blocked} blocking preflight issue(s)."
                )
                self._persist(job)
        except Exception as exc:  # noqa: BLE001 - report to the UI
            with self._lock:
                job.state = "failed"
                job.error = f"{type(exc).__name__}: {exc}"
                job.add_log("")
                job.add_log("Build failed:")
                for line in traceback.format_exc().splitlines()[-12:]:
                    job.add_log(line)
                job.finished = datetime.now().isoformat(timespec="seconds")
                self._persist(job)
