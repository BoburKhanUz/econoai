# Namoyish regressiya sinovi (CPU), `develop` = `07148cd` — 2026-12-20

> Bu **CPU regressiya sinovi**: model `gemma4:e4b` lokal Ollama’da, 4 vCPU, GPU yo‘q. Bu GPU sinovi emas.
> Sinov paytida `develop` va `main` ga hech narsa kiritilmadi. Kod o‘zgartirilmadi.

## Xulosa

- **2-ishga tushirish (bo‘sh mashina):** 3/3 urinish PASS, jami **189 PASS / 3 WARN / 0 FAIL** (har urinishda 63/1/0).
  Uchala WARN ham AI matnidagi iqtibossiz bitta xatboshi, tekshiruv uni to‘g‘ri belgilagan.
- **1-ishga tushirish (yuqori CPU yuklamasi):** 55 / 1 / 1, 1-urinishda to‘xtadi. Sabab — yuklama bilan 300 s proxy chegarasi
  va uzilishda bekor qilish yo‘qligi zanjiri (quyida).
- **Asos `b3f4c45` ga nisbatan kod regressiyasi aniqlanmadi.** Deterministik natijalar aynan bir xil.
- **Namoyishga tayyorlik:** 1–3-ssenariylar tayyor. 4-ssenariy bo‘sh mashinada tayyor, band mashinada esa yo‘q.
  GPU’da sinalmagan.

## Sinalgan kod va muhit

