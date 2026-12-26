# ADR-024: Fayl ombori interfeysi (`Storage`) — MVP da faqat `LocalStorage`

**Holat:** Qabul qilingan (backend `services/api/app/storage/`; ADR-007 va’dasining bajarilishi).

**Sana:** 2026-12-26

## Kontekst
- ADR-007: «Fayllar `Storage` interfeysi orqali (MVP: lokal volume); S3-mos ombor keyin, kodni o‘zgartirmasdan.»
- Muvofiqlik auditi (`docs/audit/2026-12-20-concept-compliance-audit.md`, 7-bo‘lim): interfeys kodda yo‘q edi —
  `documents/service.py` va `datasets/service.py` fayllarni to‘g‘ridan-to‘g‘ri diskka yozar, o‘qir va o‘chirar edi.
- Foydalanuvchi fayllari: yuklangan hujjatlar (PDF/DOCX), ma’lumotlar to‘plamining asl fayli va tozalangan CSV.
  Hisobotlar (DOCX) xotirada yaratiladi va diskka yozilmaydi; Docling modellari image ichida — ular foydalanuvchi
  fayli emas.
- Namoyishdan oldingi refaktor: mavjud hajmlar (`appdata`), bazadagi yo‘llar va `scripts/backup.py`
  o‘zgarishsiz ishlashi shart. Yangi dependency yo‘q.

## Qaror
1. **`app/storage/` moduli**: `Storage` protokoli (`base.py`), `LocalStorage` (`local.py`), `get_storage()`
   (`factory.py`). Backend konfiguratsiyadan: `STORAGE_BACKEND` (sukut `local`; boshqa qiymat sozlamalar
   tekshiruvida rad etiladi).
2. **Kalit va joylashuv.** Chaqiruvchi faylni *kalit* bilan nomlaydi (ombor ildiziga nisbiy POSIX yo‘l, `..` va
   absolyut yo‘l rad etiladi): `uploads/<uuid>.<ext>`, `datasets/<uuid>.csv`, `datasets/<uuid>.orig<ext>`.
   `save(key, data)` *joylashuv* satrini qaytaradi va u bazaga yoziladi (`documents.storage_path`,
   `datasets.data_path`, `datasets.original_path`). Keyingi amallar shu joylashuvni oladi. Ustunlar va migratsiya
   o‘zgarmadi.
3. **Protokol** (faqat kerak bo‘lgani):
   - `save(key, data: bytes) -> str` — butun faylni yozadi (bir xil kalit — almashtiradi);
   - `open(location) -> BinaryIO` — o‘qish uchun (pandas `read_csv` fayl obyektidan o‘qiydi, `nrows` bilan oqimda);
     fayl yo‘q bo‘lsa `FileNotFoundError`;
   - `local_path(location)` — kontekst menejeri, haqiqiy fayl yo‘lini beradi (Docling, pypdfium2 yo‘l talab
     qiladi);
   - `delete(location)` — fayl yo‘q bo‘lsa xato emas (idempotent);
   - `exists(location) -> bool`;
   - `list_files(prefix) -> list[StoredFile]` — prefiks (`uploads`, `datasets`) ostidagi fayllar: `save` qaytargan
     joylashuv, hajm, o‘zgartirilgan vaqt (UTC). Faqat yetim fayllarni tozalash uchun (pastda, qo‘shimcha).
4. **`LocalStorage` eski xatti-harakatni aynan saqlaydi**: joylashuv = `str(Path(STORAGE_DIR) / key)` — avvalgi
   formula bilan bir xil (nisbiy `./data` da ham); papka `save` da yaratiladi; `local_path` faylning o‘zini
   beradi (nusxasiz); CSV baytlari avvalgi `frame.to_csv(path)` bilan bir xil (UTF-8, `os.linesep`). O‘qish va
   o‘chirish avvalgidek istalgan yo‘lni qabul qiladi (STORAGE_DIR ko‘chgan bo‘lsa eski qatorlar, `eval_rag.py`
   korpusi); faqat `save` ildiz bilan cheklangan. Testlar: `tests/unit/test_storage.py`,
   `test_stored_path_equals_the_pre_storage_layout` (hujjatlar), `test_stored_paths_equal_the_pre_storage_layout`
   (to‘plamlar).
5. **S3 implementatsiyasi qo‘shilmaydi** (MVP da kerak emas, dependency talab qiladi). Faqat ulanish nuqtasi.

## S3-mos backend qanday ulanadi (keyin)
- `app/storage/s3.py` da `S3Storage` (masalan `boto3`, Apache-2.0 — o‘sha paytda alohida ADR bilan),
  `config.py` da `storage_backend: Literal["local", "s3"]` va bucket/endpoint sozlamalari (kalitlar faqat `.env`
  da), `factory.py` da bitta tarmoq. Chaqiruvchi kod o‘zgarmaydi.
- **Joylashuv formati** `s3://<bucket>/<key>`. Backend o‘ziga tegishli bo‘lmagan joylashuvni (masalan eski lokal
  yo‘l) aniq xato bilan rad etishi kerak — jimgina boshqa faylni o‘qimasligi kerak.
