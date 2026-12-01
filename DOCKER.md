# Docker — local recording and Render packaging

## Run the app

From the repository in PowerShell, with Docker Desktop running:

```powershell
uv run python -m scripts.setup_local
docker compose up --build -d
docker compose ps
```

Open **http://127.0.0.1:8008**, unlock with `APP_ACCESS_CODE` from your ignored `.env`, and try the examples. Keep `APP_MODE=live` for a live-model demonstration. `APP_MODE=demo` is explicitly labeled offline rehearsal and needs no OpenAI request.

If another process already occupies 8008, stop that project's server/container or change the host side of the Compose port mapping. The default leaves the earlier Week 7 port 8007 untouched.

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8008/api/health
docker compose logs --tail 40 app
```

Docker exposes only localhost for the local demo. The image runs as a non-root user, uses locked runtime dependencies, excludes `.env` and local databases from its build context, and launches one Uvicorn worker. Render supplies its own `PORT`; the Docker command honors it.

## Demonstrate a persistent pause

Request a simulated transfer and wait for its approval card. Before clicking a decision:

```powershell
docker compose restart app
```

After the health check returns OK, refresh the **same browser**. The Compose named volume retains SQLite and your unchanged `.env` retains the signing key, so the approval should still be present. Approve or reject it once. The automated suite separately verifies reopening the same SQLite database and resuming.

Stop:

```powershell
docker compose down
```

The named volume survives `down`. **`docker compose down -v` deletes that volume and its conversations.** Browser cookies expire after seven days; Lock removes the current cookie. Database retention alone does not restore an expired/removed browser credential.

## Render

Use the same Dockerfile with a new web service for this repository. Do not replace a still-needed grading service. Follow [docs/RENDER.md](docs/RENDER.md). Render does not run this Compose file or automatically use your laptop's `.env`.

## Verification boundary

The authoring environment has no Docker executable/daemon, so an image build was not claimed there. Run the commands above on Docker Desktop to complete the container-specific check. Source-level graph, HTTP, persistence, and browser tests are documented in [QA.md](QA.md).