- Commit: `07148cd1e12178e3530d0e54db80ed21e5b69471` (`develop`, PR #21 merge). Alohida worktree
  (`audit/demo-regression-07148cd` branchi shu commitdan), stek shu worktree’dan `docker compose up -d --build --wait`
  bilan qurildi. api va worker konteynerlarida shu commit kodi borligi tekshirildi (`granger_level_unit_roots`, `/api/admin`).
- Buyruq: `python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --deep --render` (`--out` — DOCX nusxasi uchun).
  PASS/WARN/FAIL mezonlari skriptda qanday bo‘lsa, shunday; hech biri o‘zgartirilmadi.
- Solishtirish asosi: oxirgi qabul sinovi `b3f4c45` (`2026-12-20-stage6-acceptance.md` §6) — 3/3 urinish,
  har biri 63 / 0 / 0, 2214–2438 s; undan oldingi `0a9deec` — 63/2/0, 63/0/0, 63/1/0.
- Jadvallar logdan `docs/audit/probes/demo_log_table.py` bilan hisoblangan. Skript avvalgi ikki logda hujjatdagi
  raqamlarni aynan takrorladi (tekshirildi).

## 1-ishga tushirish (yuqori CPU yuklamasi ostida) — FAIL

Log: [`logs/2026-12-20-regression-demo-x3-07148cd.log`](logs/2026-12-20-regression-demo-x3-07148cd.log).
Dalillar (api va Ollama loglari, yuklama): [`logs/2026-12-20-regression-run1-evidence-07148cd.log`](logs/2026-12-20-regression-run1-evidence-07148cd.log).

Izoh: shu ishga tushirishdan oldin birinchi start bir necha soniyadan keyin men tomonidan to‘xtatildi (fon vazifasining
2 soatlik chegarasi sinovga yetmasligi mumkin edi). U hech qanday tekshiruvga yetmagan; qoldiq vaqtinchalik foydalanuvchi
o‘chirildi va sinov mustaqil jarayonda qayta boshlandi.

| Ssenariy | 1-urinish | Asos `b3f4c45` (har urinish) |
|---|---|---|
| Kirish | 1 / 0 / 0 | 1 / 0 / 0 |
| 1 — Tadqiqotchi | 15 / 0 / 0 | 15 / 0 / 0 |
| 2 — Iqtisodchi | 8 / 0 / 0 | 8 / 0 / 0 |
| 3 — Hisobot | 16 / 0 / 0 | 16 / 0 / 0 |
| 4 — Tadqiqot yordamchisi | 14 / **1** / **1** (to‘xtadi) | 22 / 0 / 0 |
| Tozalash | 1 / 0 / 0 | 1 / 0 / 0 |
| **Jami** | **55 / 1 / 1** | 63 / 0 / 0 |

Skript birinchi FAIL da to‘xtaydi: `RESULT: failed in repetition 1; 0 of 3 passed`, `EXIT=1`. 2- va 3-urinish
bajarilmadi; 4-ssenariyning chuqur tadqiqot qismi ishga tushmadi.

Natijalar mazmuni (1–3-ssenariy, 4-ssenariyning boshi — hammasi PASS):
- Ilmiy qidiruv: OpenAlex, Crossref, arXiv `ok`; Semantic Scholar va Scopus `not_configured` (kalitsiz, namuna natija yo‘q).
  17/28 natijada DOI. Ikki PDF Docling bilan worker’da tahlil qilindi; ikkala savol-javob iqtibos `[1]` bilan.
- Panel: 224 qator, 14 hudud × 16 yil; FE (vaqt effektlari) `ln_Investitsiya` = 0.116, Hausman p = 3.50e-24; AI sharhida
  6 son, tasdiqlanmagan son yo‘q. Prognoz ETS (damped trend), naive’dan yaxshi.
- DOCX: APA va GOST — har biri 2 grafik, jadvallar, bibliografiya (saqlangan ishlar, ma’lumot manbasi, dasturlar);
  LibreOffice ikkalasini ochdi, PDF 5 sahifa.
- Mavzular: OpenAlex yillik hisoblari (provenance bilan, 2026 qisman deb belgilangan), tekshiruv `ok=True`.
- Usullar katalogi: 8 usul, **6 tasi hisoblanadi** (asosda 4 ta edi). Bu kutilgan o‘zgarish: PR #18 ADF va Granger’ni qo‘shgan.
- Gipoteza testi panel vositasi bilan, AI’siz: Hausman → FE, β = 0.1158, p = 0.07385 → «Tasdiqlanmadi: ta’sir statistik
  ahamiyatsiz». H0/H1 to‘g‘ri yozilgan.

### WARN: `methodology: model output could not be used (Backend bilan aloqa yo‘q)`

### FAIL: `recommendations streamed with [R]/[n] evidence (['meta', 'error'])`

**Root cause (dalillar bilan, ikkalasi bitta zanjir):**
1. Yuklama: shu vaqtda parallel muhandislik vazifalari (testlar, build) ham ishlayotgan edi. Load average 10–19
   (4 vCPU). Natijada LLM juda sekinlashdi: mavzular so‘rovi Ollama’da **12m0s** davom etdi.
2. `POST /api/research/methodology` LLM javobini oqim bilan emas, bir martada qaytaradi. So‘rov 17:08:21 da boshlandi.
   Web proxy (`apps/web/src/app/api/[...path]/route.ts`, Node `fetch`/undici) javob sarlavhasini **300 s** kutadi
   (undici standart `headersTimeout`) — 17:13:21 da xato bilan tugadi va `catch` bloki 502 «Backend bilan aloqa yo‘q»
   qaytardi (route.ts:49–50). Backend aslida ishlab turgan edi — xabar chalg‘ituvchi. → **WARN**.
3. Mijoz uzilgandan keyin ham backend/Ollama metodologiya generatsiyasini davom ettirdi (bekor qilish yo‘q):
   Dalil: Ollama har so‘rovni tugaganda logga yozadi. 17:16 da (recommendations yiqilgandan keyin) ham methodology
   so‘rovining log qatori yo‘q edi, ya’ni u hali bajarilayotgan edi. Keyinroq olingan log uni tasdiqlaydi: so‘rov 17:18:52 da
   `200 | 10m30s` bilan tugagan, ya’ni proxy uzgandan (17:13:21) keyin yana ~5.5 daqiqa ishlagan (evidence log, postscript). `07148cd` da oqimsiz endpoint uchun bekor qilish
   kodi yo‘q (devops audit, `docs/audit/overnight/devops.md` §4). Eslatma: evidence log’dagi «llama-server %CPU»
   ustuni `ps` qiymati, ya’ni jarayon umri bo‘yicha o‘rtacha CPU. U o‘sha paytdagi yuklamani isbotlamaydi va dalil
   sifatida ishlatilmadi.
4. Ollama bir vaqtda bitta so‘rovni bajaradi. Keyingi `POST /api/research/recommendations` (SSE, 17:13:23) navbatda
   kutib qoldi va `llm_read_timeout_seconds = 120` (`app/core/config.py:65`) ichida birinchi token kelmadi →
   Ollama log: `500 | 2m0s` (17:15:23) → SSE `error` hodisasi → **FAIL**.

Skript `error` hodisasining matnini logga yozmaydi (faqat hodisa nomlari) — sabab konteyner loglaridan tiklandi.

**Ta’siri:**
- Bu kod xatosi bilan yuklama birga yuzaga chiqargan natija. Bo‘sh mashinada (asos sinovlarida) bu zanjir kuzatilmagan;
  lekin uch nuqson haqiqiy va sekin muhitda (CPU, band GPU) foydalanuvchiga ta’sir qiladi:
  (a) 5 daqiqadan uzun, oqimsiz AI so‘rovi har doim yiqiladi; (b) xato xabari «aloqa yo‘q» deb noto‘g‘ri aytadi;
  (c) tashlab ketilgan so‘rov modelni band qilib, keyingi AI so‘rovlarini ham yiqitadi.
- Namoyishda GPU bilan javob vaqti qisqaroq bo‘lishi kutiladi — **GPU’da sinalmagan**, shuning uchun bu taxmin.
- Tavsiya etilgan ustuvorlik: P1 (namoyishdan oldin). Kod hozir o‘zgartirilmadi; tuzatish variantlari tegishli
  jamoalarga (proxy — frontend, metodologiya/tavsiyalar — research, LLM timeout/bekor qilish — devops, skript loglari — QA)
  baholash uchun berildi.

**Solishtirish xulosasi (1-ishga tushirish):** yuklama tufayli asos bilan adolatli solishtirib bo‘lmaydi. 1–3-ssenariylar
asos bilan bir xil (55 ta PASS qadam), 4-ssenariyda regressiya emas, yuqorida tushuntirilgan yuklama + timeout zanjiri.

## 2-ishga tushirish (bo‘sh mashinada, xuddi shu commit) — 3/3 PASS, 3 WARN, 0 FAIL

Log: [`logs/2026-12-20-regression-run2-demo-x3-07148cd.log`](logs/2026-12-20-regression-run2-demo-x3-07148cd.log)
(17:51:14Z – 19:38:20Z, `EXIT=0`). Dalillar (Ollama so‘rovlari va davomiyligi, API xatolari, har daqiqadagi yuklama):
[`logs/2026-12-20-regression-run2-evidence-07148cd.log`](logs/2026-12-20-regression-run2-evidence-07148cd.log).

Sharoit: parallel muhandislik ishlari to‘xtatilgan edi, mashinada faqat stek ishladi. Load average 1.5–5.7 (4 vCPU),
bu deyarli butunlay model generatsiyasi (boshqa og‘ir jarayon ishlamadi; evidence log’dagi «llama» ustuni `ps` ning
jarayon umri bo‘yicha o‘rtacha CPU qiymati). Stek, model va buyruq 1-ishga tushirishdagi bilan bir xil.

Skript natijasi: `RESULT: all 3 repetitions passed (2173 s, 2209 s, 2045 s); 3 warning(s)`.

| Ssenariy | 1-urinish | 2-urinish | 3-urinish | Asos `b3f4c45` (har urinish) |
|---|---|---|---|---|
| Kirish | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| 1 — Tadqiqotchi | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 |
| 2 — Iqtisodchi | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 |
| 3 — Hisobot | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 |
| 4 — Tadqiqot yordamchisi | 22 / **1** / 0 | 22 / **1** / 0 | 22 / **1** / 0 | 22 / 0 / 0 |
| Tozalash | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| **Jami** | **63 / 1 / 0** | **63 / 1 / 0** | **63 / 1 / 0** | 63 / 0 / 0 |
| Davomiylik | 2173 s | 2209 s | 2045 s | 2214–2438 s |

**Jami (3 urinish): 189 PASS / 3 WARN / 0 FAIL.** PASS qadamlar soni asos bilan bir xil (63). Uchala urinish asosdagidan
tezroq tugadi.

### Har bir ssenariy natijasi (3 urinish)

- **1 — Tadqiqotchi (15/0/0 ×3).** Qidiruvda OpenAlex, Crossref va arXiv `ok`. Semantic Scholar va Scopus
  `not_configured` (kalit yo‘q, namuna natija qaytarilmaydi). 28 natijadan 17 tasida DOI bor (×3). Ikki PDF worker’da
  Docling bilan tahlil qilindi. «Hausman testi nima uchun ishlatiladi?» savoliga uchala urinishda `panel_regressiya.pdf`
  dan iqtibos `[1]` bilan javob keldi, `uncited=False`.
- **2 — Iqtisodchi (8/0/0 ×3).** Panel: 224 qator, 14 hudud × 16 yil. FE (vaqt effektlari) `ln_Investitsiya` = 0.116,
  Hausman p = 3.50e-24 (×3, aynan bir xil). AI sharhida 5 ta son bor, `unverified=[]`. ETS prognozi 2026–2028
  ishonch oralig‘i bilan, SVG grafik berildi.
- **3 — Hisobot (16/0/0 ×3).** APA va GOST DOCX: LibreOffice ikkalasini ochdi, har biri 5 sahifali PDF bo‘ldi va
  bibliografiyasi bor (×3). Oxirgi urinish fayllari `--out` katalogida qo‘lda ochildi: har birida 2 grafik.
  Chuqur tadqiqot DOCX’ida «Foydalanilgan adabiyotlar» ro‘yxatida DOI havolalari bor.
- **4 — Tadqiqot yordamchisi (22/1/0 ×3).**
  - Usullar katalogi: 8 usul, 6 tasi hisoblanadi; har birida DOI.
  - Metodologiya uchala urinishda PASS: usullar faqat katalogdan, H0/H1 bor. Ollama so‘rovi 1m20s–1m30s davom etdi,
    ya’ni 300 s proxy chegarasidan ancha kam.
  - Gipoteza panel vositasi bilan, AI’siz hisoblandi: Hausman → FE, β = 0.1158, p = 0.07385 → «Tasdiqlanmadi» (×3).
  - Tavsiyalar `[R]` va `[n]` dalillari bilan, raqamlar tekshiruvidan o‘tdi (`unverified_numbers=[]` ×3).
  - Chuqur tadqiqot: 3 kichik savol, 14–15 manba, har birida DOI yoki URL; DOCX bo‘limi bibliografiya bilan.
  - Har urinishda bittadan WARN (quyida).

### Uchta WARN (birortasi yashirilmagan)

Uchalasi ham bitta turdagi: dasturning iqtibos tekshiruvi AI matnida `[n]` siz xatboshi topgan. Uchala holatda ham
noto‘g‘ri marker (`invalid=[]`) va tasdiqlanmagan son (`unverified_numbers=[]`) yo‘q. Matn foydalanuvchiga «tekshiruvdan
o‘tmagan» belgisi bilan ko‘rsatiladi. Ya’ni tekshiruv o‘z vazifasini bajardi.

1. **1-urinish, chuqur tadqiqot** — `failed_parts=['Kirish'] rounds=2`. «Kirish» ikki marta qayta yozilgandan keyin ham
   o‘tmadi. Iqtibossiz xatboshi — hisobot rejasi: «Ushbu hisobot avvalo … ko‘rib chiqadi, keyin … tahlil qiladi, va
   yakunda … o‘rganadi». Bu da’vo emas, tuzilma jumlasi, lekin mezon bo‘yicha WARN. 2- va 3-urinishda chuqur tadqiqot
   to‘liq o‘tdi (`rounds=1` va `rounds=0`).
2. **2-urinish, mavzular** — `uncited_paragraphs=1`. 5 ta mavzu taklifidan 1-sining tavsifida manba yo‘q (qolgan 4 tasida
   `[1]`, `[3]`, `[9]`, `[7]` bor). Bu haqiqiy kamchilik: mavzu taklifi manbaga bog‘lanmagan.
3. **3-urinish, tavsiyalar** — `uncited_paragraphs=1`. 4 ta tavsiyadan 3-si («Mehnat resurslarini samarali boshqarish»)
   `[R]` va `[n]` siz. Haqiqiy kamchilik.

**Root cause:** model (`gemma4:e4b`, CPU) javobi har safar farq qiladi. Promptlarda
har bir xatboshi iqtibos bilan bo‘lishi talab qilingan, lekin model buni har doim bajarmaydi. Kodda sabab yo‘qligining
dalili: `b3f4c45..07148cd` oralig‘ida `app/research`, `app/references` va `app/llm` da faqat `methods_kb.py` o‘zgargan
(katalogda ADF va Granger «hisoblanadi» deb belgilangan; `git diff --stat`). Mavzular, tavsiyalar va chuqur tadqiqot
promptlari va tekshiruv kodi asos sinovidagi bilan aynan bir xil.

Asos `b3f4c45` dagi 3/3 urinishda WARN yo‘q edi; undan oldingi `0a9deec` da 3 urinishda 3 ta WARN bo‘lgan (xuddi shu turdagi).
Demak 0 WARN natijasi kafolat emas, balki tanlanma edi. Bu regressiya emas, ma’lum va hujjatlangan nostabil sifat.

**Ta’siri:** namoyishda AI matnining bir xatboshisi manbasiz chiqishi mumkin. U ekranda «tekshiruvdan o‘tmagan»
belgisi bilan ko‘rinadi. Raqamlar va hisob-kitoblar bunga bog‘liq emas.

Qo‘shimcha kuzatuvlar (WARN emas, mezon ularni tekshirmaydi):
- 3-urinish tavsiyalarida «Investitsiyalarning YHMga ijobiy ta’sir ko‘rsatishi kuzatiladi [R]» deyilgan, ammo p = 0.074
  (5% da ahamiyatsiz). «Cheklovlar» bo‘limi buni to‘g‘ri aytadi, lekin tavsiya jumlasi ortiqcha da’vo qiladi.
- Tavsiyalar ro‘yxatida jurnal nomi `Regional Science Policy &amp; Practice` ko‘rinishida chiqdi. HTML belgisi manba
  metadata’sidan qolgan.
- Chuqur tadqiqot DOCX bibliografiyasida ba’zi mualliflar nomi g‘alati: «Khamdamov, S. (.-J.», «S.Nadirkhanov, D. (. U.».
  Bu manba metadata’sidan keladi. «Xulosa» ning oxirgi jumlasi grammatik jihatdan buzilgan.

### Taqqoslash va regressiyalar

| | `0a9deec` | `b3f4c45` (asos) | `07148cd`, 1-ishga tushirish (yuklama) | `07148cd`, 2-ishga tushirish (bo‘sh) |
|---|---|---|---|---|
| Urinishlar | 3/3 PASS | 3/3 PASS | 0/3 (1-da to‘xtadi) | **3/3 PASS** |
| PASS / WARN / FAIL | 63/2/0, 63/0/0, 63/1/0 | 63/0/0 ×3 | 55/1/1 | **63/1/0 ×3** |
| Davomiylik | — | 2214–2438 s | — | 2045–2209 s |

**Kod regressiyasi aniqlanmadi.** 1–3-ssenariylardagi barcha deterministik natijalar asos bilan aynan bir xil: DOI soni,
panel koeffitsientlari va Hausman, prognoz, DOCX sahifalari. Yagona ma’noli o‘zgarish — katalogda 6 ta hisoblanadigan
usul (asosda 4 ta); bu PR #18 dan kutilgan o‘zgarish. 1-ishga tushirishdagi FAIL bo‘sh mashinada qaytarilmadi. Lekin
uning sabablari (300 s proxy chegarasi, uzilishda bekor qilish yo‘qligi, 120 s read timeout) `07148cd` kodida hali bor.
Sekin muhitda ular yana yuzaga chiqadi. Bu kecha mavzular so‘rovi bo‘sh mashinada ham 6–7.5 daqiqa davom etdi
(evidence log).

## Namoyishga tayyorlik bahosi (CPU)

- **1–3-ssenariylar: tayyor.** 3/3 urinishda o‘zgarmas va to‘g‘ri, ikki ishga tushirishda ham (yuklama ostida ham).
- **4-ssenariy: shartli tayyor.**
  - Bo‘sh mashinada 3/3 o‘tdi. AI matnlarida bittadan «tekshiruvdan o‘tmagan» belgisi chiqishini kutish kerak.
  - Mashina band bo‘lsa (1-ishga tushirish) metodologiya va tavsiyalar yiqiladi.
  - Namoyish kuni mashinada boshqa yuk bo‘lmasligi va avvaldan `warm_cache.py` ishlatilishi shart.
- Bu natija **GPU’da sinalmagan**. Namoyish noutbukida GPU bilan javob vaqti qisqaroq bo‘lishi kutiladi — bu taxmin,
  o‘lchanmagan.

## Keyingi zarur ishlar

1. **P0** — Overnight PR’lardagi tuzatishlarni stekda haqiqiy model bilan tekshirish:
   - uzilishda bekor qilish (`CancelOnDisconnectMiddleware`, metodologiya `cancel_on_disconnect`);
   - birinchi token uchun 300 s timeout;
   - proxy 504 xabari.
   Keyin shu regressiyani integratsiya kodi bilan qayta o‘tkazish.
2. **P0** — Namoyish noutbukida (GPU) shu sinovni 3 marta o‘tkazish (`bench_llm.py`, `namoyish-noutbuk.md`).
3. **P1** — Metodologiyani SSE yoki fon ishiga o‘tkazish (300 s chegarasi; R-1/FE-1).
4. **P1** — Iqtibos WARN’lari ulushini kamaytirish. Model chiqishi deterministik emas, shuning uchun mezonni
   yumshatmasdan:
   - tuzilma jumlalari uchun prompt misoli;
   - tavsiya va mavzularda bir marta avtomatik qayta yozish (chuqur tadqiqotdagi kabi).
   O‘lchov: 10 urinishda WARN ulushi.
5. **P2** — Manba metadata’sini tozalash (HTML belgilari, muallif nomlari) va tavsiyada ahamiyatsiz natijani
   «ijobiy ta’sir» deb atamaslik qoidasi.
