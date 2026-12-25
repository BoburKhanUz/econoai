# EconoAI

**Economic Intelligence & Research Platform** — iqtisodiy ilmiy tadqiqotlar va iqtisodiy muammolarni
professional tahlil qilish uchun AI platforma. MVP namoyishi: **2027-yil 17-yanvar**.

> Holat: **5-bosqich — tadqiqot yordamchilari** (`feature/research`), 1–4-bosqichlar ustiga.
> Ishlaydi:
> - email/parol bilan kirish, o‘zbekcha SSE chat, local-first marshrutlash, maxfiy ma’lumot bulutga yuborilmaydi;
> - **ochiq ilmiy bazalar**: OpenAlex, Crossref, arXiv bo‘yicha qidiruv (DOI, manba belgisi, kesh);
>   Semantic Scholar — faqat kalit bilan; Scopus — faqat institutsional kalit bilan (hozir `not_configured`);
> - AI so‘rov generatori (tushunchalarni AI ajratadi, so‘rovni kod tuzadi);
> - PDF yuklash → Docling (worker) → parchalar (bo‘lim, sahifa) → savolga [n] iqtiboslar bilan javob;
> - **ma’lumot tahlili**: CSV/XLSX yuklash va aniq tozalash hisoboti, World Bank WDI importi (CC BY 4.0);
>   tavsifiy statistika, korrelyatsiya, OLS, panel FE/RE + Hausman, ARIMA/ETS prognoz (ishonch oralig‘i bilan);
>   SVG grafiklar; AI yordamchi vosita tanlaydi (rejadagi ma’lum xatolar dastur tomonidan tuzatiladi va ko‘rsatiladi) va natijani sharhlaydi — sharhdagi har bir raqam hisob bilan tekshiriladi;
> - **shaxsiy manbalar kutubxonasi** (Crossref bilan boyitish), APA 7 va GOST R 7.0.100-2018 iqtiboslari;
>   AI adabiyotlar sharhi ([n] iqtiboslar, manbasiz xatboshi va raqamlar tekshiriladi);
>   **DOCX hisobot** (jadvallar, grafiklar, AI sharhi, bibliografiya; LibreOffice da tekshirilgan, MS Word da sinalmagan);
> - namoyish: haqiqiy SIAT ma’lumotlari (`demo/`), 3 senariy skripti, [foydalanuvchi qo‘llanmasi](docs/user-guide/README.md);
> - **tadqiqot yordamchisi** (`/research`): OpenAlex nashrlar dinamikasi asosida mavzu takliflari ([n] iqtiboslar);
>   tekshirilgan DOI li usullar katalogidan metodologiya, H0/H1 gipotezalar va ularning deterministik testi
>   (panelda FE/RE — Hausman); hisob natijasi [R] va manbalar [n] asosida tavsiyalar — AI matni dastur tomonidan tekshiriladi.
>   Sinov holati: soxta model bilan avtomatik testlar; mavzu, metodologiya, gipoteza testi va tavsiyalar lokal `gemma4:e4b`
>   (CPU) bilan namoyish skriptida 2 marta o‘tgan ([tekshiruv hisoboti](docs/audit/2026-12-19-stage5-verification.md));
> - **chuqur tadqiqot** (LangGraph, fon vazifasi, ADR-016): savol → kichik savollar → ilmiy qidiruv → bo‘limlar →
>   tekshiruv va ≤2 marta qayta yozish → DOCX bo‘limi. Server qismi lokal `gemma4:e4b` (CPU) bilan 2 marta boshidan
>   oxirigacha ishlagan (26–46 daqiqa); «Chuqur tadqiqot» web tabi faqat mock bilan sinalgan.
> **Model `.env` da beriladi.** Spike 5 (CPU) taklifi: `LLM_OLLAMA_MODEL=gemma4:e4b`, embedding `bge-m3` (ADR-010). RTX 3060 Laptop da: `100% GPU`, 79–95 tok/s (2026-12-23, `docs/user-guide/namoyish-noutbuk.md`).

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

- Web: http://localhost:3000 (chat: `/chat`, ilmiy qidiruv: `/search`, hujjatlar: `/documents`,
  tahlil: `/analysis`, kutubxona va hisobotlar: `/reports`, tadqiqot yordamchisi: `/research`)
- API hujjati: http://localhost:8000/api/docs
- Smoke test vaqtinchalik foydalanuvchi yaratib, oxirida o‘chiradi. Model sozlangan bo‘lsa, `--expect-llm` bilan
  haqiqiy javobni ham talab qiladi.
- Namoyish senariylari (takror bilan): `python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --render`
  — qarang [docs/user-guide/namoyish-senariylari.md](docs/user-guide/namoyish-senariylari.md). 1–3-senariylar qabul
  sinovidan o‘tgan; 4-senariy (`--deep` bilan) lokal `gemma4:e4b` bilan 2 marta o‘tgan (1 marta 3 takror emas) —
  [natijalar](docs/audit/2026-12-19-stage5-verification.md).

Hujjatlar: `worker` image Docling, CPU torch va Tesseract OCR bilan alohida quriladi (jami ~4.8 GB, Docling
modellari bilan). Skanerlangan PDF sahifalari Tesseract bilan o‘qiladi (o‘zbek lotin/kirill, rus, ingliz;
[ADR-020](docs/decisions/ADR-020-ocr-scanned-pdf.md), [ocr.md](docs/user-guide/ocr.md)).
Docling modellari (layout, jadval tuzilmasi, RapidOCR) image ni qurishda bir marta yuklanadi va image ichida qoladi
(`/opt/docling-models`): hujjat tahlili internet talab qilmaydi. Semantik qidiruv
uchun hostdagi Ollama ga embedding modelini yuklang (`ollama pull bge-m3`) va `.env` da `EMBEDDING_MODEL=bge-m3`
deb yozing; bo‘sh bo‘lsa, faqat matnli qidiruv ishlaydi.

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
| `scripts/` | smoke test, namoyish senariylari, namoyish ma’lumotlarini yaratish |
| `demo/` | namoyish ma’lumotlari (SIAT, CC BY 4.0) va o‘quv PDF lari ([README](demo/README.md)) |
| `docs/user-guide/` | o‘zbekcha foydalanuvchi qo‘llanmasi va namoyish senariylari |
| `spikes/` | texnologiya sinovlari (production kod emas) |
| `docs/audit/` | repozitoriy auditi, spike natijalari |
| `docs/architecture/` | MVP arxitekturasi |
| `docs/decisions/` | arxitektura qarorlari (ADR) |

## Ishlab chiqish
- Branchlar: `main` (barqaror) ← `develop` (integratsiya) ← `feature/...`
- Testdan o‘tmagan kod `main` ga qo‘shilmaydi. CI: `.github/workflows/ci.yml`.
- Loyiha qoidalari: [CLAUDE.md](CLAUDE.md).
