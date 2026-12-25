"""Docker Compose stack discovery and command execution."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import subprocess
from typing import Any

from mcpdocker.config import COMPOSE_FILENAMES, Settings


@dataclass(frozen=True)
class StackInfo:
    """Represents a discovered Docker Compose stack."""

    name: str
    path: Path
    compose_file: str

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "path": str(self.path),
            "compose_file": self.compose_file,
        }


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a single docker or docker compose invocation."""

    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return not self.timed_out and self.returncode == 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def find_compose_file(stack_dir: Path) -> str | None:
    """Return the first matching compose filename in stack_dir, or None."""
    for filename in COMPOSE_FILENAMES:
        candidate = stack_dir / filename
        if candidate.is_file():
            return filename
    return None


def discover_stacks(settings: Settings) -> list[StackInfo]:
    """Scan first-level subdirectories of base_dir for Docker Compose stacks."""
    if not settings.base_dir.is_dir():
        raise FileNotFoundError(f"Base directory does not exist: {settings.base_dir}")

    stacks: list[StackInfo] = []
    for entry in sorted(settings.base_dir.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.startswith(".") or entry.name in settings.ignore_stacks:
            continue
        if not entry.is_dir():
            continue

        resolved = entry.resolve()
        if not resolved.is_relative_to(settings.base_dir):
            continue

        compose_file = find_compose_file(resolved)
        if compose_file is None:
            continue

        stacks.append(StackInfo(name=entry.name, path=resolved, compose_file=compose_file))

    return stacks


def resolve_stack(stack_name: str, settings: Settings) -> StackInfo:
    """Validate stack_name and return its StackInfo within settings.base_dir."""
    cleaned = stack_name.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or cleaned in {".", ".."}:
        raise ValueError(f"Invalid stack name: {stack_name!r}")
    if cleaned in settings.ignore_stacks:
        raise ValueError(f"Stack {cleaned!r} is in MCPDOCKER_IGNORE")

    if not settings.base_dir.is_dir():
        raise FileNotFoundError(f"Base directory does not exist: {settings.base_dir}")

    candidate = (settings.base_dir / cleaned).resolve()
    if candidate == settings.base_dir or not candidate.is_relative_to(settings.base_dir):
        raise ValueError(f"Stack path escapes base directory: {stack_name!r}")
    if not candidate.is_dir():
        raise FileNotFoundError(f"Stack directory not found: {cleaned}")

    compose_file = find_compose_file(candidate)
    if compose_file is None:
        raise FileNotFoundError(
            f"No compose file ({', '.join(COMPOSE_FILENAMES)}) found in {candidate}"
        )

    return StackInfo(name=cleaned, path=candidate, compose_file=compose_file)


def run_docker_command(
    cmd: list[str],
    timeout_seconds: int,
    cwd: Path | None = None,
) -> CommandResult:
    """Execute a docker CLI command safely without shell interpolation."""
    try:
        completed = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("`docker` executable not found in PATH") from exc
    except subprocess.TimeoutExpired as exc:
        stdout = (
            exc.stdout.decode("utf-8", errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        stderr = (
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
        return CommandResult(
            command=cmd,
            returncode=-1,
            stdout=stdout,
            stderr=f"{stderr}\nCommand timed out after {timeout_seconds}s".strip(),
            timed_out=True,
        )

    return CommandResult(
        command=cmd,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
        timed_out=False,
    )


def run_compose_command(
    stack: StackInfo,
    args: list[str],
    timeout_seconds: int,
) -> CommandResult:
    """Execute a docker compose command inside the stack directory."""
    cmd = ["docker", "compose", "-f", stack.compose_file, *args]
    return run_docker_command(cmd, timeout_seconds=timeout_seconds, cwd=stack.path)


def update_stack_flow(
    stack: StackInfo,
    timeout_seconds: int,
    pull: bool = True,
    remove_orphans: bool = False,
    quiet: bool = True,
) -> dict[str, Any]:
    """Pull images (if enabled) and run `docker compose up -d` if pull succeeds."""
    pull_result: CommandResult | None = None
    if pull:
        pull_args = ["pull", "--quiet"] if quiet else ["pull"]
        pull_result = run_compose_command(stack, pull_args, timeout_seconds)
        if not pull_result.ok:
            return {
                "stack": stack.name,
                "path": str(stack.path),
                "compose_file": stack.compose_file,
                "status": "pull_failed",
                "pull": pull_result.to_dict(),
                "up": None,
            }

    up_args = ["up", "-d", "--remove-orphans"] if remove_orphans else ["up", "-d"]
    up_result = run_compose_command(stack, up_args, timeout_seconds)
    status = "updated" if up_result.ok else "up_failed"
    return {
        "stack": stack.name,
        "path": str(stack.path),
        "compose_file": stack.compose_file,
        "status": status,
        "pull": pull_result.to_dict() if pull_result is not None else None,
        "up": up_result.to_dict(),
    }


def read_compose_contents(stack: StackInfo) -> str:
    """Read and return the contents of the stack's compose file."""
    compose_path = stack.path / stack.compose_file
    return compose_path.read_text(encoding="utf-8")
