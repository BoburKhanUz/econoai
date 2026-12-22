# Overnight sprint — Team C: Economic Data Engineering

Branch: `overnight/data` · Worktree: `/home/user/ov-data` · Test DB: `econoai_test_data`
Hujjat: `docs/data/datasets-va-worldbank.md` (modul hujjati, shu sprintda yozildi).

## 1. Commitlar

- Boshlang‘ich: `07148cd` (develop).
- Yakuniy: ushbu hisobot commiti (`git log overnight/data`). Kod commitlari:

| SHA | Mazmuni |
|---|---|
| `acc9179` | World Bank: v2 `source=2` (faqat WDI), indikator metama’lumoti provenance da, qamrov bo‘shliqlari hisobotda |
| `16999ae` | Kasr sonlar shaxsiy identifikator deb tekshirilmaydi (JSHSHIR soxta topilmasi) |
| `85f90c1` | CSV ajratgichini aniqlash, jadval nomi/izohlarini o‘tkazish, takror qatorlar hisoboti |
| `ee47dcf` | Yuklash tahlili threadpool da; preview faqat 20 qatorni o‘qiydi |
| `b48902b` | XLSX: bo‘sh katakli son ustunlari son bo‘lib qoladi (jiddiy xato) |
| `b78aef1` | Ixtiyoriy uzun format (`long_format=true`) — yillar ustunda bo‘lgan SIAT jadvallari uchun |
| `76e9942` | World Bank importi uchun umumiy 90 s muddat (osilib qolgan API) |

## 2. Audit

### 2.1 Ishlaydigan narsalar (dalil bilan)

- **World Bank v2 bugun ishladi** (2026-12-19 da 502 edi). Haqiqiy so‘rov:
  `GET api.worldbank.org/v2/country/UZB;KAZ/indicator/FP.CPI.TOTL.ZG?format=json&per_page=1000&date=2015:2025`
  → HTTP 200, 22 kuzatuv, `sourceid: 2`, `lastupdated: 2026-12-16`. UZB 2016 = 8.13088669523599, Data360 yozuvi
  (8.130887) bilan 6 xonagacha mos.
- To‘liq oqim haqiqiy API + haqiqiy Postgres bilan (skript, `econoai_test_data`): 2 indikator × UZB/KAZ/TJK ×
  2018–2025 → 24 qator, `endpoints: ["v2"]`; ikkinchi chaqiruv keshdan, qiymatlar aynan bir xil
  (UZB 2025 inflyatsiya 8.796309, YaIM o‘sishi 7.831776).
- Kesh kaliti (`app/datasources/service.py` `fetch_cached`): `cache_key("worldbank", code, {"c": sorted(countries),
  "y": [y1, y2]})` — mamlakat/yil/indikator farqi kalitni o‘zgartiradi; mamlakat tartibi va harf registri
  (API `upper()` qiladi) ahamiyatsiz. Endi integratsiya testi bilan isbotlangan (4 xil so‘rov → 4 kesh qatori,
  har birida faqat so‘ralgan mamlakat/yillar).
- Stale-if-error (muddati o‘tgan, lekin haqiqiy javob, asl `retrieved_at` bilan) — mavjud edi, test bor.
- Noto‘g‘ri kod/ISO3 → 422, so‘rov yuborilmaydi; ikkala endpoint ishlamasa → 502, o‘zbekcha xabar.
- **SIAT demo fayllari** (`demo/data/*.xlsx`): 4 ko‘rsatkichning hammasi SIAT ochiq SDMX fayllari bilan bugun
  solishtirildi (`api.siat.stat.uz/media/uploads/sdmx/sdmx_data_{660,1900,246,2835}.json`, 4 so‘rov):
  panelda 4 × 224 qiymat, respublika faylida 4 × 16 qiymat — **farq 0**. «Manba» varag‘idagi nom, kod,
  o‘lchov birligi, oxirgi o‘zgarish sanasi SIAT metama’lumoti bilan mos. Hisoblangan ustunlar formulalari
  qayta hisoblandi: `Investitsiya_aholi_boshiga`, `Mehnat_ulushi` farq 0; `ln_*` ≤ 5·10⁻⁷ (6 xonaga yaxlitlash).
  Yillar 2010–2025, 14 hudud, bo‘sh qiymat va (Hudud, Yil) takrori yo‘q. Litsenziya: `siat.stat.uz/data/660/`
  sahifasi schema.org metama’lumotida `"license": "https://creativecommons.org/licenses/by/4.0/"`,
  `"isAccessibleForFree": true` (1 so‘rov bilan tekshirildi) — ADR-015 dagi da’vo to‘g‘ri.

