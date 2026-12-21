# R-2: muallif-yil detektori va birlik qoidasi — haqiqiy model bilan o‘lchov (2026-12-21)

Backlog: `docs/audit/overnight/research.md`, R-2 (P0) — «Real LLM bilan muallif-yil detektori va yangi birlik
qoidasi ta’sirini o‘lchash (10 ta deep research / topics)». Qabul mezoni: **noto‘g‘ri ijobiy ≤ 1 ta; `ok:false`
ulushi hisobotda**.

Bu faqat o‘lchov. Kod o‘zgartirilmagan.

## Sharoit

- Stek: `docker compose -p econoai`, api `feature/n1-latex-numbers` dan qurilgan (develop `02d4ba4` + N-1).
  N-1 `app/references/review.py` ga tegmaydi, shuning uchun bu yerda tekshirilayotgan kod develop bilan bir xil.
- Model: lokal Ollama (`.env` dagi `gemma4:e4b`), CPU 4 vCPU, bir vaqtda bitta so‘rov.
- Manbalar: OpenAlex, API kalitisiz.
- Probe: `docs/audit/probes/r2_citation_checks.py` (vaqtinchalik foydalanuvchi yaratadi va oxirida o‘chiradi).
  Analizator: `docs/audit/probes/r2_analyse.py`. U har bir matnda detektordan **kengroq** regex bilan muallif-yil
  ko‘rinishidagi oraliqlarni qidiradi, detektor verdikti va «familiya+yil manbalar ichida bormi» belgisini chiqaradi.
  Maqsad — qo‘lda tasniflash (to‘g‘ri / noto‘g‘ri ijobiy / o‘tkazib yuborilgan).
- Ma’lumot: `docs/audit/logs/2026-12-21-r2-citation-checks.jsonl` (to‘liq matnlar, tekshiruvlar, manbalar).
  Shuningdek `…-r2-run.log` (ishga tushirish logi) va `…-r2-analysis.txt` (analizator chiqishi).

Takrorlash:

```bash
python3 docs/audit/probes/r2_citation_checks.py r2.jsonl 7 3
```

```bash
cd services/api && PYTHONPATH=. uv run python ../../docs/audit/probes/r2_analyse.py ../../r2.jsonl
```

## Natija: 7 ta tugagan run (maqsad 10 edi)

| Run | Vaqt | Manbalar | `[n]` belgilar | `check.ok` | Izoh |
|---|---|---|---|---|---|
| topics 1 — hududlarda investitsiyalar va o‘sish | 375 s | 9 | 8 | True | — |
| topics 2 — pul taklifi va inflyatsiya | 396 s | 11 | 9 | True | — |
| topics 4 — Markaziy Osiyoda TXI | 431 s | 12 | 5 | True | — |
| topics 5 — valyuta kursi va eksport | 456 s | 12 | 7 | True | — |
| deep 1 — hududlarda investitsiyalar | 1221 s | 11 | 32 | **False** | `Kirish`: 1 ta manbasiz paragraf (quyida); revisions [2,0,0,0,1] |
| deep 2 — pul-kredit siyosati va inflyatsiya | 1421 s | 14 | 34 | True | revisions [0,0,0,1,1] |
| deep 3 — remittanslar va kambag‘allik | 1141 s | 15 | 37 | True | revisions [0,0,0,0,1] |

- topics 3, 6, 7 — `source_unavailable`: OpenAlex HTTP 429 «Insufficient budget» (kalitsiz kunlik limit).
  Ular ikki marta urinildi (02:11 va 03:21–03:35), ikkalasida ham limit tugagan edi. Natijasi yo‘q, hisobga kirmaydi.
- Barcha 7 run’da `invalid_markers=[]` va `numbers.unverified=[]`.

### Muallif-yil detektori

- Kengaytirilgan regex 7 ta run matnlarining (4 ta topics matni va 15 ta deep qism) **hech birida** muallif-yil ko‘rinishidagi
  oraliq topmadi. Detektor ham hech narsa belgilamadi (`span:` / `detector-only:` qatorlari 0 ta).
- **Noto‘g‘ri ijobiy: 0.** O‘tkazib yuborilgan: 0.
- Cheklov: model bu 7 run’da muallif-yil iqtibosini umuman yozmadi (faqat `[n]`). Shuning uchun detektorning
  **to‘g‘ri ijobiy** holatni ushlashi haqiqiy chiqishda sinalmadi. U faqat unit testlarda sinalgan
  (`services/api/tests/unit/test_review_check.py`). Avvalgi integratsiya namoyishi ×3 (`d93ae82`, topics ×3 va deep ×3) da ham
  `invalid=[]` edi.

