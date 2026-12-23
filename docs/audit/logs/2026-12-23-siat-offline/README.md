# SIAT oflayn: `warm_cache.py` va kesh orqali import (2026-12-23)

Stek: `docker compose` (`econoai`), API kodi `develop` bilan bir xil SIAT qismida (`fde5572` image), CPU.
Maqsad: namoyishda internet bo‘lmasa, SIAT ko‘rsatkichlarini qidirish va import qilish oxirgi haqiqiy nusxadan
ishlashini va keshda yo‘q ko‘rsatkich aniq xato berishini tekshirish.

| Qadam | Nima qilindi | Natija | Fayl |
|---|---|---|---|
| 1 | `python3 scripts/warm_cache.py` (internet bilan) | barcha qatorlar `OK`: SIAT katalogi (3277 ko‘rsatkich), 1299 va 1326 (2010–2025) | `1-warm-cache-online.log` |
| 2 | API konteyneri ishlamaydigan proksi bilan qayta ishga tushirildi (`offline.override.yml`, `127.0.0.1:9`); konteyner ichidan `https://api.siat.stat.uz` ga so‘rov → `ConnectError` | API tashqi tarmoqqa chiqa olmaydi | — |
| 3 | `connector_cache` dagi barcha 5 ta `siat` yozuvining `expires_at` i 2 kun orqaga surildi | kesh muddati o‘tgan holat | — |
| 4 | `offline_probe.py` | **PASS 5/5**: qidiruv (`stale=True`, 1299 birinchi), 1299 va 1326 kartalari (`stale=True`), import `[1299, 1326]` 2015–2024 → HTTP 201, 140 qator, `Hudud, Yil, siat_1299, siat_1326`, provenance `stale=True`, `is_sample=False`, CC BY 4.0 va «Diqqat: SIAT hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi …» ogohlantirishi; keshda yo‘q 2401 → HTTP 502 «SIAT (siat.stat.uz) javob bermadi (ConnectError).» | `2-offline-probe.log` |
| 5 | API oddiy holatga qaytarildi, `warm_cache.py` qayta | barcha qatorlar `OK`, SIAT yozuvlari jonli yangilandi (`retrieved` 2026-12-23) | `3-warm-cache-online-after.log` |

Buyruqlar (2–4-qadam, stek papkasidan; `offline.override.yml` va `offline_probe.py` yo‘lini moslang):

```bash
docker compose -f docker-compose.yml -f offline.override.yml up -d --wait api
docker compose exec -T postgres psql -U econoai -d econoai -c "update connector_cache set expires_at = now() - interval '2 days' where source='siat'"
python3 offline_probe.py
docker compose up -d --wait api
```

Sinalmagan:
- web sahifadagi «saqlangan nusxa» ogohlantirishi oflayn holatda brauzerda ko‘rilmagan (API javobi tekshirilgan);
- noutbukda Wi‑Fi o‘chirilgan holat (bu yerda faqat API konteynerining tashqi tarmog‘i uzildi);
- kesh 30 kunlik stale chegarasi oxirida (bu yerda yozuvlar 2 kun oldin eskirgan).