### 2.2 Topilgan xatolar (barchasi tuzatildi, §3)

1. **XLSX: bo‘sh katakli son ustuni matnga aylanardi** — `app/datasets/parsing.py` `_infer` (eski 197-qator):
   `raw.map(...)` dtype ni qayta aniqlab `None` o‘rniga `NaN` qaytarardi, NaN «to‘ldirilgan, lekin o‘qilmagan»
   hisoblanib ustun `text` bo‘lardi va CSV ga `"nan"` satrlari yozilardi. Real hayotdagi har qanday bo‘shlig‘i
   bor Excel fayli shu ustunni tahlil uchun yo‘qotardi. 07148cd da qayta tasdiqlandi.
2. **World Bank importlari «maxfiy» deb belgilanardi** — `app/datasets/service.py` `_sensitive_scan`:
   `str(17.5241796514054)` ning 13 xonali kasr qismi JSHSHIR regexiga mos kelardi. Haqiqiy v2 importida
   tasdiqlandi: `privacy_flags: ['pinfl']`, `confidential_reason: sensitive_data` (qaytarib bo‘lmaydi, AI faqat
   lokal). v2 bugun ishlagani uchun deyarli har bir WB importi shunday bo‘lardi.
3. **v2 WDI ga cheklanmagan** — `worldbank.py` `_v2`: `source` parametrisiz v2 boshqa bazalar indikatorlarini
   ham beradi (haqiqiy: `CPTOTSAXNZGY` → `sourceid: 15`, Global Economic Monitor), provenance esa «WDI, CC BY 4.0»
   derdi. `source=2` bilan v2 «Invalid value» qaytaradi (tekshirildi).
4. **Yillik bo‘lmagan davr 500 ga olib kelardi** — `int(row["date"])` `2020Q1` da `ValueError`.
5. **Bo‘shliqlar jim yo‘qolardi** — `build_frame`: barcha qiymati bo‘sh (mamlakat, yil) qatorlari tashlanardi,
   hisobotda aytilmasdi; so‘ralgan, lekin ma’lumoti yo‘q mamlakat ham aytilmasdi. Haqiqiy holat: v2 bitta noma’lum
   ISO3 (`UZB;XXX`) da butun so‘rovni rad etadi, Data360 esa faqat UZB ni qaytaradi — XXX jim yo‘qolardi.
6. **Zid takror qiymatlardan birinchisi jim olinardi** — `drop_duplicates(["iso3","year"])`.
7. **Birlik, nashr qiluvchi, ta’rif, ma’lumot versiyasi saqlanmasdi** — faqat `indicators: {kod: nom}`.
8. **CSV ajratgichi** — `csv.Sniffer` `,` va `;` ikkalasi ham izchil bo‘lsa `,` ni tanlardi:
   `Йил;ЯИМ, млрд сўм` + o‘nlik vergul → ustunlar noto‘g‘ri bo‘linardi.
9. **Jadval nomi bor fayllar** — CSV: pandas C xatosi (inglizcha) bilan 422; XLSX: nom sarlavha bo‘lib, hamma
   ustun `text` bo‘lardi (SIAT/stat.uz eksportlarining odatiy shakli).
10. **Takror qatorlar hisobotda yo‘q edi.**
11. **Katta fayl event loop ni to‘xtatardi** — `app/api/datasets.py` `upload` `async def` ichida sinxron tahlil.
    14 MB/199 000 qatorli CSV band mashinada 18–26 s; shu vaqt ichida API jarayonining boshqa so‘rovlari (SSE,
    health) kutardi. `preview()` 20 qator uchun butun CSV ni o‘qirdi.
