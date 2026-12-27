# Yakuniy regressiya, 3-yanvar namoyishidan oldin (2026-12-27)

Kod: `develop` `f65af49`. Bulut mashina (4 CPU, GPU yo‘q), lokal `gemma4:e4b` va `bge-m3`, bulut modellari o‘chiq.
`api` va `web` image lari shu koddan; `worker` da diskda joy yetmagani uchun eski image ga shu kod ulangan
(volume) — to‘liq image ni CI yig‘ib tekshiradi.

| Tekshiruv | Natija | Fayl |
|---|---|---|
| `smoke_test.py --expect-llm` | o‘tdi: 87 PASS, 0 FAIL, 1 WARN (OpenAlex kalitsiz qidiruvni vaqtincha cheklagan, HTTP 429) | `1-smoke.log` |
| Playwright, haqiqiy model (`E2E_EXPECT_LLM`, `E2E_EXPECT_PLAN`, `E2E_EXPECT_CITATIONS`) | 46/46, 22 daqiqa | `2-playwright.log` |
| `demo_scenarios.py --expect-llm --deep --render` | 1/1: 98 PASS, 0 FAIL, 0 WARN, 3930 s | `3-demo-deep.log` |
| `backup_check.py` (to‘liq o‘chirish va tiklash) | o‘tdi: 15 jadval, 20 fayl mos | `4-backup-check.log` |

| Ssenariy | PASS |
|---|---|
| 1 — Tadqiqotchi | 15 |
| 2 — Iqtisodchi | 8 |
| 3 — Hisobot | 18 |
| 4 — Tadqiqot yordamchisi, chuqur tadqiqot (1543 s) | 23 |
| 5 — Xo‘jalik: foyda va rentabellik (namuna ma’lumot) | 12 |
| 6 — AI suhbat, to‘liq matn, Word hisobot | 21 |

(Yana 1 PASS — vaqtinchalik foydalanuvchining kirishi.)

## Topilgan nuqson
Avtomatik tekshiruvlar o‘tgan, lekin suhbatning Word hisobotida `$r\_squared$` xom holda qolgan (hujjat matni
o‘qib chiqilganda topildi). Web `plainMath.ts` da tozalardi, hisobot — yo‘q. Tuzatildi: `app/reports/plain_math.py`,
o‘sha qoidalar; faqat AI matniga qo‘llanadi, foydalanuvchi matni o‘zgarmaydi. `β_{investitsiya}` ikkala joyda
`β_investitsiya` bo‘ldi.

Tuzatilgan kodda: backend 1299 + 209 + 190, web 80 test; 6-senariy haqiqiy model bilan 1/1 (560 s,
`5-demo6-fixed.log`), Playwright 02 va 19 — 9/9 (`6-playwright-fixed.log`). Bu takrorda hisobot toza; model har
safar LaTeX yozmagani uchun aynan topilgan ibora birlik testida qoplangan. Qolgan ssenariylar tuzatishdan keyin
qayta yurgizilmagan.

## Sinalmagan
GPU noutbukda suhbat (6-senariy) va shu versiya; noutbukda Wi‑Fi o‘chirilgan holat; Microsoft Word; 10–30
foydalanuvchining bir vaqtda ishlashi.
