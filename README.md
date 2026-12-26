# mcpdocker

Lightweight MCP (Model Context Protocol) server for managing and updating Docker Compose stacks locally via **stdio** or on a remote server via **stdio over SSH**.

## Available tools

### Discovery and inspection
- **`list_stacks`**: lists the top-level subdirectories in `MCPDOCKER_BASE_DIR` that contain a Compose file (`compose.yaml`, `compose.yml`, `docker-compose.yaml`, `docker-compose.yml`).
- **`stack_status(stack)`**: runs `docker compose ps` to check container status.
- **`stack_logs(stack, tail=50)`**: displays the latest log lines (`docker compose logs --tail`).
- **`read_compose(stack)`**: reads the stack's Compose file in read-only mode (without modifying `.env`).

### Updates (synchronous and asynchronous)
- **`update_stack(stack, pull=True, remove_orphans=False, quiet=True)`**: runs `docker compose pull` (`--quiet` by default) and, only if it succeeds, `docker compose up -d`.
- **`start_update(stack, ...)`**: starts the update in the background and returns a `job_id` (ideal for large images that exceed the client timeout).
- **`start_update_all(exclude=None, ...)`**: starts a sequential background update for all discovered stacks, with the option to exclude specific stacks.
- **`get_update_status(job_id)`**: checks the progress and result of a job started with `start_update` or `start_update_all`.

### Lifecycle and maintenance
- **`restart_stack(stack)`**: runs `docker compose restart`.
- **`down_stack(stack, remove_orphans=False)`**: runs `docker compose down` (always preserves volumes).
- **`disk_usage()`**: shows disk usage for images, containers, and volumes (`docker system df`).
- **`prune_images(all_unused=False)`**: removes dangling images (`docker image prune -f`) or all unused images (`-a -f`).

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
```

Make sure that the user running `mcpdocker` belongs to the `docker` group (or uses Docker rootless) and can run `docker compose` without `sudo`.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `MCPDOCKER_BASE_DIR` | `~/Documents` | Base directory containing the stack folders |
| `MCPDOCKER_TIMEOUT` | `600` | Timeout in seconds for `docker` / `docker compose` commands |
| `MCPDOCKER_IGNORE` | *(empty)* | Comma-separated list of folders to ignore |

## MCP client configuration (e.g. Antigravity)

### Local use (`stdio`)

```json
{
  "mcpServers": {
    "mcpdocker": {
      "command": "/path/to/mcpdocker/.venv/bin/mcpdocker",
      "env": {
        "MCPDOCKER_BASE_DIR": "/path/to/stacks"
      }
    }
  }
}
```

### Remote use (`stdio` over SSH)

```json
{
  "mcpServers": {
    "mcpdocker": {
      "command": "ssh",
      "args": [
        "-T",
        "-o",
        "BatchMode=yes",
        "user@your-server",
        "MCPDOCKER_BASE_DIR=~/Documents /path/to/mcpdocker/.venv/bin/mcpdocker"
      ]
    }
  }
}
```

## Test

```bash
.venv/bin/python -m unittest discover -s tests
```
