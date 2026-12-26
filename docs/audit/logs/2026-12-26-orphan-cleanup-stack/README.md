# Yetim fayllarni tozalash — haqiqiy stekda sinov (2026-12-26)

`python -m app.cli cleanup-orphan-files` (ADR-024 qo‘shimchasi) namoyish stekining `appdata` hajmida sinaldi.
api image shu branchdan qayta qurilgan (`c7178ff`); worker, web, postgres — `develop` 466eae3 dagi stek.
Hech bir natija taxmin qilinmagan: har bir qator — log faylidagi haqiqiy chiqish.

| # | Qadam | Natija | Log |
|---|---|---|---|
| 1 | dry-run (birinchi versiya `fee5af5`, to‘liq ro‘yxat) | 99 ta yetim fayl: 10 ta `uploads/*.pdf`, 89 ta `datasets/*` (eng yangisi 2026-12-22, ya’ni eski `delete-user` qoldirganlari); bazada fayl qatori **0** | `1-dry-run-full-list.log` |
| — | topilgan xavf | bazada fayl qatori umuman yo‘q bo‘lsa, hamma fayl «yetim»: bu yerda to‘g‘ri, lekin noto‘g‘ri/bo‘sh `DATABASE_URL` ham aynan shunday ko‘rinadi. Tuzatildi: `--apply` bu holda `--allow-empty-db` siz rad etiladi (`c7178ff`) | — |
| 2 | `--apply` (`--allow-empty-db` siz) | **rad etildi, exit 2**, hech narsa o‘chmadi | `2-stack-run.log` §2 |
| 3–4 | vaqtinchalik foydalanuvchi + CSV yuklash, so‘ng dry-run | 101 fayl; bazada 2 ta fayl joyi, ikkalasi omborda topildi; yetim 99 | §3–4 |
| 5 | `scripts/backup.py create` | 101 fayl, 14 jadval zaxiralandi | §5 |
| 6 | `--apply` | **99 ta o‘chirildi, 0 xato**, exit 0 | §6 |
| 7 | qayta dry-run | yetim 0 (idempotent) | §7 |
| 8 | qatori bor to‘plam API orqali | 200, preview 2 qator — saqlangan fayl o‘qiladi | §8 |
| 9–10 | `delete-user` (fayllar: 2), yakuniy dry-run | 0 fayl, yetim 0 | §9–10 |
| 11 | `scripts/smoke_test.py` (LLM siz), keyin `--min-age-hours 0` | **71 PASS, ALL PASSED**; smoke dan keyin yangi yetim fayl yo‘q | `3-smoke-after-cleanup.log` |

`stack_run.sh` — 2–10-qadamlar skripti (`REPO=<stek papkasi> bash stack_run.sh`).

## Sinalmagan

- Yuklash davomida (fayl yozilgan, qator hali commit qilinmagan) parallel `--apply` — faqat integratsiya testida
  modellashtirilgan (`--min-age-hours` va o‘chirishdan oldin qatorlarni qayta o‘qish); stekda poyga sinalmagan.
- S3 backend (yo‘q).
