# python-wsl

Production-ready FastAPI authentication service with async SQLAlchemy, PostgreSQL,
Alembic migrations, JWT access tokens, refresh-token rotation, Redis wiring, and
async pytest coverage.

## Local development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
docker compose up -d postgres redis
alembic upgrade head
uvicorn app.main:app --reload
```

## Tests

```bash
pytest -x
```

