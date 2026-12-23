# Alert-to-Action Agent

A small Python service that receives a server alert, uses a LangGraph agent to investigate it with read-only tools, proposes an action with a reason, and **pauses for human approval** before doing anything. On approval it restarts the service (mocked); on rejection it closes the run. Every step and the approval decision are written to an audit table.

## How it works

```
POST /alerts
   │
   ▼
parse_alert ──▶ investigate ⇄ tools ──▶ propose ──▶ human_approval  ⏸ interrupt()
                (get_metrics,                         run saved by the SQLite checkpointer
                 list_top_procs)                              │
                                                              │  POST /runs/{run_id}/decision
                                                              ▼
                                         approved ──▶ execute (restart_service) ──▶ END
                                         rejected ──▶ close ──────────────────────▶ END
```

| Step | What happens |
|---|---|
| `parse_alert` | Takes the server from the `server` field, or finds it in the alert text (e.g. `SERVER1`) |
| `investigate` / `tools` | The LLM calls `get_metrics` and `list_top_procs`. This loop continues until it stops asking for tools |
| `propose` | The LLM's answer is parsed as JSON, validated with Pydantic and checked against an allowlist of actions. An invalid proposal ends the run as `failed` without asking anyone |
| `human_approval` | `interrupt()` pauses the run. The checkpointer saves the state, so the paused run survives a restart |
| `execute` / `close` | After the decision: approved calls `restart_service`; rejected closes the run |

### Key design decisions

- **The LLM only gets read-only tools.** `restart_service` is not a tool the LLM can call. Our code calls it, and only after a human approves.
- **Allowlist of actions.** Only `restart_service` can be proposed. Anything else is rejected before it reaches an approver.
- **Persistent pause.** LangGraph's `interrupt()` with a SQLite checkpointer (`checkpoints.db`). Each run's ID is its `thread_id`. The decision endpoint resumes the run with `Command(resume=...)`.
- **Audit table separate from the checkpointer.** The checkpointer is LangGraph's internal state for resuming; `audit_log` (`audit.db`) is the readable record: one row per step, with the actor (`agent` or the approver's name) and a UTC timestamp.
- **Swappable LLM.** A deterministic mock LLM by default (used in all tests); a local Ollama model with `LLM_PROVIDER=ollama`.

## Project structure

```
app/
  config.py    Settings from environment variables or app/.env
  tools.py     Mock tools: get_metrics, list_top_procs (read-only), restart_service
  llm.py       Mock LLM and get_llm() to choose the model
  graph.py     LangGraph workflow
  audit.py     Audit table
  main.py      FastAPI app (create_app)
tests/         pytest tests
run.py         Starts the server for local development
```

## Requirements

- Python 3.10 or newer
- Git
- Docker (optional, only for running in a container)

## Get the code

```bash
git clone https://github.com/sreenumr/alert-agent.git
cd alert-agent
```

All the commands below are run from this `alert-agent` folder (the project root).

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Mac/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python run.py
```

Or with uvicorn directly:

```bash
uvicorn app.main:create_app --factory --reload
```

Open http://localhost:8000/docs for the interactive API.

No configuration is needed: every setting has a default (see [Configuration](#configuration)).

## Run with Docker

```bash
docker build -t alert-agent .
docker run -p 8000:8000 -v alert-data:/data alert-agent
```

The databases are stored in the `alert-data` volume, so paused runs survive container restarts.

## Example

The easiest way to try it is the interactive docs at http://localhost:8000/docs. The `curl` commands below do the same from a terminal.

**1. Send an alert.** The `server` field is optional; without it, the server name is read from the alert text.

```bash
# Mac/Linux
curl -X POST http://localhost:8000/alerts -H "Content-Type: application/json" \
     -d '{"alert": "High CPU on server SERVER1"}'
