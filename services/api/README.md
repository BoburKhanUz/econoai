# services/api — EconoAI backend

Python 3.11 + FastAPI. Bitta kod bazasidan ikki jarayon: **api** (HTTP) va **worker** (fon vazifalari).
Arxitektura: `docs/architecture/mvp-architecture.md`, qarorlar: `docs/decisions/`.

## Tuzilma
| Papka | Vazifa |
|---|---|
| `app/core/` | sozlamalar (env), logging, CSRF tekshiruvi |
| `app/auth/` | email/parol, argon2id, server tomondagi sessiyalar |
| `app/llm/` | LLM adapterlari (Ollama, OpenAI, Anthropic), maxfiylik detektori, marshrutlash |
| `app/chat/` | chat xizmati: SSE oqimi, tarix, tizim prompti |
| `app/cli.py` | admin CLI: `create-user`, `delete-user` |
| `app/db/` | SQLAlchemy modellar, sessiya |
| `app/jobs/` | Postgres navbati (ADR-004), handlerlar |
| `app/api/` | HTTP endpointlar |
| `app/worker.py` | worker: `python -m app.worker` |
| `migrations/` | Alembic migratsiyalar |
| `tests/unit` | tarmoq/DB siz testlar |
| `tests/integration` | haqiqiy PostgreSQL + pgvector bilan testlar |

## Endpointlar
| Endpoint | Vazifa |
|---|---|
| `GET /api/health` | API jarayoni tirikligi (DB ga tegmaydi) |
| `GET /api/system/status` | DB, pgvector, worker holati — faqat haqiqiy tekshiruvlar |
| `GET /api/system/llm` | har bir LLM adapteri: `not_configured · disabled · ok · unreachable · unauthorized · model_missing · error` |
| `POST /api/system/worker-check` | diagnostik `ping` vazifasini navbatga qo‘yadi |
| `GET /api/jobs/{id}` | vazifa holati |
| `GET /api/auth/config` | ro‘yxatdan o‘tish ochiqmi |
| `POST /api/auth/register` · `login` · `logout`, `GET /api/auth/me` | autentifikatsiya (httpOnly cookie) |
| `GET/POST /api/chat/conversations`, `GET/PATCH/DELETE /api/chat/conversations/{id}` | suhbatlar (faqat egasiga) |
| `POST /api/chat/conversations/{id}/messages` | xabar yuborish, javob **SSE**: `meta`, `start`, `delta`, `done` / `error` |
| `GET /api/docs` | OpenAPI hujjati |

## LLM sozlamalari (ADR-002, ADR-009)
Model nomi kodda yo‘q — faqat env, default model yo‘q. Spike 5 taklifi (ADR-010): `LLM_OLLAMA_MODEL=gemma4:e4b`.

| O‘zgaruvchi | Ma’nosi |
|---|---|
| `LLM_OLLAMA_BASE_URL`, `LLM_OLLAMA_MODEL`, `LLM_OLLAMA_MAX_CONTEXT` | lokal model (Ollama) |
| `LLM_OLLAMA_THINK` | `off` (default) · `on` · `model_default`. "O‘ylovchi" modellar (qwen3.x) default holatda o‘ylaydi: sekin, token limitida javob bo‘sh qolishi mumkin (Spike 5) |
| `LLM_ROUTING` | `local_first` (default) · `local_only` · `cloud_first` |
| `LLM_CLOUD_ENABLED` | bulutli API larning bosh kaliti (default `false`) |
| `LLM_CLOUD_ORDER` | bulutli adapterlar tartibi, masalan `anthropic,openai` |
| `LLM_OPENAI_API_KEY`, `LLM_OPENAI_MODEL`, `LLM_OPENAI_BASE_URL` | OpenAI yoki OpenAI-mos endpoint |
| `LLM_ANTHROPIC_API_KEY`, `LLM_ANTHROPIC_MODEL` | Anthropic |
| `LLM_MAX_OUTPUT_TOKENS`, `LLM_TEMPERATURE` | generatsiya (temperature bo‘sh = provayder defaulti) |

Maxfiylik: suhbat maxfiy deb belgilansa yoki xabarda JSHSHIR, pasport, karta, hisob raqami, telefon,
email yoki «maxfiy» belgisi topilsa, suhbat doimiy ravishda faqat lokal modelda ishlaydi. Lokal model
ishlamasa, xato qaytadi va so‘rov bulutga **yuborilmaydi**.

GPU (RTX 3060) uchun Ollama ni hostga native o‘rnatish tavsiya etiladi. Konteynerdagi Ollama
(`docker compose --profile ollama`) faqat CPU da ishlaydi.

## Foydalanuvchilar
```bash
docker compose exec api python -m app.cli create-user --email user@example.uz --name "Ism Familiya"
```

```bash
docker compose exec api python -m app.cli delete-user --email user@example.uz
```

O‘zi ro‘yxatdan o‘tish uchun `.env` da `AUTH_REGISTRATION_CODE` ni bering. Foydalanuvchilar shu kod bilan
`/register` sahifasida ro‘yxatdan o‘tadi. Bo‘sh bo‘lsa, ro‘yxatdan o‘tish yopiq.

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
(default `postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test`); baza bo‘lmasa — `skip`
(CI da skip xato hisoblanadi). LLM testlari soxta transport yoki soxta provayder bilan ishlaydi (faqat `tests/` ichida),
tarmoqqa chiqmaydi.

```bash
uv run pytest -q
```

```bash
uv run ruff check . && uv run ruff format --check .
```
