# Render deployment — this repository only

The code is prepared for Docker deployment; this document does not claim a service is already deployed.

## Settings

Create a **New Web Service** connected to `JohnNelson858/AD331-stategraph-react-agent`:

| Setting | Value |
| --- | --- |
| Name | `ad331-stategraph-react-agent` or an available variant |
| Branch | `main` |
| Language | Docker |
| Root Directory | Leave blank |
| Dockerfile Path | `./Dockerfile` |
| Docker Build Context | `.` |
| Docker Command | Leave blank; use Dockerfile CMD |
| Health Check Path | `/api/health` |
| Compute | Free, if available for your workspace and desired for this classroom demo |

Keep one worker and one service instance because this implementation coordinates thread writes in process. Do not delete or repurpose earlier assignment services still needed for grading.

## Environment variables

Enter these through Render's environment settings. Never commit the actual values:

| Name | Value |
| --- | --- |
| `OPENAI_API_KEY` | Your actual OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` |
| `APP_ACCESS_CODE` | Copy the generated application access code from local `.env`, or generate a separate strong code |
| `SESSION_SECRET` | Copy the generated signing secret from local `.env`, or generate a separate strong secret; keep stable across redeploys |
| `CHECKPOINT_DB` | `/app/data/checkpoints.db` |
| `APP_MODE` | `live` |
| `COOKIE_SECURE` | `true` (Render's public endpoint uses HTTPS) |

Do not set a custom `PORT` unless necessary. The Docker startup reads Render's supplied `PORT`. Static schemas and health checks do not call OpenAI; running live workflows can incur API charges. Share the application access code privately with the instructor if it is needed for grading, not in your public video or repository.

## Free-tier storage boundary

Render's free filesystem is ephemeral: local SQLite data is lost when the service restarts, redeploys, or spins down. Free services cannot attach a persistent disk. In-process pauses and same-session memory work while the instance remains active, but the free deployment cannot promise cross-restart checkpoint durability.

Use the local Docker named volume to demonstrate restart persistence for this assignment. A paid service with a persistent disk mounted at `/app/data` can retain this SQLite file; an external persistent database would require a different checkpointer. Neither is required to finish the free classroom preview, and this repository does not provision a paid resource.

## Verify after deployment

1. Open the service's actual URL and append `/api/health`; check `status=ok` and `execution_mode=live`.
2. Unlock the dashboard with your application access code.
3. Run Safe metrics, then a same-thread memory follow-up.
4. Run Transfer, refresh while paused, and approve. Repeat with a new workflow and reject.
5. Toggle Repeat-call diagnostic; expect `DUPLICATE_TOOL_CALL`, two reasoning turns, and one attempted tool call.
6. Record only after the service is warm. Idle free services can have a cold start; use local Docker if hosting latency disrupts your strict video timing.

Sources checked December 1, 2026: [Docker on Render](https://render.com/docs/docker), [Free service limits](https://render.com/docs/free), [Persistent disks](https://render.com/docs/disks).
