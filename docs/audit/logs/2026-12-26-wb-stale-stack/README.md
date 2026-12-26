# World Bank «eski nusxa» (stale) belgisi — ishlayotgan stekda (2026-12-26)

PR #75 qo‘shgan World Bank stale-if-error belgisini haqiqiy stekda (`develop` 34b12d1 bilan bir xil kod, regressiya
steki) tekshirish. LLM ishlatilmaydi.

| Qadam | Nima qilindi | Natija | Log |
|---|---|---|---|
| 1 | Onlayn import: `FP.CPI.TOTL.ZG`, `NY.GDP.MKTP.KD.ZG`, UZB, 2010–2024 (kesh to‘ladi) | 201, 15 qator, `stale=False`, `is_sample=False`, ogohlantirish yo‘q — **PASS** | `1-online.log` |
| 2 | `api` konteyneri tashqi tarmoqsiz (`offline.override.yml`); World Bank kesh yozuvlari (5 ta) muddati 2 kun oldin tugagan qilib qo‘yildi | tashqariga so‘rov `ConnectError` bilan yiqildi | `2-offline-setup.log` |
| 3 | Xuddi shu import oflayn | 201, 15 qator, `stale=True`, `is_sample=False`; hisobotda «Diqqat: World Bank hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi (…: 2026-12-26). Ma’lumot eskirgan bo‘lishi mumkin.» — **PASS** | `3-offline.log` |
| 3b | Hech qachon keshlanmagan ko‘rsatkich (`SL.UEM.TOTL.ZS`) oflayn | 502, «World Bank javob bermadi (ConnectError). Data360 zaxirasi ham: …», ma’lumot qaytmadi — **PASS** | `3-offline.log` |
| 4 | Tarmoq qaytarildi | `api.worldbank.org` 200 | `4-restore.log` |

Buyruq: `python3 wb_stale_probe.py online|offline` (stek papkasidan). Vaqtinchalik foydalanuvchi har safar o‘chirildi.
Birinchi onlayn urinishda skriptdagi `delete-user --yes` bayrog‘i xato edi (CLI da yo‘q), foydalanuvchi qo‘lda
o‘chirildi va skript tuzatilib qayta ishga tushirildi; `1-online.log` — tuzatilgan skript natijasi.

Sinalmagan: web sahifada ogohlantirish ko‘rinishi (skrinshot olinmagan; ogohlantirish dataset hisobotida, API javobida bor).
