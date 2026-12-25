"""Background job manager for long-running Docker Compose updates."""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
from typing import Any
import uuid

from mcpdocker.compose import StackInfo, update_stack_flow


@dataclass
class UpdateJob:
    """Tracks progress and results of an asynchronous stack update."""

    job_id: str
    stacks: list[str]
    status: str = "running"
    current_stack: str | None = None
    completed: int = 0
    total: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "current_stack": self.current_stack,
            "completed": self.completed,
            "total": self.total,
            "stacks": list(self.stacks),
            "results": list(self.results),
            "error": self.error,
        }


class JobManager:
    """Thread-safe in-memory manager for asynchronous update jobs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, UpdateJob] = {}

    def start_update(
        self,
        stacks: list[StackInfo],
        timeout_seconds: int,
        pull: bool = True,
        remove_orphans: bool = False,
        quiet: bool = True,
    ) -> dict[str, Any]:
        """Start an asynchronous update over one or more stacks."""
        if not stacks:
            raise ValueError("No stacks provided for update")

        job_id = uuid.uuid4().hex[:8]
        job = UpdateJob(
            job_id=job_id,
            stacks=[s.name for s in stacks],
            total=len(stacks),
        )
        with self._lock:
            self._jobs[job_id] = job

        thread = threading.Thread(
            target=self._run_job,
            args=(job_id, stacks, timeout_seconds, pull, remove_orphans, quiet),
            daemon=True,
        )
        thread.start()

        with self._lock:
            return job.to_dict()

    def get_status(self, job_id: str) -> dict[str, Any]:
        """Return the current status snapshot of a background update job."""
        cleaned = job_id.strip()
        with self._lock:
            job = self._jobs.get(cleaned)
            if job is None:
                raise ValueError(f"Unknown job_id: {job_id!r}")
            return job.to_dict()

    def _run_job(
        self,
        job_id: str,
        stacks: list[StackInfo],
        timeout_seconds: int,
        pull: bool,
        remove_orphans: bool,
        quiet: bool,
    ) -> None:
        try:
            any_failed = False
            for stack in stacks:
                with self._lock:
                    self._jobs[job_id].current_stack = stack.name

                outcome = update_stack_flow(
                    stack,
                    timeout_seconds=timeout_seconds,
                    pull=pull,
                    remove_orphans=remove_orphans,
                    quiet=quiet,
                )
                if outcome.get("status") != "updated":
                    any_failed = True

                with self._lock:
                    job = self._jobs[job_id]
                    job.results.append(outcome)
                    job.completed += 1

            with self._lock:
                job = self._jobs[job_id]
                job.current_stack = None
                job.status = "completed_with_errors" if any_failed else "completed"
        except Exception as exc:  # pragma: no cover - defensive guard
            with self._lock:
                job = self._jobs[job_id]
                job.current_stack = None
                job.status = "failed"
                job.error = str(exc)
