# Storage interfeysi (ADR-024) — haqiqiy stekda tekshiruv (2026-12-26)

`feature/storage-interface` (be9b58f) dan `api` va `worker` image lari qayta qurildi, regressiya stekida
(`docker compose`, CPU, `gemma4:e4b`, `bge-m3`) quyidagilar bajarildi:

| Buyruq | Natija | Log |
|---|---|---|
| `python3 scripts/smoke_test.py --expect-llm` | 82 PASS, **ALL PASSED**; PDF yuklash → Docling (`local_path` orqali) → `retrieval=hybrid`; DOCX; dataset yuklash, ko‘rish, tahlil | `1-smoke.log` |
| `python3 scripts/backup_check.py` | **BACKUP CHECK PASSED**: `backup.py drill` (102/102 fayl sha256 mos), o‘chirish → tiklash, xuddi shu parol bilan kirish, tiklangan dataset va hujjat, qayta hisob bir xil | `2-backup-check.log` |

Qo‘shimcha kuzatuv: stek volumeida bazada qatori yo‘q 10 ta PDF va 89 ta dataset fayli bor; eng yangisi
2026-12-22 dan — `delete-user` ilgari fayllarni o‘chirmagani sababli qolgan eski qoldiqlar (shu PR da tuzatildi).
Bugungi smoke va backup tekshiruvi yangi qoldiq qoldirmadi. Eski qoldiqlarni tozalash vositasi yo‘q (alohida vazifa).