12. **Osilib qolgan World Bank** — 20 s × 3 urinish v2 da va yana Data360 da: bitta indikator uchun ~2 daqiqa,
    5 indikator uchun ~10 daqiqa ochiq HTTP so‘rov.
13. **SIAT keng jadvalidan foydalanib bo‘lmasdi** — yillar ustunda; vaqt qatori/panel vositalari uzun format talab
    qiladi, reshape yo‘q edi.

## 3. Bajarilgan ishlar

- **World Bank** (`acc9179`, `76e9942`): `source=2`; `IndicatorData.meta` (unit, source_organization, source_note,
  last_updated, source_id, non_annual_skipped; Data360 da `unit_code`/`unit_multiplier`); provenance da
  `indicator_meta` (har indikator uchun endpoint, retrieved_at, cached + meta) va `data_version`; eski kesh
  payloadlari ham o‘qiladi. `build_frame(items, countries, years)` hisobotga yozadi: qiymati umuman yo‘q mamlakatlar,
  so‘ralgan davrda qiymati yo‘q yillar (masalan `UZB: 2019, 2021`), yillik bo‘lmagan kuzatuvlar soni, zid
  takrorlar (bo‘sh qoldiriladi). Hech narsa to‘ldirilmaydi. Ustun izohida birlik: `... [PC_A]`.
  Import uchun umumiy 90 s muddat; oshsa — 502 «World Bank 90 soniya ichida javob bermadi» yoki eski kesh.
- **Maxfiylik skaneri** (`16999ae`): son ustunlarida faqat butun qiymatlar tekshiriladi.
- **Tahlil** (`85f90c1`, `b48902b`): o‘z ajratgich aniqlagichi (`;` > tab > `,` > `|` tenglikda); turli uzunlikdagi
  qatorlar `csv` moduli bilan qayta o‘qiladi; jadval nomi (yuqoridagi bitta katakli qatorlar, keyingi qatorda matn
  bo‘lsa) va izohlar (`Izoh:`, `Manba:`, `Примечание`, `*`, `1)`) o‘tkaziladi va hisobotda nomi bilan aytiladi;
  faqat birinchi/oxirgi 50 qator ko‘riladi; takror qatorlar sanaladi (o‘chirilmaydi); keng format ogohlantirishi;
  XLSX bo‘sh katak xatosi tuzatildi.
- **API** (`ee47dcf`, `b78aef1`): tahlil threadpool da; preview `nrows`; `long_format=true` (yillar → `Yil`,
  `Qiymat`, qiymatlar o‘zgarmaydi, bo‘sh kataklar sanaladi, noto‘g‘ri jadvalda 422).
  Haqiqiy SIAT 246 ma’lumotidan tuzilgan SIAT ko‘rinishidagi XLSX (sarlavha + 221 hudud/tuman × 17 yil) bilan
  sinaldi: nom o‘tkazildi, 3757 qatorli uzun jadval, Respublika 2025 = 38321.6 (manba bilan mos).
- **Hujjat**: `docs/data/datasets-va-worldbank.md`; `tests/fixtures/datasources/README.md` yangilandi
  (yangi haqiqiy v2 yozuvi `wb_v2_cpi_uzb_kaz.json`, 2026-12-20).

Mock yo‘q kodda: barcha fixture faqat `tests/` ichida; `app/` hech qanday namuna ma’lumot qaytarmaydi.
Yangi dependency, migratsiya yo‘q; boshqa jamoa fayllariga tegilmadi.

## 4. Ishga tushirilgan testlar (aniq natijalar)

Hammasi `cd services/api`, `nice -n 19`, `TEST_DATABASE_URL=…/econoai_test_data NO_PROXY=127.0.0.1,localhost`.