- **Docling uchun lokal nusxa**: `local_path` obyektni vaqtinchalik faylga (worker ning `/tmp` ida, asl kengaytma
  bilan, chunki Docling formatni kengaytmadan ham aniqlaydi) yuklab beradi va chiqishda **har doim** (xato bo‘lsa
  ham) o‘chiradi. Fayl faqat o‘qish uchun.
- **O‘chirish semantikasi**: `delete` idempotent; foydalanuvchi hujjat yoki to‘plamni o‘chirganda obyekt darhol
  o‘chiriladi. Bucket da versiyalash yoqilgan bo‘lsa, eski versiyalarning saqlanish muddati hujjatlashtiriladi
  (maxfiy fayllar «o‘chirildi» deb ko‘rsatilib, ombor ichida qolmasligi uchun lifecycle qoidasi).
- **Mavjud ma’lumotni ko‘chirish**: fayllarni bucket ga nusxalash va bazadagi uchta ustunni yangi joylashuvga
  yozish — alohida, qaytariladigan skript (avval `backup.py create`). Aralash holat (bir qism lokal, bir qism S3)
  qo‘llab-quvvatlanmaydi.
- **Zaxira**: `scripts/backup.py` hozir `appdata` hajmidagi `uploads/` va `datasets/` ni `tar` qiladi va har
  faylning sha256 sini manifestga yozadi. S3 da bu qism bucket dan yuklab olish/qaytarish bilan almashtirilishi
  yoki bucket versiyalash/replikatsiyasi bilan hujjatlashtirilishi shart; `backup_check.py` (CI e2e) S3 bilan
  ham o‘tishi kerak. Bu bajarilmaguncha S3 backend «ishlaydi» deb e’lon qilinmaydi.
- **Yozish butunligi**: `save` qaytgandan keyin fayl to‘liq o‘qiladigan bo‘lishi kerak (S3 PUT shunday);
  baza qatori fayl yozilgandan keyin yaratiladi (hozirgi tartib).

## Oqibatlar
- Fayl bilan ishlovchi kod faqat `get_storage()` orqali; yangi foydalanuvchi fayli turi qo‘shilsa — yangi kalit
  prefiksi va (lokal) `backup.py` dagi `DATA_DIRS` ga qo‘shish.
- Tuzatildi (shu PR da): ilgari `python -m app.cli delete-user` hujjat va to‘plam qatorlarini `ON DELETE CASCADE`
  bilan o‘chirar, fayllar esa omborda qolardi (maxfiy belgilanganlari ham). Endi fayl joylari avval yig‘iladi,
  foydalanuvchi o‘chirilib commit qilingach, har biri `get_storage().delete(...)` bilan o‘chiriladi (web da
  foydalanuvchini o‘chirish endpointi yo‘q). Testlar: `test_cli_delete_user_removes_*`.

## Qo‘shimcha (2026-12-26): yetim fayllarni tozalash
Tuzatishdan oldin o‘chirilgan foydalanuvchilarning fayllari omborda qolgan (namoyish stekida 10 PDF va 89 to‘plam
fayli). Yuklash fayl yozilgandan keyin, qator commit qilinishidan oldin xato bersa ham fayl qoladi.
`python -m app.cli cleanup-orphan-files [--apply] [--min-age-hours 24]` (`app/storage/orphans.py`):
- Faqat `uploads/` va `datasets/` ko‘riladi (`backup.py` `DATA_DIRS` bilan bir xil); `hf-cache` va boshqa
  papkalarga tegilmaydi. Hech bir `documents.storage_path`, `datasets.data_path`, `datasets.original_path`
  ko‘rsatmaydigan fayl — yetim. Nisbiy (`./data`) va absolyut STORAGE_DIR bir faylni bildirsa, mos deb olinadi.
- **Sukut bo‘yicha faqat ro‘yxat** (dry-run); `--apply` bilan o‘chiriladi. Avval `backup.py create`.
- `--min-age-hours` (sukut 24) dan yangi fayllarga tegilmaydi: yuklash avval faylni yozadi, qatorni keyin
  commit qiladi, demak yangi «qatorsiz» fayl hali yuklanayotgan bo‘lishi mumkin. Fayllar ro‘yxati bazadan oldin
  olinadi, o‘chirishdan oldin qatorlar yana bir bor o‘qiladi.
- Bazada fayl joylari bor-u, ularning birortasi omborda topilmasa — to‘xtaydi (chiqish kodi 2), hech narsa
  o‘chirilmaydi: bu STORAGE_DIR yoki baza noto‘g‘ri sozlanganiga o‘xshaydi, yetim fayllarga emas.
- Bazada birorta ham fayl qatori bo‘lmasa, hamma fayl yetim hisoblanadi. Bu to‘g‘ri holat bo‘lishi mumkin (barcha
  foydalanuvchilar o‘chirilgan — namoyish stekida aynan shunday), lekin noto‘g‘ri yoki bo‘sh `DATABASE_URL` ham
  xuddi shunday ko‘rinadi. Shuning uchun `--apply` bilan birga `--allow-empty-db` ham talab qilinadi.
- S3 backend uchun `list_files` — `ListObjectsV2` (prefiks bo‘yicha), joylashuv `s3://<bucket>/<key>`.
- Testlar: `tests/integration/test_orphan_files.py`, `tests/unit/test_storage.py::test_list_files_*`.
- Sinalmagan: S3 backend (yozilmagan).
