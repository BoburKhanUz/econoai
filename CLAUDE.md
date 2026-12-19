# CLAUDE.md — EconoAI loyiha qoidalari

Bu fayl Claude Code (va boshqa AI yordamchilar) uchun EconoAI repozitoriysida ishlash qoidalarini belgilaydi.
Manba: asosiy loyiha topshirig‘i (2026-12-19) va `docs/audit/2026-12-19-repository-audit.md`.

## Loyiha
EconoAI — Economic Intelligence & Research Platform. Iqtisodiyot fakulteti o‘qituvchilari, tadqiqotchilar,
doktorant/magistrant va talabalar uchun (dastlab 10–30 foydalanuvchi). MVP namoyishi: **2027-01-17**.
Tamoyil: «Ko‘rsatilmaydi! Bajariladi.»

## Qat’iy doira — faqat ikkita yo‘nalish
- **A. Scientific Research AI** — mavzu, ilmiy qidiruv, PDF tahlili, literature review, metodologiya,
  gipoteza, statistik/ekonometrik hisob, natijalarni sharhlash, iqtiboslar.
- **B. Economic Problem Analysis AI** — makro/mikro tahlil, ko‘rsatkichlar dinamikasi, hududlar va tarmoqlar,
  bog‘liqliklar, ekonometrik modellar, prognoz, sabab-oqibat, ssenariylar, dalilga asoslangan tavsiyalar.

Uchinchi modul qo‘shilmaydi. Doirani kengaytirish faqat foydalanuvchi tasdig‘i bilan.

## Ish qoidalari
1. Mavjud kodni tushunmasdan qayta yozma; ishlaydigan funksiyani o‘chirma.
2. Tasdiqlanmagan texnologiyani qo‘shma. Yangi dependency — avval litsenziya, faollik va testlarni tekshir,
   `docs/decisions/` da qisqa ADR yoz.
3. Tayyor ochiq kodli kutubxonalardan foydalanish birinchi o‘rinda (statsmodels, linearmodels, docling, ...).
4. Katta vazifani kichik bosqichlarga bo‘l; har bosqichda kod va test natijasini ko‘rsat.
5. Ishlamaydigan funksiyani ishlayapti deb ko‘rsatma. Sinalmagan narsa — "sinalmagan" deb yoziladi.
6. **Mock data va haqiqiy API natijasi hech qachon aralashtirilmaydi.** Mock/fixture faqat `tests/` ichida,
   UI da namuna ma’lumot bo‘lsa, aniq "namuna" belgisi bilan.
7. API kalitlari, `.env`, tokenlar GitHub ga joylanmaydi. Faqat `.env.example` (bo‘sh qiymatlar bilan).
   Repozitoriy **public** — buni doim yodda tut.
8. Har bir yangi modul uchun hujjat (README yoki docs/) va test yoziladi.
9. Foydalanuvchiga chiqadigan matn va natijalar — **o‘zbek tilida** (lotin). Kod, izoh, commit — ingliz tilida bo‘lishi mumkin.
10. Raqamli natija (statistika, koeffitsient, prognoz) faqat haqiqiy hisob-kitobdan olinadi — LLM raqam o‘ylab topmaydi.
    LLM hisoblash vositalarini chaqiradi va natijani sharhlaydi.
11. Har bir ilmiy da’vo manbaga (DOI/URL) bog‘lanadi; manbasiz iqtibos ko‘rsatilmaydi.

## Litsenziya qoidalari
- LICENSE fayli yo‘q repozitoriy kodi ko‘chirilmaydi (faqat g‘oya sifatida o‘rganiladi).
- AGPL (masalan SearXNG) — faqat alohida, o‘zgartirilmagan konteyner sifatida ishlatiladi; kodiga o‘zgartirish kiritilsa,
  manba kodini ochish majburiyati yuzaga keladi.
- FSL / "source-available" litsenziyalar (masalan FSL-1.1) — ishlatilmaydi.
- MinerU — Apache-2.0 + qo‘shimcha shartlar (onlayn xizmatda MinerU ishlatilganini ko‘rsatish majburiyati).

## Ma’lumot manbalari
- Scopus: faqat rasmiy Elsevier API va institutsional ruxsat orqali. **Scraping taqiqlanadi.**
  CiteScore ko‘rsatilganda Scopus sarlavha sahifasiga havola beriladi (Elsevier talabi).
- Scopus funksiyasi API kaliti va obuna tasdiqlanmaguncha "ishlaydi" deb e’lon qilinmaydi.
- Ochiq manbalar: OpenAlex, Crossref, Semantic Scholar, arXiv — har birining foydalanish shartlari va limitlari hurmat qilinadi.

## Arxitektura (tasdiqlanishi kutilmoqda — audit hisobotiga qarang)
- `apps/web` — Next.js + TypeScript (asosiy UI; Streamlit asosiy UI emas).
- `services/ai` — Python 3.11 + FastAPI (AI, hujjatlar, statistika, ekonometrika, prognoz, hisobotlar).
- PostgreSQL (+ pgvector taklif qilingan), Redis (fon vazifalari), LangGraph (agent oqimi), Docker Compose.
- Go backend — MVP uchun tasdiqlanmagan (audit hisobotidagi tavsiyaga qarang).

## Branch strategiyasi
- `main` — barqaror, sinovdan o‘tgan. `develop` — integratsiya. `feature/...` — alohida vazifa.
- Testdan o‘tmagan kod `main` ga qo‘shilmaydi.

## Buyruqlar
Kod hali yo‘q. Skelet yaratilgach bu yerga qo‘shiladi: o‘rnatish, ishga tushirish, testlar, lint.