| Buyruq | Natija | Turi |
|---|---|---|
| Boshlanishda: `pytest -q tests/unit/test_worldbank.py tests/unit/test_dataset_parsing.py tests/integration/test_worldbank_import.py tests/integration/test_datasets.py` | 35 passed | unit + haqiqiy Postgres, HTTP MockTransport |
| `pytest -q tests/unit/test_worldbank.py` | 15 passed | unit, yozib olingan haqiqiy javoblar + sxemadan tuzilgan payloadlar (testda belgilangan) |
| `pytest -q tests/unit/test_dataset_parsing.py` | 22 passed | unit, sintetik jadvallar |
| `pytest -q tests/integration/test_worldbank_import.py tests/unit/test_worldbank.py` | 22 passed | haqiqiy Postgres; World Bank HTTP — MockTransport |
| `pytest -q tests/integration/test_datasets.py` | 13 passed | haqiqiy Postgres, sintetik jadvallar |
| `pytest -q tests/integration/test_datasets.py tests/integration/test_worldbank_import.py tests/integration/test_analysis_api.py` (threadpool o‘zgarishidan keyin) | 26 passed | haqiqiy Postgres |
| `pytest -q -m live tests/live/test_worldbank_live.py` | 2 passed | **haqiqiy World Bank API** (v2 va Data360 zaxirasi) |
| Regressiya testlari tuzatishsiz: `test_full_precision_decimals_are_not_flagged_sensitive` | 1 failed (kutilganidek) → tuzatish bilan passed | haqiqiy Postgres |
| `ruff check .` + `ruff format --check .` | All checks passed, 183 files formatted | — |
| To‘liq to‘plam `pytest -q` | 496 passed, 17 deselected (2-urinish; 1-urinish limitda to‘xtatildi) — §4.1 | haqiqiy Postgres |

### 4.1 To‘liq backend to‘plami

`TEST_DATABASE_URL=…/econoai_test_data NO_PROXY=127.0.0.1,localhost nice -n 19 uv run pytest -q --durations=10`
(2-urinish, barcha 7 kod commitidan keyin) → **496 passed, 17 deselected in 148.44s**, exit 0.
Deselected — sukut bo‘yicha o‘chirilgan markerlar (`live`, `docling`, `docx_render`). 1-urinish (lint bilan birga)
10 daqiqalik fon limitida natijasiz to‘xtatildi — sababi aniqlanmadi (mashina boshqa jamoalar bilan band edi);
shuning uchun to‘plam ikkinchi marta ishga tushirildi.

Real-LLM testlari ishga tushirilmadi (bu kecha taqiqlangan). Docling testlari ishga tushirilmadi (extra o‘rnatilmagan).

Qo‘lda haqiqiy so‘rovlar (skriptlar scratchpad da, repozitoriyda emas): World Bank v2/Data360 ~15 so‘rov,
SIAT 5 so‘rov, IMF/OECD tuzilma endpointlariga 1 tadan so‘rov. Barchasi `EconoAI/0.1 (research prototype)` UA bilan.

## 5. Boshqa jamoalar uchun topilmalar

