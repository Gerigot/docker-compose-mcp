"""Unit tests for mcpdocker config and compose logic."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from mcpdocker.compose import (
    CommandResult,
    StackInfo,
    discover_stacks,
    read_compose_contents,
    resolve_stack,
    run_compose_command,
    update_stack_flow,
)
from mcpdocker.config import Settings, load_settings


class ConfigTests(unittest.TestCase):
    def test_load_settings_from_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                "MCPDOCKER_BASE_DIR": tmp,
                "MCPDOCKER_TIMEOUT": "120",
                "MCPDOCKER_IGNORE": "secret, archive ",
            }
            with patch.dict(os.environ, env, clear=True):
                settings = load_settings()

        self.assertEqual(settings.base_dir, Path(tmp).resolve())
        self.assertEqual(settings.timeout_seconds, 120)
        self.assertEqual(settings.ignore_stacks, frozenset({"secret", "archive"}))

    def test_load_settings_invalid_timeout(self) -> None:
        with patch.dict(os.environ, {"MCPDOCKER_TIMEOUT": "0"}, clear=True):
            with self.assertRaises(ValueError):
                load_settings()


class ComposeDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp_dir.name).resolve()

        (self.base / "traefik").mkdir()
        (self.base / "traefik" / "compose.yml").write_text("services: {}\n")

        (self.base / "immich").mkdir()
        (self.base / "immich" / "docker-compose.yaml").write_text("services: {}\n")

        (self.base / "notes").mkdir()
        (self.base / "notes" / "readme.txt").write_text("not a stack\n")

        (self.base / ".hidden").mkdir()
        (self.base / ".hidden" / "compose.yaml").write_text("services: {}\n")

        (self.base / "ignored").mkdir()
        (self.base / "ignored" / "compose.yaml").write_text("services: {}\n")

        self.settings = Settings(
            base_dir=self.base,
            timeout_seconds=60,
            ignore_stacks=frozenset({"ignored"}),
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_discover_stacks_filters_correctly(self) -> None:
        stacks = discover_stacks(self.settings)
        self.assertEqual([s.name for s in stacks], ["immich", "traefik"])
        self.assertEqual(stacks[0].compose_file, "docker-compose.yaml")
        self.assertEqual(stacks[1].compose_file, "compose.yml")

    def test_resolve_stack_rejects_traversal_and_ignored(self) -> None:
        for bad in ("", "../etc", "a/b", ".", "..", "ignored"):
            with self.assertRaises(ValueError):
                resolve_stack(bad, self.settings)

        with self.assertRaises(FileNotFoundError):
            resolve_stack("notes", self.settings)

        resolved = resolve_stack("traefik", self.settings)
        self.assertEqual(resolved.name, "traefik")
        self.assertEqual(resolved.compose_file, "compose.yml")


class ComposeExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.stack = StackInfo(
            name="traefik",
            path=Path("/tmp/traefik"),
            compose_file="compose.yml",
        )

    def test_update_stack_flow_pull_then_up(self) -> None:
        calls: list[list[str]] = []

        def fake_run(stack: StackInfo, args: list[str], timeout: int) -> CommandResult:
            calls.append(args)
            return CommandResult(
                command=["docker", "compose", "-f", stack.compose_file, *args],
                returncode=0,
                stdout=f"ok {args[0]}",
                stderr="",
            )

        with patch("mcpdocker.compose.run_compose_command", side_effect=fake_run):
            outcome = update_stack_flow(self.stack, timeout_seconds=60, pull=True)

        self.assertEqual(calls, [["pull", "--quiet"], ["up", "-d"]])
        self.assertEqual(outcome["status"], "updated")
        self.assertIsNotNone(outcome["pull"])
        self.assertIsNotNone(outcome["up"])

    def test_update_stack_flow_remove_orphans_and_verbose(self) -> None:
        calls: list[list[str]] = []

        def fake_run(stack: StackInfo, args: list[str], timeout: int) -> CommandResult:
            calls.append(args)
            return CommandResult(
                command=["docker", "compose", "-f", stack.compose_file, *args],
                returncode=0,
                stdout="",
                stderr="",
            )

        with patch("mcpdocker.compose.run_compose_command", side_effect=fake_run):
            outcome = update_stack_flow(
                self.stack,
                timeout_seconds=60,
                pull=True,
                remove_orphans=True,
                quiet=False,
            )

        self.assertEqual(calls, [["pull"], ["up", "-d", "--remove-orphans"]])
        self.assertEqual(outcome["status"], "updated")

    def test_read_compose_contents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stack_dir = Path(tmp)
            (stack_dir / "compose.yml").write_text("services:\n  app:\n    image: nginx\n")
            stack = StackInfo(name="demo", path=stack_dir, compose_file="compose.yml")
            content = read_compose_contents(stack)
            self.assertIn("image: nginx", content)

    def test_update_stack_flow_stops_if_pull_fails(self) -> None:
        calls: list[list[str]] = []

        def fake_run(stack: StackInfo, args: list[str], timeout: int) -> CommandResult:
            calls.append(args)
            return CommandResult(
                command=["docker", "compose", "-f", stack.compose_file, *args],
                returncode=1,
                stdout="",
                stderr="network error",
            )

        with patch("mcpdocker.compose.run_compose_command", side_effect=fake_run):
            outcome = update_stack_flow(self.stack, timeout_seconds=60, pull=True)

        self.assertEqual(calls, [["pull", "--quiet"]])
        self.assertEqual(outcome["status"], "pull_failed")
        self.assertIsNone(outcome["up"])

    def test_run_compose_command_handles_timeout(self) -> None:
        with patch(
            "mcpdocker.compose.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["docker"], timeout=5),
        ):
            res = run_compose_command(self.stack, ["pull"], timeout_seconds=5)

        self.assertTrue(res.timed_out)
        self.assertFalse(res.ok)
        self.assertEqual(res.returncode, -1)
        self.assertIn("timed out", res.stderr)


if __name__ == "__main__":
    unittest.main()
