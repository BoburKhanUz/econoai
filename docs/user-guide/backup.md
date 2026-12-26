# Zaxira nusxa (backup) va tiklash

Lokal stek (`docker compose`) uchun. Skript: `scripts/backup.py` — faqat Python standart kutubxonasi. Linux,
macOS va Windows (Docker Desktop) da ishlaydi; Windows PowerShell da `python3` o‘rniga `python` yozing.

## Zaxiraga nima kiradi

| Fayl | Mazmuni |
|---|---|
| `db.dump` | Butun ma’lumotlar bazasi (`pg_dump -Fc`): foydalanuvchilar, suhbatlar, hujjat bo‘laklari va embeddinglar, ma’lumotlar to‘plamlari, tahlil natijalari, kutubxona, chuqur tadqiqotlar, kesh |
| `files.tar` | `appdata` hajmidan yuklangan fayllar: `uploads/` (PDF, DOCX), `datasets/`. Docling model keshi (`hf-cache/`) faqat `--with-models` bilan qo‘shiladi |
| `manifest.json` | Vaqt, git commit, Alembic versiyasi, har jadvaldagi qatorlar soni, har yuklangan faylning sha256 si, `db.dump` va `files.tar` ning hajmi va sha256 si |

`files.tar` fayl omborining lokal backendi (`STORAGE_BACKEND=local`, sukut; ADR-024) uchun: fayllar `appdata`
hajmida `uploads/` va `datasets/` papkalarida turadi. Boshqa backend (masalan S3, hozir yo‘q) qo‘shilsa, bu skript
o‘sha backend uchun alohida moslashtirilishi kerak.

Zaxirada **shaxsiy ma’lumotlar** bor: akkauntlar, parol xeshlari, yuklangan hujjatlar. Uni GitHub ga
joylamang (`backups/` papkasi `.gitignore` da) va umumiy disklarda saqlamang. Repozitoriy public.

## Buyruqlar

Repozitoriy ildizidan, stek ishlab turganda (`docker compose up -d`):

```bash
python3 scripts/backup.py create
```

Zaxira `backups/econoai-YYYYMMDD-HHMMSS/` papkasiga yoziladi. Boshqa joyga yozish uchun `--out D:/zaxira`.
Docling modellari worker image ichida (`/opt/docling-models`), shuning uchun internetsiz namoyish uchun ularni zaxiralash shart emas.
`--with-models` faqat eski stekdagi `hf-cache` (≈ 506 MB) uchun qoldirilgan.

```bash
python3 scripts/backup.py verify backups/econoai-20270116-180000
```

Zaxira butunligini tekshiradi (sha256). Zaxirani boshqa diskka ko‘chirgandan keyin ishlating.

```bash
python3 scripts/backup.py restore backups/econoai-20270116-180000 --yes
```

Tiklash **joriy ma’lumotlar bazasi va yuklangan fayllarni zaxiradagisi bilan almashtiradi**. Zaxiradan keyin
qo‘shilgan hamma narsa yo‘qoladi. Skript quyidagilarni bajaradi:
1. `api`, `worker`, `web` ni to‘xtatadi;
2. bazani o‘chirib, qayta yaratadi va `pg_restore` qiladi;
3. `uploads/` va `datasets/` ni almashtiradi;
4. xizmatlarni qayta ishga tushiradi.

Zaxira kodning eskiroq versiyasidan bo‘lsa, `api` ishga tushganda Alembic migratsiyalari uni yangilashi kerak
(`alembic upgrade head`; bu holat sinalmagan).
Zaxirani kodning **yangiroq** versiyasidan eskiroq kodga tiklab bo‘lmaydi: avval kodni yangilang.

```bash
python3 scripts/backup.py drill --yes
```

Mashq. Skript quyidagilarni bajaradi:
1. xizmatlarni to‘xtatadi;
2. zaxira oladi;
3. **barcha ma’lumotni o‘chiradi**;
4. zaxiradan tiklaydi;
5. har jadvaldagi qatorlar sonini va har faylning sha256 sini manifest bilan solishtiradi.

Natija: `DRILL PASSED` yoki farqlar ro‘yxati.

## Muhim cheklovlar

- `restore` joriy bazani **avval o‘chiradi**, keyin zaxirani yozadi. Tiklash yarmida xato bo‘lsa (disk to‘lsa,
  zaxira boshqa Postgres versiyasidan bo‘lsa), baza bo‘sh qoladi va `api`/`worker`/`web` to‘xtagan holda
  qoladi. Shuning uchun `restore` dan oldin joriy holatdan ham `create` qiling (avtomatik «xavfsizlik
  zaxirasi» hali yo‘q — backlog).
- `create` xizmatlar ishlab turganda bajariladi: `pg_dump` bazaning izchil nusxasini oladi, lekin fayllar
  (`files.tar`) bir oz keyinroq yoziladi. Shu orada yuklangan hujjat bazada bo‘lib, faylsiz qolishi mumkin.
  To‘liq izchil nusxa uchun foydalanuvchilar ishlamayotgan paytda oling (`drill` xizmatlarni to‘xtatib oladi).
- Skriptlar Python 3.10 va undan yangi versiyada ishlashi kerak (3.10 sintaksisi testda tekshiriladi;
  3.10 interpretatorida ishga tushirilmagan).

## Tekshirilgan (real bajarilgan)

- `python3 scripts/backup_check.py` — vaqtinchalik foydalanuvchi bilan quyidagi ketma-ketlikni bajaradi:
  1. XLSX yuklaydi, OLS hisoblaydi;
  2. PDF yuklaydi, Docling uni tahlil qiladi;
  3. `drill` ni ishga tushiradi;
  4. tiklangandan keyin web proxy orqali tekshiradi: o‘sha parol bilan kirish, ma’lumotlar to‘plami ko‘rinishi,
     saqlangan natija, tahlil qilingan hujjat, tiklangan to‘plamda yangi hisob (o‘sha raqamlar).
- Bu tekshiruv CI ning compose e2e bosqichida har PR da ishlaydi (`.github/workflows/ci.yml`).
- Buzilgan zaxira (`files.tar` ga bitta bayt qo‘shilgan) `verify` da rad etiladi.

## Sinalmagan

- Windows (Docker Desktop) da — skript faqat standart kutubxona va `docker compose` dan foydalanadi, lekin
  Windows da hali ishga tushirilmagan.
- Boshqa kompyuterga ko‘chirib tiklash.
- `--with-models` bilan tiklangan keshdan internetsiz PDF tahlili.

## Namoyish uchun tavsiya

- Namoyishdan bir kun oldin, chuqur tadqiqot va kesh tayyor bo‘lgach: `create` va `verify`. Zaxirani tashqi
  diskka ham nusxalang.
- Namoyish kuni nimadir buzilsa: `restore … --yes` (bir necha soniyadan bir necha daqiqagacha).
- `docker compose down -v` hajmlarni o‘chiradi. Undan oldin doim zaxira oling.