| Jamoa | Fayl:qator | Muammo | Taklif |
|---|---|---|---|
| devops | `services/api/app/llm/privacy.py:18` `_PINFL` | Erkin matnda ham `14.5257359560686` kabi sonning kasr qismi JSHSHIR deb topiladi (chat/hujjat matnida to‘liq aniqlikdagi son bo‘lsa suhbat `local_only` bo‘ladi) | lookbehind `(?<![\d.,])` va lookahead `(?![\d.,]\d)`; test qo‘shish |
| devops / Tech Lead | ishlab turgan stek DB, `datasets` | Avval v2 orqali import qilingan WB to‘plamlari noto‘g‘ri `confidential_reason='sensitive_data'`, `privacy_flags=['pinfl']` bo‘lishi mumkin (qaytarib bo‘lmaydi) | Ko‘rib chiqib, `source='worldbank' AND privacy_flags = '["pinfl"]'` qatorlarni bir martalik skript bilan tuzatish yoki qayta import |
| research | `services/api/app/connectors/cache.py:101` `put_payload` | `put_cached` dan farqli ravishda muddati o‘tgan qatorlarni tozalamaydi (`STALE_KEEP_DAYS`) — WB kesh qatorlari cheksiz to‘planadi | `put_cached` dagi `delete(...)` ni `put_payload` ga ham qo‘shish |
| research | `services/api/app/reports/docx_builder.py:238-252` | DOCX manbasida birlik, nashr qiluvchi va WDI versiyasi yo‘q | `prov["indicator_meta"][kod]["unit"/"unit_code"]`, `prov["data_version"]` ni «Manba» qatoriga qo‘shish (eski datasetlarda maydon yo‘q — `.get`) |
| frontend | `apps/web/src/components/AnalysisApp.tsx` (yuklash formasi) + `i18n/uz.ts` | `long_format` tanlovi UI da yo‘q | «Yillar ustunlarda (SIAT) — uzun formatga o‘tkazish» katakchasi → `?long_format=true`; hisobotda «keng formatda» qatori chiqsa shu tanlovni taklif qilish |
| frontend | `apps/web/src/components/AnalysisApp.tsx:27-36` `Provenance` | Faqat endpoint, sana, litsenziya; `data_version`, birliklar ko‘rsatilmaydi | `provenance.data_version` va ustun `note` (birlik) ni ko‘rsatish |
| economic-ai | `services/api/app/db/models.py:254` `AnalysisRun` (+ `app/analysis/runs.py`) | Run faqat `dataset_id` ga bog‘langan; dataset o‘chirilsa run ham CASCADE o‘chadi; run da ma’lumot xeshi yo‘q | Backlog D-07 (migratsiya kerak — bugun qilinmadi) |

## 6. Bajarilmagan / ochiq muammolar

- `long_format` faqat API da; veb-interfeysda yo‘q (frontend jamoasi fayli).
- Ko‘p qatorli (birlashtirilgan katakli) sarlavhalar (SIAT XLSX ning ba’zi jadvallari) qo‘llab-quvvatlanmaydi —
  birinchi qator sarlavha bo‘ladi, ikkinchisi ma’lumotga tushadi va ustun matn bo‘lib qolishi mumkin. Sinalmagan
  haqiqiy SIAT XLSX eksporti bilan (sayt fayllari yuklab olinmadi — SPA, scraping qilinmadi).
- Qavsdagi manfiy sonlar `(12,5)` va `2020 y.` kabi yillar matn bo‘lib qoladi (hisobotda «o‘qilmadi» deyilmaydi,
  ustun shunchaki `text`).
- `01/02/2020` kun-oy tartibi noaniqligi hisobotda aytilmaydi (kun birinchi deb olinadi — O‘zbekiston odati).
- Katta fayl tahlili sekin (14 MB ≈ 18–26 s band mashinada): `_infer` element bo‘yicha Python lambdalari.
- v2 va Data360 qiymatlari 6-xonadan keyin farq qiladi (Data360 yaxlitlaydi); kesh muddati o‘tib endpoint
  almashsa, qiymat 7-xonada o‘zgarishi mumkin. Provenance da endpoint yoziladi.
- Data360 da indikator nomi va metama’lumoti v2 `indicator` endpointidan olinadi; v2 butunlay ishlamasa nom
  o‘rniga kod, birlik o‘rniga faqat SDMX kodi (`PC_A`, `USD`) qoladi.
- World Bank importi sinxron HTTP so‘rov (fon ishi emas); 90 s muddat bilan cheklangan.
- Ishlab turgan stekda brauzer orqali tekshirilmadi (taqiqlangan/Tech Lead ishi).

## 7. IMF / OECD — taklif (amalga oshirilmadi)

