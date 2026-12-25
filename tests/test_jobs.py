"""Unit tests for the asynchronous JobManager."""

from __future__ import annotations

from pathlib import Path
import time
import unittest
from unittest.mock import patch

from mcpdocker.compose import CommandResult, StackInfo
from mcpdocker.jobs import JobManager


class JobManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.stacks = [
            StackInfo(name="a", path=Path("/tmp/a"), compose_file="compose.yml"),
            StackInfo(name="b", path=Path("/tmp/b"), compose_file="compose.yml"),
        ]

    def _wait_for_completion(self, manager: JobManager, job_id: str) -> dict:
        for _ in range(50):
            snap = manager.get_status(job_id)
            if snap["status"] != "running":
                return snap
            time.sleep(0.01)
        self.fail("Job did not finish in time")

    def test_start_update_completes_successfully(self) -> None:
        manager = JobManager()

        def fake_run(stack: StackInfo, args: list[str], timeout: int) -> CommandResult:
            return CommandResult(
                command=["docker", "compose", *args],
                returncode=0,
                stdout="ok",
                stderr="",
            )

        with patch("mcpdocker.compose.run_compose_command", side_effect=fake_run):
            initial = manager.start_update(self.stacks, timeout_seconds=30)
            final = self._wait_for_completion(manager, initial["job_id"])

        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["completed"], 2)
        self.assertEqual(final["total"], 2)
        self.assertIsNone(final["current_stack"])
        self.assertEqual([r["stack"] for r in final["results"]], ["a", "b"])

    def test_start_update_reports_partial_failure(self) -> None:
        manager = JobManager()

        def fake_run(stack: StackInfo, args: list[str], timeout: int) -> CommandResult:
            rc = 1 if stack.name == "b" and args[0] == "pull" else 0
            return CommandResult(
                command=["docker", "compose", *args],
                returncode=rc,
                stdout="",
                stderr="err" if rc else "",
            )

        with patch("mcpdocker.compose.run_compose_command", side_effect=fake_run):
            initial = manager.start_update(self.stacks, timeout_seconds=30)
            final = self._wait_for_completion(manager, initial["job_id"])

        self.assertEqual(final["status"], "completed_with_errors")
        self.assertEqual(final["results"][0]["status"], "updated")
        self.assertEqual(final["results"][1]["status"], "pull_failed")

    def test_unknown_job_id_raises(self) -> None:
        manager = JobManager()
        with self.assertRaises(ValueError):
            manager.get_status("missing")


if __name__ == "__main__":
    unittest.main()
