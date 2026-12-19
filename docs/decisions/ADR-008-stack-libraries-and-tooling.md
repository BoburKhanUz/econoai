# ADR-008: Skelet kutubxonalari va vositalari

**Holat:** Qabul qilingan (0-bosqich, 2026-12-19) · ADR-001 doirasida

**Kontekst:** ADR-001 Next.js + FastAPI ni tanladi. Skelet uchun shu ekotizimning standart kutubxonalari kerak.
CLAUDE.md 2-qoidasi bo‘yicha har birining litsenziyasi va faolligi tekshirildi (PyPI / npm, 2026-12-19).

## Backend (`services/api`)
| Kutubxona | Versiya | Litsenziya | Vazifa |
|---|---|---|---|
| FastAPI | 0.168 | MIT | HTTP API, OpenAPI |
| uvicorn | 0.58 | BSD-3-Clause | ASGI server |
| pydantic-settings | 2.16 | MIT | env asosidagi sozlamalar |
| SQLAlchemy | 2.1 | MIT | DB qatlami |
| Alembic | 1.20 | MIT | migratsiyalar |
| psycopg (3) | 3.3 | **LGPL-3.0** | PostgreSQL drayveri — o‘zgartirilmagan kutubxona sifatida ishlatiladi, bu LGPL ga mos |
| pytest, httpx | 9.2, 0.29 | MIT, BSD-3 | testlar |
| ruff | 0.17 | MIT | lint + format |
| uv | ≥0.9 | MIT/Apache-2.0 | paket menejeri, `uv.lock` — takrorlanadigan o‘rnatish |

Qarorlar:
- **Sinxron SQLAlchemy** (FastAPI threadpool). 10–30 foydalanuvchi uchun yetarli va soddaroq. Async — o‘lchov ehtiyoj ko‘rsatsa.
- Migratsiyalar qo‘lda yoziladi (autogenerate faqat yordamchi), `downgrade` ham test qilinadi.

## Frontend (`apps/web`)
| Kutubxona | Versiya | Litsenziya |
|---|---|---|
| Next.js | 16.5.3 | MIT |
| React | 19.3 | MIT |
| ESLint + eslint-config-next | 10 / 16.5.3 | MIT |
| TypeScript | 5 | Apache-2.0 |

Qarorlar:
- **Tailwind ishlatilmaydi** (tasdiqlanmagan) — oddiy CSS.
- Backend URL **ishga tushish vaqtida** o‘qiladi: `src/app/api/[...path]/route.ts` proxy (Next `rewrites` build vaqtida qotib qoladi — ADR-007 ga zid).
- Frontend unit-test vositasi hozircha qo‘shilmadi; tekshiruv: lint + typecheck + build + `scripts/smoke_test.py` (e2e). Playwright e2e — 4-bosqichda.

## Infratuzilma
- Docker image lar: `python:3.11-slim`, `node:22-alpine` (LTS), `pgvector/pgvector:pg16`. Konteynerlar root bo‘lmagan foydalanuvchi (uid 10001) bilan ishlaydi.
- Portlar faqat `127.0.0.1` ga bog‘langan. DB paroli majburiy (`.env` siz compose ishga tushmaydi).
- CI: GitHub Actions — backend (pgvector service bilan, integratsiya testlari skip bo‘lsa — xato), frontend, golden testlar, compose e2e.

## Eslatmalar
- Lokal Node.js 23 (foydalanuvchi kompyuterida) — **2025-yil iyunda qo‘llab-quvvatlash tugagan** (EOL). Ishlaydi (Next ≥20.9 talab qiladi), lekin Node 22 yoki 24 LTS ga o‘tish tavsiya etiladi.
- Starlette `TestClient` uchun `httpx` ni eskirgan deb belgilagan (ogohlantirish). Testlar ishlaydi; keyingi yangilanishda ko‘rib chiqiladi.
