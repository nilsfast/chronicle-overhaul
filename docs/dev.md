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
automatically, then serves the API + web UI), and `worker` (Celery).

The app will be available at: `http://localhost:8000`

### Running natively

Start just the datastores in Docker, then run the backend/worker directly:

```bash
docker compose up -d postgres rabbitmq

cd app
uv sync
uv run uvicorn main:app --reload
```

In another terminal, for background sync jobs:

```bash
cd app
uv run celery -A worker.worker worker --loglevel=info
```

The backend will be available at: `http://localhost:8000`. It serves both
the JSON API (under `/api`) and the server-rendered htmx frontend (`/`,
`/login`, `/dashboard`, ...) from the same process — there is no separate
frontend service to run.

## Environment Configuration

Environment variables are defined in `.env.example` — copy it to `.env` and
fill in `SECRET_KEY` (generate with `openssl rand -hex 32`). `.env` is
shared: Postgres/RabbitMQ read their own vars from it via `env_file:` in
compose.yaml, and the app reads `DATABASE_URL`/`WORKER_BROKER_URL`/
`SECRET_KEY` from it too (`app/api/core/config.py` locates `.env` by
walking up from the current directory, so it loads correctly regardless of
where you run `uvicorn`/`celery`/`alembic` from).

Note that `DATABASE_URL`/`WORKER_BROKER_URL` in `.env` are host-facing
(`localhost`/`0.0.0.0`, for the "running natively" path above, connecting
through Postgres/RabbitMQ's published ports). The `backend` and `worker`
compose services override those two to the in-network hostnames
(`postgres`, `rabbitmq`) themselves — see `compose.yaml`.

## Code Quality

Pre-commit hooks are used for:

- linting (ruff)
- formatting (ruff, prettier for CSS)
- basic checks (trailing whitespace, secret scanning, ...)

Configuration: `./.pre-commit-config.yaml`

CI/CD workflows are located in: `.github/workflows/`

Note: prettier is intentionally scoped to `app/static/**/*.css` only. Its
default HTML parser doesn't understand Jinja `{% %}` template syntax and
can silently corrupt attribute-level expressions — don't run
`prettier --write` against `app/web/templates/`.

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
├── app                   # backend API, worker, and the server-rendered web frontend
│   ├── api                 # JSON API (routers, models, schemas, services)
│   ├── web                  # htmx frontend (routes + Jinja templates)
│   ├── worker                # Celery app entrypoint
│   ├── alembic                # database migrations
│   ├── static                  # CSS/fonts served at /static
│   ├── Dockerfile
│   └── pyproject.toml
├── docs                   # user, dev and admin docs
├── compose.yaml
├── .env.example
└── version.txt
```

`app/` is a single Python project — `backend` and `worker` (see
`compose.yaml`) are the same image, started with different commands.
