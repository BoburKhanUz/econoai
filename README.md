# EconoAI

**Economic Intelligence & Research Platform** — iqtisodiy ilmiy tadqiqotlar va iqtisodiy muammolarni
professional tahlil qilish uchun AI platforma. MVP namoyishi: **2027-yil 17-yanvar**.

> Holat: **1-bosqich — autentifikatsiya va AI chat** (`feature/llm-auth-chat`).
> Ishlaydi: email/parol bilan kirish, o‘zbekcha SSE chat, tarix PostgreSQL da, local-first marshrutlash
> (Ollama / OpenAI / Anthropic), maxfiy ma’lumotni bulutga yubormaslik.
> **Model `.env` da beriladi.** Spike 5 (CPU) taklifi: `LLM_OLLAMA_MODEL=gemma4:e4b`, embedding `bge-m3` (ADR-010). RTX 3060 dagi tezlik hali tekshirilmagan.

## Tez boshlash (lokal, Docker)
Kerak: Docker + Docker Compose.

```bash
git clone https://github.com/BoburKhanUz/econoai.git && cd econoai
```

```bash
cp .env.example .env
```

`.env` faylida `POSTGRES_PASSWORD` ni to‘ldiring (faqat harf va raqamlar).
Lokal model uchun hostda [Ollama](https://ollama.com) o‘rnating, modelni yuklang (`ollama pull <model>`) va
`.env` da `LLM_OLLAMA_MODEL=<model>` deb yozing. Linuxda hostdagi Ollama konteynerdan ko‘rinishi uchun
uni `OLLAMA_HOST=0.0.0.0` bilan ishga tushiring. Model bo‘sh bo‘lsa, chat "til modeli sozlanmagan" deydi.
Keyin:

```bash
docker compose up -d --build --wait
```

Birinchi foydalanuvchini yarating (parol so‘raladi):

```bash
docker compose exec api python -m app.cli create-user --email siz@example.uz --name "Ism Familiya" --admin
```

```bash
python3 scripts/smoke_test.py
```

- Web: http://localhost:3000 (chat: http://localhost:3000/chat)
- API hujjati: http://localhost:8000/api/docs
- Smoke test vaqtinchalik foydalanuvchi yaratib, oxirida o‘chiradi. Model sozlangan bo‘lsa, `--expect-llm` bilan
  haqiqiy javobni ham talab qiladi.

Bulutli API lar (OpenAI, Anthropic) default holatda **o‘chiq**. Yoqish: `.env` da `LLM_CLOUD_ENABLED=true`,
model va kalit. Maxfiy suhbatlar baribir faqat lokal modelda qoladi (ADR-009).

To‘xtatish:

```bash
docker compose down
```

## Tuzilma
| Papka | Mazmuni |
|---|---|
| `apps/web/` | Next.js + TypeScript frontend ([README](apps/web/README.md)) |
| `services/api/` | Python + FastAPI backend va worker ([README](services/api/README.md)) |
| `scripts/` | yordamchi skriptlar (smoke test) |
| `spikes/` | texnologiya sinovlari (production kod emas) |
| `docs/audit/` | repozitoriy auditi, spike natijalari |
| `docs/architecture/` | MVP arxitekturasi |
| `docs/decisions/` | arxitektura qarorlari (ADR) |

## Ishlab chiqish
- Branchlar: `main` (barqaror) ← `develop` (integratsiya) ← `feature/...`
- Testdan o‘tmagan kod `main` ga qo‘shilmaydi. CI: `.github/workflows/ci.yml`.
- Loyiha qoidalari: [CLAUDE.md](CLAUDE.md).
