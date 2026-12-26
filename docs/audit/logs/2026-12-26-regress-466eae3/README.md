# Regressiya — integratsiyalangan `develop` 466eae3 (2026-12-26)

2026-12-26 sprintining PR lari (#79 hujjatlar va WB «eski nusxa» tekshiruvi, #80 storage interfeysi + `delete-user`
fayllarni o‘chirishi, #81 Engle–Granger/DiD/FEVD/VAR sharh tekshiruvlari) birlashtirilgandan keyin api va worker
image lari `develop` 466eae3 dan qayta qurildi va mavjud modullar haqiqiy model bilan qayta sinaldi.

- Stek: `docker compose up` (api, worker — 466eae3 dan; web — 4bf84fb dan, chunki undan keyin `apps/web/src` o‘zgarmagan;
  postgres+pgvector).
- LLM: lokal Ollama, `gemma4:e4b`, **CPU** (GPU yo‘q). Embedding: `bge-m3`, `EMBEDDING_NUM_GPU=0`.
- Hech qanday natija taxmin qilinmagan: har bir qator — log faylidagi haqiqiy chiqish.

| # | Tekshiruv | Natija | Log |
|---|---|---|---|
| 1 | `scripts/smoke_test.py --expect-llm` | **82 PASS, ALL PASSED**, `retrieval=hybrid` | `1-smoke.log` |
| 2 | `scripts/demo_scenarios.py --expect-llm --deep --render` | **66 PASS, 0 FAIL, ogohlantirish yo‘q** (3199 s). Ssenariylar bo‘yicha — pastda | `2-demo-deep.log` |
| 3 | Playwright, `E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1`, barcha spec lar | **38 passed, 0 failed** (4.2 daqiqa), spec 16 (SIAT) ham | `3-playwright.log` |

## Demo ssenariylari (2-qator, haqiqiy model)

- **1 — Tadqiqotchi:** ilmiy qidiruv 28 ta ish (17 tasi DOI bilan); Scopus kalitsiz `not_configured`, namuna natija yo‘q;
  2 ta PDF Docling da o‘qildi (7 va 8 bo‘lak); 2 ta savolga `[1]` havolali javob.
- **2 — Iqtisodchi:** panel 224 qator (14 hudud × 16 yil), FE tanlandi (Hausman p = 3.50e-24), ln_Investitsiya = 0.116.
  AI sharhining birinchi qoralamasida 1 ta ziddiyat topildi va bir marta avtomatik qayta yozildi; yakuniy matnda
  7 raqam, tasdiqlanmagan 0, ziddiyat 0. Prognoz 2026–2028 — ETS (damped), naive dan yaxshi.
- **3 — Hisobot:** APA va GOST DOCX (2 grafik, adabiyotlar, SIAT CC BY 4.0); LibreOffice 6 sahifali PDF.
- **4 — Tadqiqot yordamchisi:** mavzular (OpenAlex trendi 2016–2026, 7 manbaga havola, tasdiqlanmagan raqam 0, ziddiyat 0);
  metodologiya `panel_fe_re` (89 s); gipoteza «Tasdiqlanmadi: ta’sir statistik ahamiyatsiz» (p = 0.07385 — to‘g‘ri);
  tavsiyalar: qoralamada 2 ta ziddiyat → bir marta qayta yozildi → yakunda ziddiyat 0, `uses_result=True`;
  chuqur tadqiqot 1973 s, 4 bo‘lim, 20 manba (hammasida DOI yoki URL), 2 ta tuzatish raundi, yakunda
  `failed_parts=[]`, tasdiqlanmagan raqam 0; DOCX `research` bo‘limi bibliografiya bilan.

## Avvalgi regressiya (4bf84fb, 2026-12-25) bilan farq

- Playwright: 37/38 → **38/38** (spec 16 poygasi #78 da tuzatilgan edi).
- Chuqur tadqiqot uzoqroq ishladi (1211 s → 1973 s) — bu safar 4 ta kichik savol/bo‘lim va 20 manba (avval 3 va 15).
  CPU da yozish bosqichi bo‘limlar soniga mutanosib.

## Sinalmagan (bu regressiyada)

- GPU noutbukda ishga tushirish (bu konteynerda GPU yo‘q).
- #81 dagi yangi sharh tekshiruvlari demo ssenariylarida qatnashmaydi (demo da EG/DiD/FEVD yo‘q) — ular unit testlar
  va PR dagi haqiqiy model probasi (`docs/audit/2026-12-26-claims-new-tools.md`) bilan sinalgan.
- Chuqur tadqiqot — 1 ta takrorlash (×3 emas).