| | IMF (SDMX 2.1/3.0) | OECD (SDMX, `sdmx.oecd.org/public/rest`) |
|---|---|---|
| Kirish | Tuzilma endpointi kalitsiz ishladi: `api.imf.org/external/sdmx/3.0/structure/dataflow/IMF.RES/WEO/+` → 200 (2026-12-20). Ma’lumot endpointi va kalit talabi **tekshirilmadi**; uchinchi tomon manbalari bir-biriga zid (ba’zilari kalit kerak deydi). `data.imf.org/en/Resource-Pages/IMF-API`: «SDMX 2.1 and SDMX 3.0 APIs», API portal «beta portal account» bilan | `dataflow/all` kalitsiz 200 (752 KB XML). Kalit talab qilinmaydi (OECD API tushuntirishlari, qidiruv parchalari bo‘yicha) |
| Shartlar | `imf.org/en/about/copyright-and-terms` (o‘qildi): statistik ma’lumotni ruxsatsiz yuklab olish, nashr qilish, hosilaviy ish mumkin; «Source: International Monetary Fund, <Database>, <link>» atributsiyasi shart; o‘zgartirish aytilishi kerak; **tijoriy qayta foydalanish — copyright@imf.org ruxsati**; **«bulk download by automated technology» ruxsatsiz taqiqlanadi**; LLM o‘qitish taqiqlanadi | 2024-07-01 dan OECD kontenti odatda CC BY 4.0; ma’lumotlarda uchinchi tomon cheklovlari bo‘lishi mumkin; OECD tavsiya etgan iqtibos bilan atributsiya. Rasmiy sahifalar bu muhitdan 403 berdi — **faqat qidiruv parchalari orqali, to‘liq tasdiqlanmagan** |
| Limit | Rasmiy manbada topilmadi (uchinchi tomon: 50 so‘rov/s — tasdiqlanmagan) | OECD sahifasi (qidiruv parchasi): **soatiga 60 ta ma’lumot yuklab olish**, VPN/anonim trafik taqiqlangan (eski versiyada 20/soat) — umumiy IP dan 10–30 foydalanuvchi uchun kesh majburiy |
| O‘zbekiston qamrovi | Bor (WEO, IFS, BOP — UZB) | Ko‘pchilik OECD bazalari a’zo davlatlar uchun; UZB qamrovi **tekshirilmadi** (ayrim hamkor dasturlardan tashqari kam) |
| Real ehtiyoj | WDI allaqachon IMF IFS asosidagi ko‘rsatkichlarni (inflyatsiya va b.) beradi. Qo‘shimcha qiymat: WEO prognozlari, oylik/choraklik IFS (CPI, kurs) | Past: O‘zbekiston tahlili uchun deyarli qo‘shimcha ma’lumot bermaydi |
| Mehnat | Connector + kesh + provenance + testlar: ~1–1.5 kun (SDMX 3.0 JSON, kalitlar tuzilmasi) | ~1 kun, lekin ehtiyoj past |

**Tavsiya:** MVP (2027-01-17) gacha **ikkalasini ham boshlamaslik**. Namoyish uchun WDI + SIAT yetarli.
Agar keyin kerak bo‘lsa: faqat **IMF**, faqat foydalanuvchi bosgan kichik so‘rovlar (bulk emas), Postgres kesh,
provenance da «Source: International Monetary Fund, <Database>, <link>», tijoriy foydalanish yo‘qligi (universitet,
notijorat) hujjatlashtiriladi; boshlashdan oldin IMF dan ma’lumot endpointi uchun kalit talabi va limitlarni
rasmiy tasdiqlash, ADR yozish. OECD — O‘zbekiston qamrovi tasdiqlanmaguncha rad.

Manbalar: <https://www.imf.org/en/about/copyright-and-terms>, <https://data.imf.org/en/Resource-Pages/IMF-API>,
<https://www.oecd.org/en/data/insights/data-explainers/2024/11/Api-best-practices-and-recommendations.html>
(403, qidiruv parchasi), <https://www.oecd.org/en/about/news/press-releases/2024/07/oecd-data-publications-and-analysis-become-freely-accessible.html>
(qidiruv parchasi).

## 8. Ertangi backlog

