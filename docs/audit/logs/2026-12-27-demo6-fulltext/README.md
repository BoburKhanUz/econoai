# 6-senariy to‘liq matn bilan (2026-12-27)

Stek: `docker compose`, lokal `gemma4:e4b`, CPU (GPU yo‘q), bulut modellari o‘chiq. Buyruq:
`python3 scripts/demo_scenarios.py --only 6 --repeat 3 --expect-llm --render`.

| Fayl | API kodi | Natija |
|---|---|---|
| `1-before-fix-x3.log` | `5184798` | 1/3 (357 s) va 2/3 (449 s) o‘tdi; **3/3 yiqildi**: AI o‘qigan yagona maqola xulosaga kiradigan 6 ta ish orasida emas edi |
| `2-offline.log` | `853d9cb` | API tashqi tarmoqsiz (`offline.override.yml`), kesh muddati o‘tgan: 1/1 o‘tdi (687 s; bir qismida testlar parallel ketgan) |
| `3-after-fix-x3.log` | `90d6902` | 3/3 o‘tdi (438, 439, 439 s), ogohlantirishsiz; har safar 3 ta ochiq to‘liq matn |

Yiqilish sababi: `number_works` ro‘yxatni o‘zi ichidan o‘qib saralagan (Python da `list.sort` paytida ro‘yxat bo‘sh
ko‘rinadi), shuning uchun oltinchidan keyingi o‘qilgan ish yuqoriga chiqmagan. O‘sha takrorda model qidiruvga
«Relationship» tushunchasini ham qo‘shgan edi. Ikkalasi tuzatildi va birlik testi bilan qoplandi.

Sinalmagan: GPU noutbuk; Wi‑Fi o‘chirilgan noutbuk (bu yerda faqat API konteynerining tashqi tarmog‘i uzildi);
oldin so‘ralmagan savol oflayn holatda (kesh bo‘lmasa, ma’lumot topilmaydi).