```

```bat
:: Windows Command Prompt (one line)
curl -X POST http://localhost:8000/alerts -H "Content-Type: application/json" -d "{\"alert\": \"High CPU on server SERVER1\"}"
```

Example response:

```json
{
  "run_id": "3f2c9a1e-7b4d-4c2a-9e1f-5a6b7c8d9e0f",
  "status": "awaiting_approval",
  "server": "SERVER1",
  "proposal": {
    "action": "restart_service",
    "service": "docker",
    "reason": "docker is using 85% CPU on SERVER1"
  }
}
```

**2. Approve or reject.** Replace `<run_id>` with the `run_id` from step 1 (without the angle brackets). Use `"approved": false` to reject.

```bash
# Mac/Linux
curl -X POST http://localhost:8000/runs/<run_id>/decision -H "Content-Type: application/json" \
     -d '{"approved": true, "approver": "sreenu", "comment": "ok"}'
```

```bat
:: Windows Command Prompt (one line)
curl -X POST http://localhost:8000/runs/<run_id>/decision -H "Content-Type: application/json" -d "{\"approved\": true, \"approver\": \"sreenu\", \"comment\": \"ok\"}"
```

**3. View the run and its audit trail.** Again, replace `<run_id>`.

```bash
curl http://localhost:8000/runs/<run_id>
```

> **Windows notes:** in Command Prompt, write each command on one line (the `\` line continuation is for Mac/Linux). In PowerShell, use `curl.exe` instead of `curl`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/alerts` | Start a run. Returns the proposal and `awaiting_approval`, or `failed` with an error |
| POST | `/runs/{run_id}/decision` | Approve or reject. `404` if the run doesn't exist, `409` if it isn't awaiting approval |
| GET | `/runs/{run_id}` | Status, proposal, result and the full audit trail |
| GET | `/health` | Health check |

Run statuses: `awaiting_approval`, `completed`, `rejected`, `failed`.

## Configuration

All settings have safe defaults and can be overridden with environment variables or an optional `app/.env` file, for example:

```
LLM_PROVIDER=mock
DATA_DIR=./data
```

`app/.env` is ignored by Git and excluded from the Docker image, so real values are never committed. There are no secrets in the code.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `mock` | `mock` (deterministic, used in tests) or `ollama` (requires `pip install langchain-ollama`) |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Model name when using Ollama |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama address |
| `DATA_DIR` | `./data` | Folder for `checkpoints.db` and `audit.db` |

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The LLM is always mocked in tests, and each test uses its own temporary databases.

| File | Covers |
|---|---|
| `tests/test_tools.py` | Mock tools, default data for unknown servers, server extraction |
| `tests/test_flow.py` | Pause with a proposal; the `server` field; approve path (restart called once with the right arguments, complete audit trail, approver recorded); reject path (restart never called); invalid proposal; resuming a paused run after an app restart |
| `tests/test_api_errors.py` | 404 for an unknown run, 409 for a second decision, 422 for invalid input, health check |

## What I would do differently in production

1. **PostgreSQL** instead of SQLite, for both the checkpointer (`PostgresSaver`) and the audit table, with backups.
2. **Authentication and RBAC on the decision endpoint** (JWT/SSO), so only authorised people can approve. The approver's identity would come from the token, not from the request body.
3. **Audit integrity:** an append-only audit table (the app can insert but not update or delete), a retention policy, and shipping events to central logging.
4. **Concurrency:** lock a run while a decision is processed, so two simultaneous approvals can't both resume it. Make `restart_service` safe to retry.
5. **Approval timeouts and notifications:** expire or escalate runs that wait too long, and notify approvers in Teams, Slack or email.
6. **Real tools behind MCP servers,** with read-only credentials, least privilege, and an allowlist of actions per server.
7. **LLM guardrails:** treat alert text as untrusted input (prompt injection), use structured output, limit the number of tool calls per run, and add a dry-run mode.
8. **Background execution:** run the agent in a worker behind a queue and return `202 Accepted`, so slow LLM calls don't hold API requests open.
9. **Observability:** tracing of every run and tool call, metrics (runs, approval time, failures, LLM latency), and alerts when the agent itself fails.
10. **Secrets and delivery:** secrets in a vault, CI/CD running tests and image scanning (for example Trivy), and an ITSM ticket linked to each run.