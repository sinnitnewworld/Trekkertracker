# Trekker Tracker server

One Python codebase that runs as the **field station**, a **camp kit** or the **cloud hub** (`TT_ROLE=field|camp|cloud`, ADR-002). Design: [`docs/`](../../docs/).

## Status (R0)
- Full data model to decision D66: 56 tables in 12 domain schemas, Postgres + PostGIS, one Alembic migration.
- Roles and login core: password + authenticator code, guide PIN on enrolled phones with lock-out, step-up for sensitive actions, scoped role assignments, hash-chained audit log.
- Admin command line (`tt-admin`) for creating sites, users, roles and devices until admin screens exist.

## Run locally
```bash
# Postgres 16 with PostGIS, reachable at TT_DATABASE_URL
export TT_DATABASE_URL=postgresql+psycopg://tt@127.0.0.1:55432/tt_dev
uv sync
uv run alembic upgrade head
uv run uvicorn tt_server.api.app:app --reload      # http://127.0.0.1:8000/docs
uv run tt-admin --help
```

## Tests
```bash
export TT_TEST_ADMIN_URL=postgresql+psycopg://tt@127.0.0.1:55432/postgres   # tests create and drop their own database
uv run pytest -q
uv run ruff check src tests
```
