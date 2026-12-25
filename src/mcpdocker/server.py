"""MCPServer exposing Docker Compose management tools over stdio."""

from __future__ import annotations

import logging
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer

from mcpdocker.compose import (
    CommandResult,
    StackInfo,
    discover_stacks,
    read_compose_contents,
    resolve_stack,
    run_compose_command,
    run_docker_command,
    update_stack_flow,
)
from mcpdocker.config import Settings, load_settings
from mcpdocker.jobs import JobManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("mcpdocker")


def _stack_command_response(stack: StackInfo, result: CommandResult) -> dict[str, Any]:
    """Build a uniform tool response for single-stack docker compose commands."""
    return {
        "stack": stack.name,
        "path": str(stack.path),
        "compose_file": stack.compose_file,
        "ok": result.ok,
        **result.to_dict(),
    }


def create_server(settings: Settings | None = None) -> MCPServer:
    """Create and configure the mcpdocker MCPServer instance."""
    cfg = settings or load_settings()
    mcp = MCPServer("mcpdocker")
    jobs = JobManager()

    @mcp.tool()
    def list_stacks() -> dict[str, Any]:
        """List available Docker Compose stacks in the configured base directory."""
        stacks = discover_stacks(cfg)
        return {
            "base_dir": str(cfg.base_dir),
            "count": len(stacks),
            "stacks": [stack.to_dict() for stack in stacks],
        }

    @mcp.tool()
    def stack_status(stack: str) -> dict[str, Any]:
        """Show container status (`docker compose ps`) for a specific stack."""
        target = resolve_stack(stack, cfg)
        result = run_compose_command(target, ["ps"], cfg.timeout_seconds)
        return _stack_command_response(target, result)

    @mcp.tool()
    def stack_logs(stack: str, tail: int = 50) -> dict[str, Any]:
        """Fetch recent logs (`docker compose logs --tail`) for a stack."""
        if tail <= 0:
            raise ValueError(f"tail must be > 0, got {tail}")
        target = resolve_stack(stack, cfg)
        result = run_compose_command(
            target,
            ["logs", "--tail", str(tail), "--no-color"],
            cfg.timeout_seconds,
        )
        return _stack_command_response(target, result)

    @mcp.tool()
    def read_compose(stack: str) -> dict[str, Any]:
        """Read the compose file (`compose.yaml` / `docker-compose.yml`) of a stack."""
        target = resolve_stack(stack, cfg)
        content = read_compose_contents(target)
        return {
            "stack": target.name,
            "path": str(target.path),
            "compose_file": target.compose_file,
            "content": content,
        }

    @mcp.tool()
    def update_stack(
        stack: str,
        pull: bool = True,
        remove_orphans: bool = False,
        quiet: bool = True,
    ) -> dict[str, Any]:
        """Update a stack by running `docker compose pull` followed by `docker compose up -d`."""
        target = resolve_stack(stack, cfg)
        logger.info("Updating stack %s (%s)", target.name, target.path)
        return update_stack_flow(
            target,
            cfg.timeout_seconds,
            pull=pull,
            remove_orphans=remove_orphans,
            quiet=quiet,
        )

    @mcp.tool()
    def start_update(
        stack: str,
        pull: bool = True,
        remove_orphans: bool = False,
        quiet: bool = True,
    ) -> dict[str, Any]:
        """Start an asynchronous update for a stack (recommended for large images)."""
        target = resolve_stack(stack, cfg)
        logger.info("Starting async update for stack %s", target.name)
        return jobs.start_update(
            [target],
            timeout_seconds=cfg.timeout_seconds,
            pull=pull,
            remove_orphans=remove_orphans,
            quiet=quiet,
        )

    @mcp.tool()
    def start_update_all(
        exclude: list[str] | None = None,
        pull: bool = True,
        remove_orphans: bool = False,
        quiet: bool = True,
    ) -> dict[str, Any]:
        """Start an asynchronous sequential update across all discovered stacks."""
        excluded = {name.strip() for name in (exclude or []) if name.strip()}
        targets = [s for s in discover_stacks(cfg) if s.name not in excluded]
        if not targets:
            raise ValueError("No stacks left to update after applying exclusions")
        logger.info("Starting async batch update for %d stacks", len(targets))
        return jobs.start_update(
            targets,
            timeout_seconds=cfg.timeout_seconds,
            pull=pull,
            remove_orphans=remove_orphans,
            quiet=quiet,
        )

    @mcp.tool()
    def get_update_status(job_id: str) -> dict[str, Any]:
        """Check progress and results of an asynchronous update started with `start_update` or `start_update_all`."""
        return jobs.get_status(job_id)

    @mcp.tool()
    def restart_stack(stack: str) -> dict[str, Any]:
        """Restart all services in a stack (`docker compose restart`)."""
        target = resolve_stack(stack, cfg)
        logger.info("Restarting stack %s", target.name)
        result = run_compose_command(target, ["restart"], cfg.timeout_seconds)
        return _stack_command_response(target, result)

    @mcp.tool()
    def down_stack(stack: str, remove_orphans: bool = False) -> dict[str, Any]:
        """Stop and remove containers/networks of a stack (`docker compose down`, preserves volumes)."""
        target = resolve_stack(stack, cfg)
        logger.info("Stopping stack %s", target.name)
        args = ["down", "--remove-orphans"] if remove_orphans else ["down"]
        result = run_compose_command(target, args, cfg.timeout_seconds)
        return _stack_command_response(target, result)

    @mcp.tool()
    def disk_usage() -> dict[str, Any]:
        """Show Docker disk usage (`docker system df`)."""
        result = run_docker_command(["docker", "system", "df"], cfg.timeout_seconds)
        return {"ok": result.ok, **result.to_dict()}

    @mcp.tool()
    def prune_images(all_unused: bool = False) -> dict[str, Any]:
        """Remove unused Docker images (`docker image prune -f`, or `-a -f` when `all_unused=True`)."""
        cmd = ["docker", "image", "prune", "-a", "-f"] if all_unused else ["docker", "image", "prune", "-f"]
        logger.info("Pruning Docker images (all_unused=%s)", all_unused)
        result = run_docker_command(cmd, cfg.timeout_seconds)
        return {"ok": result.ok, **result.to_dict()}

    return mcp


def main() -> None:
    """Entrypoint for the mcpdocker stdio MCP server."""
    settings = load_settings()
    logger.info("Starting mcpdocker with base_dir=%s", settings.base_dir)
    server = create_server(settings)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
