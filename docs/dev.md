# Development Guide

## Requirements

- Docker / Podman
- Python 3.14
- uv

## Local Development

You can either run Chronicle using Docker (recommended) or run the backend
and worker natively against dockerized Postgres/RabbitMQ.

### Using Docker

```bash
docker compose -f compose.yaml up --build -d
```

This starts `postgres`, `rabbitmq`, `backend` (runs `alembic upgrade head`
automatically, then serves the JSON API — and applies `chronicle.yaml` if
mounted, see [Config Loading](#config-loading) below), and `worker`
(Celery, with beat embedded for interval-based syncing).

The app will be available at: `http://localhost:8000`

### Running natively

Start just the datastores in Docker, then run the backend/worker directly:

```bash
docker compose up -d postgres rabbitmq

cd app
uv sync
uv run chronicle-api
```

In another terminal, for background sync jobs:

```bash
cd app
uv run chronicle-worker
```

`chronicle-api` and `chronicle-worker` (`[project.scripts]` in
`pyproject.toml`) are thin wrappers — equivalent to `uv run uvicorn
main:app --reload` and `uv run celery -A worker.worker worker -B
--loglevel=info` respectively. Extra args passed to `chronicle-worker` are
forwarded to Celery (e.g. `uv run chronicle-worker --loglevel=debug`).

The backend will be available at: `http://localhost:8000`. It serves only
the JSON API (under `/api`) — Chronicle is a headless, config-driven
service with no UI; everything is managed via the API.

## Environment Configuration

Environment variables are defined in `.env.example` — copy it to `.env` and
fill in `API_KEY` (generate with `openssl rand -hex 32`). This is the single
static key required on every API request (`Authorization: Bearer
<API_KEY>`) — Chronicle is single-tenant, so there's no per-user login.
`.env` is shared: Postgres/RabbitMQ read their own vars from it via
`env_file:` in compose.yaml, and the app reads `DATABASE_URL`/
`WORKER_BROKER_URL`/`API_KEY` from it too (`app/api/core/config.py` locates
`.env` by walking up from the current directory, so it loads correctly
regardless of where you run `uvicorn`/`celery`/`alembic` from).

Note that `DATABASE_URL`/`WORKER_BROKER_URL` in `.env` are host-facing
(`localhost`/`0.0.0.0`, for the "running natively" path above, connecting
through Postgres/RabbitMQ's published ports). The `backend` and `worker`
compose services override those two to the in-network hostnames
(`postgres`, `rabbitmq`) themselves — see `compose.yaml`.

## Config Loading

Calendars/profiles/sources/rules/task-sync are primarily configured via a
YAML file (`chronicle.yaml`, path overridable via `CONFIG_PATH`) rather
than hand-rolled API calls — see `chronicle.example.yaml` and
[docs/user.md](user.md) for the schema. Relevant code:

- `app/api/services/config_loader/schemas.py` — pydantic models for the
  file itself (`ConfigFile`, `ConfigCalendar`, `ConfigProfile`, ...)
- `app/api/services/config_loader/reconciler.py` — `apply_config()`
  upserts/deletes DB rows to match the file, matched by each row's `slug`
  column (`Calendar.slug`, `CalendarProfile.slug` — nullable, so
  API-created rows without a slug are left alone)
- `app/api/services/config_loader/loader.py` — reads + validates the YAML,
  wraps errors in `ConfigError`
- Applied on startup (`app/main.py`'s lifespan) and via
  `POST /api/config/reload` (`app/api/modules/config/router.py`)

## Code Quality

Pre-commit hooks are used for:

- linting (ruff)
- formatting (ruff)
- basic checks (trailing whitespace, secret scanning, ...)

Configuration: `./.pre-commit-config.yaml`

CI/CD workflows are located in: `.github/workflows/`

### Testing

```bash
cd app
uv run pytest
```

There is currently no test suite (`uv run pytest` reports "no tests
collected") — this is a known gap, not a passing baseline.

## Database Migration

### Alembic

Alembic is used for database migrations. Run these from `app/`.

If database models are changed, create and apply a new migration before
committing:

Create a migration:

```bash
alembic revision -m "describe your change"
```

Apply migrations:

```bash
alembic upgrade head
```

Check current state:

```bash
alembic history
alembic current
```

Rollback (if needed):

```bash
alembic downgrade -1
```

## API

The available endpoints can be accessed via the Swagger UI:
`http://localhost:8000/docs`

## File Structure

```bash
├── app                   # backend API and worker (headless, no UI)
│   ├── api                 # JSON API (routers, models, schemas, services)
│   ├── worker                # Celery app entrypoint
│   ├── alembic                # database migrations
│   ├── Dockerfile
│   └── pyproject.toml
├── docs                   # user, dev and admin docs
├── compose.yaml
├── .env.example
├── chronicle.example.yaml  # annotated example of the config file (see docs/user.md)
└── version.txt
```

`app/` is a single Python project — `backend` and `worker` (see
`compose.yaml`) are the same image, started with different commands.