### Birlik qoidasi (manbasiz paragraf, `MIN_PARAGRAPH_CHARS = 120`)

Yagona belgi — deep 1, `Kirish`, 2 ta qayta yozishdan keyin ham qolgan:

> Ushbu hisobot investitsiyalar iqtisodiy o‘sishga qanday ta’sir qilishi, turli sektorlarda ta’sirlarning
> farqlanishi va investitsiya muhitini optimallashtirish bo‘yicha siyosiy va institutsional mexanizmlar zarurati
> kabi kichik savollarni ko‘rib chiqadi.

Bu hisobot tuzilishini tavsiflovchi «yo‘l xaritasi» jumlasi. Unda ilmiy da’vo yo‘q, shuning uchun manba talab
qilinmaydi. Bu birlik qoidasining **noto‘g‘ri ijobiy** belgisi (avvalgi backlogdagi N-3 bilan bir xil turdagi).
Muallif-yil detektori bilan bog‘liq emas.

### Qabul mezoni

| Mezon | Natija |
|---|---|
| Noto‘g‘ri ijobiy ≤ 1 | **Bajarildi**: muallif-yil detektori 0, birlik qoidasi 1 (yo‘l xaritasi jumlasi) |
| `ok:false` ulushi | topics **0/4**; deep run **1/3**; deep qismlar **1/15** (yakuniy tekshiruv) |
| 10 ta run | **Bajarilmadi**: 7/10, qolgan 3 tasini OpenAlex limiti to‘xtatdi |

### Birinchi tur tekshiruvlari

- 15 ta deep qismdan 5 tasi kamida bir marta qayta yozildi (revisions > 0: deep 1 — 2, deep 2 — 2, deep 3 — 1). Har uchala run’da `Xulosa` qayta
  yozilgan.
- **Birinchi tur sabablari saqlanmaydi**: graph faqat yakuniy tekshiruvni va qayta yozishlar sonini saqlaydi.
  Shuning uchun qayta yozishga nima sabab bo‘lgani (manbasiz paragraf, noto‘g‘ri `[n]` yoki son) bu ma’lumotdan
  aniqlab bo‘lmaydi. Kuzatuvdagi bo‘shliq — backlogga (quyida).

## Xulosa va tavsiyalar

1. Muallif-yil detektori haqiqiy chiqishda noto‘g‘ri ijobiy bermadi. Ammo model bunday iqtibos yozmagani uchun
   detektorning foydasi haqiqiy matnda isbotlanmadi. Hozircha uni o‘zgartirish kerak emas.
2. Birlik qoidasi kirish qismidagi yo‘l xaritasi jumlasini belgilaydi (deep 1 ni `ok:false` qilgan yagona sabab).
   Tavsiya (N-3): `Kirish` qismida «Ushbu hisobot / tadqiqot … ko‘rib chiqadi» turidagi tuzilish jumlalarini
   istisno qilish yoki kirish uchun yozish promptiga misol qo‘shish. Alohida PR, testlar bilan.
3. Backlog (yangi): deep research da birinchi tur tekshiruv sabablarini (`check` ning qisqa xulosasi) qism bilan
   birga saqlash. Shunda qayta yozishlar nima uchun bo‘lgani ko‘rinadi.
4. **Namoyish kuni uchun OpenAlex API kaliti kerak.** Kalitsiz byudjet IP bo‘yicha kuniga $0.10 va bir necha topics
   so‘rovidan keyin 429 qaytaradi. Kod `OPENALEX_API_KEY` ni qo‘llab-quvvatlaydi. Kalitni foydalanuvchi oladi va
   faqat `.env` ga yozadi (GitHub ga emas).
5. Qolgan 3 ta topics (3, 6, 7) kalit olingach yoki byudjet tiklangach qayta ishga tushirilishi mumkin
   (to‘rtinchi argument — boshlang‘ich mavzu; misol topics 3 uchun, 6 va 7 uchun `1 0 6`, `1 0 7`):

   ```bash
   python3 docs/audit/probes/r2_citation_checks.py r2.jsonl 1 0 3
   ```
