# mcpdocker

Server MCP (Model Context Protocol) leggero per gestire e aggiornare stack Docker Compose in locale (**stdio**) o su un server remoto tramite **stdio over SSH**.

## Tool disponibili

### Discovery e Ispezione
- **`list_stacks`**: elenca le sottocartelle di primo livello in `MCPDOCKER_BASE_DIR` che contengono un file compose (`compose.yaml`, `compose.yml`, `docker-compose.yaml`, `docker-compose.yml`).
- **`stack_status(stack)`**: esegue `docker compose ps` per verificare lo stato dei container.
- **`stack_logs(stack, tail=50)`**: mostra le ultime righe di log (`docker compose logs --tail`).
- **`read_compose(stack)`**: legge in sola lettura il file compose dello stack (senza toccare `.env`).

### Aggiornamento (sincrono e asincrono)
- **`update_stack(stack, pull=True, remove_orphans=False, quiet=True)`**: esegue `docker compose pull` (con `--quiet` di default) e, solo se riesce, `docker compose up -d`.
- **`start_update(stack, ...)`**: avvia l'aggiornamento in background e restituisce un `job_id` (ideale per immagini grandi che superano il timeout client).
- **`start_update_all(exclude=None, ...)`**: avvia l'aggiornamento sequenziale in background su tutti gli stack scoperti, con possibilità di escluderne alcuni.
- **`get_update_status(job_id)`**: controlla avanzamento e risultati di un job avviato con `start_update` o `start_update_all`.

### Ciclo di vita e Manutenzione
- **`restart_stack(stack)`**: esegue `docker compose restart`.
- **`down_stack(stack, remove_orphans=False)`**: esegue `docker compose down` (preserva sempre i volumi).
- **`disk_usage()`**: mostra lo spazio occupato da immagini, container e volumi (`docker system df`).
- **`prune_images(all_unused=False)`**: rimuove le immagini dangling (`docker image prune -f`) o tutte le immagini non usate (`-a -f`).

## Installazione

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
```

Assicurati che l'utente che esegue `mcpdocker` appartenga al gruppo `docker` (o usi Docker rootless) e possa eseguire `docker compose` senza `sudo`.

## Configurazione

| Variabile | Default | Descrizione |
| --- | --- | --- |
| `MCPDOCKER_BASE_DIR` | `~/Documents` | Directory base contenente le cartelle degli stack |
| `MCPDOCKER_TIMEOUT` | `600` | Timeout in secondi per i comandi `docker` / `docker compose` |
| `MCPDOCKER_IGNORE` | *(vuoto)* | Lista separata da virgole di cartelle da ignorare |

## Configurazione client MCP (es. Antigravity)

### Uso locale (`stdio`)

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

### Uso remoto (`stdio` over SSH)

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