| ID | Vazifa | Ustuvorlik | Taxmin (soat) | Qabul mezoni |
|---|---|---|---|---|
| D-01 | Stekdagi noto‘g‘ri «maxfiy» WB datasetlarini aniqlash va tuzatish (bir martalik skript, Tech Lead/devops ruxsati bilan) | P0 | 1 | `source='worldbank'` datasetlarda `pinfl` soxta belgisi yo‘q; skript dry-run natijasi hisobotda |
| D-02 | `privacy.py` `_PINFL` kasr qismiga mos kelmasin (devops fayli) | P0 | 1 | `"14.5257359560686"` matni topilmaydi, `31234567890123` topiladi; testlar |
| D-03 | Frontend: `long_format` katakchasi + `uz.ts` matni | P1 | 1.5 | SIAT ko‘rinishidagi XLSX UI dan uzun formatda yuklanadi, Playwright e2e |
| D-04 | Ko‘p qatorli (birlashtirilgan) sarlavhalarni birlashtirish (`A / B` nomlar) — **bajarildi** (2026-12-22, `feature/d04-multirow-headers`; haqiqiy SIAT eksporti bilan sinalmagan) | P1 | 3 | 2 qatorli sarlavhali XLSX to‘g‘ri ustun nomlari va son turlari bilan o‘qiladi; hisobotda aytiladi |
| D-05 | DOCX manbasida birlik va `data_version` (research fayli) | P1 | 1 | WB run li hisobotda «Birlik», «WDI versiyasi» qatorlari; eski datasetlar buzilmaydi |
| D-06 | `put_payload` muddati o‘tgan qatorlarni tozalasin (research fayli) | P2 | 0.5 | test: 30 kundan eski WB kesh qatori o‘chadi |
| D-07 | AnalysisRun da dataset snapshot: tozalangan CSV sha256 (`datasets.data_sha256` ustuni, migratsiya) va run da saqlash; dataset o‘chirilganda run o‘chmasligi muhokamasi | P1 | 3 | Run → aniq ma’lumot xeshi; hisobotda ko‘rsatiladi; migratsiya downgrade bilan |
| D-08 | `_infer` ni vektorlashtirish (katta fayl tezligi) | P2 | 3 | 50 MB CSV < 20 s, barcha parsing testlari o‘tadi |
| D-09 | Qavsdagi manfiy sonlar va `2020 y.` yillarni tanish (hisobotda aytib) | P2 | 1.5 | testlar; hisobotda «(12,5) → −12,5 deb o‘qildi» |
| D-10 | Kun/oy noaniqligini hisobotda aytish (`01/02/2020`) | P2 | 1 | barcha qiymatlar ≤ 12 bo‘lsa ogohlantirish |
| D-11 | WB importini fon ishiga o‘tkazish (5 indikator × sekin API) | P2 | 3 | Import job sifatida, progress, 90 s chegarasi olib tashlanadi |
| D-12 | IMF connector (faqat §7 shartlari tasdiqlangandan keyin, ADR bilan) | P2 | 10 | ADR; kalit/limit rasmiy tasdiqlangan; live test; provenance atributsiyasi |

## 9. Tech Lead tekshirishi kerak

1. Ishlab turgan stekda (brauzerda) World Bank importi: `FP.CPI.TOTL.ZG, NY.GDP.MKTP.KD.ZG` × `UZB, KAZ, TJK`,
   2018–2025 — dataset **maxfiy emas**, hisobotda «TJK: …» bo‘shliq qatorlari, ustun izohida birlik ko‘rinadimi.
2. Shu WB dataseti bilan AI sharhi bulut/lokal yo‘nalishi (avval soxta «maxfiy» tufayli faqat lokal edi) —
   real LLM bilan: sharh raqamlari `numbers.py` tekshiruvidan o‘tadimi.
3. `demo/data/*.xlsx` yuklash — hisobot qatorlari o‘zgarmaganmi (namoyish senariylari regressiyasi).
4. SIAT ko‘rinishidagi keng XLSX ni API orqali `long_format=true` bilan yuklab, `forecast`/panel vositasini ishga
   tushirish (UI da tanlov yo‘q — `curl`/Swagger).
5. Katta (≈ 20–50 MB) faylni yuklash paytida boshqa sahifa/SSE javob berishda davom etadimi (threadpool).
6. D-01: stek DB dagi WB datasetlarining `privacy_flags` holati.
