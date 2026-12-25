"""Configuration loading for mcpdocker."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

COMPOSE_FILENAMES: tuple[str, ...] = (
    "compose.yaml",
    "compose.yml",
    "docker-compose.yaml",
    "docker-compose.yml",
)

DEFAULT_BASE_DIR = "~/Documents"
DEFAULT_TIMEOUT_SECONDS = 600


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the mcpdocker server."""

    base_dir: Path
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    ignore_stacks: frozenset[str] = frozenset()


def load_settings() -> Settings:
    """Load settings from environment variables."""
    raw_base_dir = os.environ.get("MCPDOCKER_BASE_DIR", DEFAULT_BASE_DIR).strip()
    if not raw_base_dir:
        raw_base_dir = DEFAULT_BASE_DIR
    base_dir = Path(raw_base_dir).expanduser().resolve()

    raw_timeout = os.environ.get("MCPDOCKER_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS)).strip()
    try:
        timeout_seconds = int(raw_timeout)
    except ValueError as exc:
        raise ValueError(f"MCPDOCKER_TIMEOUT must be an integer, got {raw_timeout!r}") from exc
    if timeout_seconds <= 0:
        raise ValueError(f"MCPDOCKER_TIMEOUT must be > 0, got {timeout_seconds}")

    raw_ignore = os.environ.get("MCPDOCKER_IGNORE", "")
    ignore_stacks = frozenset(
        name.strip() for name in raw_ignore.split(",") if name.strip()
    )

    return Settings(
        base_dir=base_dir,
        timeout_seconds=timeout_seconds,
        ignore_stacks=ignore_stacks,
    )
