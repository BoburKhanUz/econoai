# services/api — EconoAI backend

Python 3.11 + FastAPI. Bitta kod bazasidan ikki jarayon: **api** (HTTP) va **worker** (fon vazifalari).
Arxitektura: `docs/architecture/mvp-architecture.md`, qarorlar: `docs/decisions/`.

## Tuzilma
| Papka | Vazifa |
|---|---|
| `app/core/` | sozlamalar (env), logging |
| `app/db/` | SQLAlchemy modellar, sessiya |
| `app/jobs/` | Postgres navbati (ADR-004), handlerlar |
| `app/api/` | HTTP endpointlar |
| `app/worker.py` | worker: `python -m app.worker` |
| `migrations/` | Alembic migratsiyalar |
| `tests/unit` | tarmoq/DB siz testlar |
| `tests/integration` | haqiqiy PostgreSQL + pgvector bilan testlar |

## Endpointlar (0-bosqich)
| Endpoint | Vazifa |
|---|---|
| `GET /api/health` | API jarayoni tirikligi (DB ga tegmaydi) |
| `GET /api/system/status` | DB, pgvector, worker holati — faqat haqiqiy tekshiruvlar |
| `POST /api/system/worker-check` | diagnostik `ping` vazifasini navbatga qo‘yadi |
| `GET /api/jobs/{id}` | vazifa holati |
| `GET /api/docs` | OpenAPI hujjati |

## Lokal ishlab chiqish (Docker siz)
[uv](https://docs.astral.sh/uv/) kerak.

```bash
cd services/api && uv sync
```

```bash
uv run alembic upgrade head
```

```bash
uv run uvicorn app.main:app --reload
```

```bash
uv run python -m app.worker
```

## Testlar
Integratsiya testlari `TEST_DATABASE_URL` dagi bazadan foydalanadi
(default `postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test`); baza bo‘lmasa — `skip`.

```bash
uv run pytest -q
```

```bash
uv run ruff check . && uv run ruff format --check .
```
