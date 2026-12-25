# Regressiya — integratsiyalangan `develop` 4bf84fb (2026-12-25)

2026-12-25 sprintining barcha PR lari (#73 admin, #74 RAG bge-m3, #75 IMF/OCR e2e + Docling rasm-OCR tuzatishi,
#76 FEVD/Engle–Granger/DiD, #77 sharh tekshiruvlari) birlashtirilgandan keyin to‘liq stek qayta qurildi va
mavjud modullar haqiqiy model bilan qayta sinaldi.

- Stek: `docker compose up` (api, worker, web — `develop` 4bf84fb dan qayta qurilgan image lar; postgres+pgvector).
- LLM: lokal Ollama, `gemma4:e4b`, **CPU** (GPU yo‘q). Embedding: `bge-m3`, `EMBEDDING_NUM_GPU=0`.
- Hech qanday natija taxmin qilinmagan: har bir qator — log faylidagi haqiqiy chiqish.

| # | Tekshiruv | Natija | Log |
|---|---|---|---|
| 1 | `scripts/smoke_test.py --expect-llm` | **82 PASS, ALL PASSED**. Hujjat savoli `retrieval=hybrid` — yuklangan PDF bo‘laklarida `bge-m3` vektorlari bor va savol vektori olindi (aks holda `fulltext`) | `1-smoke.log` |
| 2a | `scripts/demo_scenarios.py --expect-llm --deep --render` (1-urinish) | 1–3-ssenariy hammasi PASS; 4-ssenariyda **FAIL**: «katalogda kamida bitta hisoblanmaydigan metod» degan eskirgan tekshiruv — #76 dan keyin DiD ham hisoblanadi (8/8). Mahsulot xatosi emas; skript tuzatildi (shu PR) | `2a-demo-deep-stale-catalogue-check.log` |
| 2 | o‘sha buyruq, tuzatilgan skript bilan | **66 PASS, 0 FAIL, ogohlantirish yo‘q** (1959 s). Ssenariylar bo‘yicha — pastda | `2-demo-deep.log` |
| 3 | Playwright, `E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1`, barcha spec lar | **37 passed, 1 failed** (3.5 daqiqa): spec 16 — SIAT bloki yopilganini eslab qolish. Sabab: `toggle` hodisasi alohida task, test sahifani «0» saqlanmasdan qayta yukladi (testdagi poyga) | `3-playwright.log` |
| 3b | spec 16, tuzatilgandan keyin, `--repeat-each 5` | **10 passed** (spec ichida 2 ta test × 5) | `3b-playwright-spec16-x5.log` |

## Demo ssenariylari (2-qator, haqiqiy model)

- **1 — Tadqiqotchi:** ilmiy qidiruv 28 ta ish (17 tasi DOI bilan); Scopus kalitsiz `not_configured`, namuna natija yo‘q;
  2 ta PDF Docling da o‘qildi (7 va 8 bo‘lak); 2 ta savolga `[1]` havolali javob.
- **2 — Iqtisodchi:** panel 224 qator (14 hudud × 16 yil), FE tanlandi (Hausman p = 3.50e-24), ln_Investitsiya = 0.116;
  AI sharhida 8 raqam, tasdiqlanmagan 0, ziddiyat 0. Prognoz 2026–2028 — ETS (damped), naive dan yaxshi.
- **3 — Hisobot:** APA va GOST DOCX (2 grafik, jadvallar, adabiyotlar, SIAT CC BY 4.0); LibreOffice 6 sahifali PDF.
- **4 — Tadqiqot yordamchisi:** mavzular (OpenAlex trendi, 8 manbaga havola, tasdiqlanmagan raqam 0, ziddiyat 0);
  metodologiya `panel_fe_re`; gipoteza «Tasdiqlanmadi: ta’sir statistik ahamiyatsiz» (p = 0.07385 — to‘g‘ri);
  tavsiyalar `uses_result=True`, ziddiyat 0; chuqur tadqiqot 1211 s, 3 bo‘lim, 15 manba, 2 ta tuzatish raundi,
  yakunda `failed_parts=[]`, tasdiqlanmagan raqam 0.

## Sinalmagan (bu regressiyada)

- GPU noutbukda ishga tushirish (bu konteynerda GPU yo‘q).
- World Bank «eski nusxa» (`stale`) belgisi ishlayotgan stekda (faqat unit testlar va #75 CI).
- Skanerlangan PDF OCR tezligi bo‘sh mashinada (bu yerda Ollama bilan CPU ulashilgan).
- Chuqur tadqiqot — 1 ta takrorlash (×3 emas).
