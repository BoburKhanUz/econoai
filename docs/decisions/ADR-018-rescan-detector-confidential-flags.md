# ADR-018: Detektor qo‘ygan «maxfiy» belgisini qayta tekshirish (D-01) — ADR-009 ga istisno

**Holat:** Qabul qilingan (2026-12-21, foydalanuvchi qarori: D-01 bo‘yicha 2-variant).

**Kontekst:**
- ADR-009: maxfiy ma’lumot topilsa, belgi **doimiy** bo‘ladi va qaytarib olinmaydi. Datasetlar uchun ham shunday
  (`confidential_reason='sensitive_data'`, API da `PATCH confidential=false` → 409).
- Tuzatishdan oldin detektor to‘liq aniqlikdagi sonning kasr qismini (`str(17.5241796514054)` → `5241796514054`)
  JSHSHIR deb topardi. Natijada World Bank importlari va oddiy Excel eksportlari noto‘g‘ri «maxfiy» bo‘lib,
  AI sharhi faqat lokal modelga yuborilardi (`docs/audit/overnight/data.md`, 2-topilma).
- Detektor tuzatildi (`app/datasets/service.py` `_sensitive_scan`, `app/llm/privacy.py`). Lekin bazada avval
  yaratilgan datasetlarda soxta belgi qolgan bo‘lishi mumkin.
- Variantlar (`docs/audit/overnight/devops.md`): 1) hech narsa qilmaslik; 2) qayta tekshiruvchi bir martalik CLI;
  3) qo‘lda SQL (qayta tekshiruvsiz — haqiqiy topilmani ham o‘chirish xavfi). Foydalanuvchi 2-variantni tanladi.

## Qaror

1. **Buyruq:** `python -m app.cli rescan-confidential [--source worldbank] [--apply]` (`app/datasets/rescan.py`).
   - Sukut bo‘yicha **dry-run**: ro‘yxat chiqaradi, bazani o‘zgartirmaydi.
   - `--apply` dan oldin zaxira olinadi: `python3 scripts/backup.py create`.
2. **Faqat** `confidential=true AND confidential_reason='sensitive_data'` bo‘lgan datasetlar ko‘riladi.
   Foydalanuvchi qo‘ygan belgi (`'user'`) hech qachon o‘zgartirilmaydi.
3. Har bir dataset saqlangan tozalangan CSV dan o‘qiladi va **joriy** detektor (`_sensitive_scan`) bilan qayta
   tekshiriladi:
   - topilma bor → belgi o‘zgarishsiz qoladi;
   - fayl o‘qilmadi → belgi o‘zgarishsiz qoladi, buyruq 1 bilan tugaydi;
   - topilma yo‘q → (`--apply` bilan) `confidential=false`, `confidential_reason=null`, `privacy_flags=[]`.
4. Belgi olib tashlangan datasetning hisobotiga audit qatori qo‘shiladi (sana va avvalgi belgi), «Shaxsiy/maxfiy
   ma’lumot aniqlandi…» qatori olib tashlanadi.
5. Bu ADR-009 dagi «belgi qaytarilmaydi» qoidasiga **yagona** istisno: faqat administrator, faqat terminaldan,
   faqat detektor xatosi uchun. API va UI da belgini olib tashlash imkoniyati paydo bo‘lmaydi.

## Oqibatlar
- Soxta belgili datasetlar yana bulut yo‘nalishiga yaroqli bo‘ladi (bulut faqat `LLM_CLOUD_ENABLED=true` da;
  sukut bo‘yicha o‘chiq, shuning uchun lokal namoyishda farq sezilmaydi).
- Foydalanuvchi soxta belgili datasetni o‘zi «maxfiy» qilmoqchi bo‘lgan bo‘lsa, buni qila olmagan (belgi allaqachon
  bor edi). Shuning uchun dry-run ro‘yxatida egasi ko‘rsatiladi: administrator ularga xabar beradi, foydalanuvchi
  kerak bo‘lsa datasetni qayta «maxfiy» qiladi (`reason='user'`).
- Qamrov faqat datasetlar. Hujjatlar (`documents.confidential_reason`) va suhbatlar (`local_only_reason`) uchun
  xuddi shunday savol ochiq qoladi: ular uchun qayta tekshiruv alohida qaror va ish (backlog).
- Testlar: `services/api/tests/integration/test_rescan_confidential.py` (haqiqiy Postgres, sintetik jadvallar).

## Tekshiruv (2026-12-21)
- `uv run pytest -q`: 686 passed (6 tasi yangi, `test_rescan_confidential.py`).
- Ishlab turgan Docker stek (`develop` `9216697` + shu o‘zgarish), log `docs/audit/logs/2026-12-21-d01-rescan-stack.log`:
  - stek bazasida dataset **0 ta** edi, dry-run: «Jami: 0» — tuzatadigan haqiqiy soxta belgi yo‘q;
  - sintetik dataset (to‘liq aniqlikdagi o‘nli sonlar) yuklandi → `confidential=false` (tuzatilgan detektor);
    eski holat SQL bilan taqlid qilindi → dry-run «olib tashlanadi», API da hali `true`; `--apply` → API da `false`,
    hisobotda audit qatori; ikkinchi dry-run «Jami: 0»; sintetik dataset va vaqtinchalik foydalanuvchi o‘chirildi.
- `--apply` dan oldingi `backup.py create` bu sinovda bajarilmadi (sintetik ma’lumot, keyin o‘chirildi).
