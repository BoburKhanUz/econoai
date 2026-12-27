# Regressiya: AI suhbat birlashgandan keyin (2026-12-27)

Bulut mashina (4 CPU, GPU yo‘q), model `gemma4:e4b` (Ollama), bulut modellari o‘chiq. Stek: `api`/`worker` —
`2816e10`, `web` — `1563dad` (PR #91–#93 kodi).

| Tekshiruv | Natija |
|---|---|
| `smoke_test.py --expect-llm` | hammasi o‘tdi (`smoke.log`) |
| `demo_scenarios.py --expect-llm --deep --render` | 1/1 o‘tdi, 96 PASS, 0 FAIL, 1 WARN, 4303 s (`demo-deep.log`) |

| Ssenariy | Natija |
|---|---|
| 1 — Tadqiqotchi | o‘tdi |
| 2 — Iqtisodchi | o‘tdi |
| 3 — Hisobot | o‘tdi |
| 4 — Tadqiqot yordamchisi, chuqur tadqiqot | o‘tdi, 1 WARN |
| 5 — Xo‘jalik: foyda va rentabellik (namuna ma’lumot) | o‘tdi |
| 6 — AI suhbat, davom savoli, ilmiy qidiruv, Word hisobot | o‘tdi |

**WARN sababi:** tekshiruvchining xatosi. Model tavsiyalarda to‘g‘ri yozgan: «… ahamiyatli bo'lmasa-da
(p = 0.0738517) …», `app/analysis/claims.py` esa «bo'lmasa-da» ni inkor deb tanimagan. Shu PR da tuzatildi,
gap testga qo‘shildi. Tuzatishdan keyin haqiqiy model bilan qayta yurgizilmagan.
