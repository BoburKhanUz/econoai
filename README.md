# EconoAI

**Economic Intelligence & Research Platform** — iqtisodiy ilmiy tadqiqotlar va iqtisodiy muammolarni
professional tahlil qilish uchun AI platforma. MVP namoyishi: **2027-yil 17-yanvar**.

> Holat: **0-bosqich — platforma skeleti.** Hozircha faqat infratuzilma ishlaydi
> (frontend, backend, ma’lumotlar bazasi, fon vazifalari). AI funksiyalari keyingi bosqichlarda.

## Tez boshlash (lokal, Docker)
Kerak: Docker + Docker Compose.

```bash
git clone https://github.com/BoburKhanUz/econoai.git && cd econoai
```

```bash
cp .env.example .env
```

`.env` faylida `POSTGRES_PASSWORD` ni to‘ldiring (faqat harf va raqamlar). Keyin:

```bash
docker compose up -d --build --wait
```

```bash
python3 scripts/smoke_test.py
```

- Web: http://localhost:3000
- API hujjati: http://localhost:8000/api/docs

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
