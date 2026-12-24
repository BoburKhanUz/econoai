# ADR-021: IMF World Economic Outlook connectori — uchinchi ochiq iqtisodiy ma’lumot manbasi (B modul)

**Holat:** Qabul qilingan (backend `app/datasources/imf.py`, `imf_service.py`; web — `ImfImport` bloki,
`apps/web/src/components/analysis/ImfImport.tsx`).

**Sana:** 2026-12-24

## Kontekst
- Ochiq ma’lumot hozir ikki manbadan keladi: World Bank WDI (ADR-013) va SIAT (ADR-019).
- Vazifa: yana **bitta** manba qo‘shish — IMF yoki OECD. Talablar:
  - (a) bizning foydalanishimiz uchun huquqiy jihatdan aniq bo‘lsin (public repozitoriy, universitetda
    ko‘rsatiladigan o‘quv-tadqiqot ilovasi, ma’lumot Postgres keshida saqlanadi va atributsiya bilan ko‘rsatiladi);
  - (b) O‘zbekiston bo‘yicha foydali makroko‘rsatkichlar bo‘lsin;
  - (c) kalitsiz ishlasin (yoki kalit kerakligi aniq yozilsin);
  - (d) barqaror bo‘lsin.
- Qoidalar: scraping yo‘q; har bir tashqi natijada provenance; mock faqat `tests/` da; raqamlar faqat haqiqiy
  manbadan.

## Variantlar va tekshiruv (2026-12-24, User-Agent `EconoAI/0.1 (research prototype)`)

| Variant | Natija |
|---|---|
| **IMF SDMX 2.1 API** (`https://api.imf.org/external/sdmx/2.1`) | 200, kalitsiz. WEO dataflow `IMF.RES:WEO` (v9.0.0) bor. O‘zbekiston bo‘yicha **38 ta** WEO ko‘rsatkichi (`availableconstraint`). **Tanlandi.** |
| IMF DataMapper API (`https://www.imf.org/external/datamapper/api/v1/...`) | Bizning User-Agent bilan **HTTP 403** (Akamai). `curl`/`python-httpx` standart User-Agent bilan 200 qaytaradi. User-Agent’ni soxtalashtirib blokni chetlab o‘tish to‘g‘ri emas — ishlatilmaydi. |
| OECD SDMX API (`https://sdmx.oecd.org/public/rest/`) | Kalitsiz ishlaydi, lekin O‘zbekiston yo‘q: `DSD_REV_COMP_GLOBAL@DF_RSGLOBAL` (Global Revenue Statistics) va `DSD_PRICES@DF_PRICES_ALL` so‘rovlari `UZB` uchun `404 NoRecordsFound`. OECD asosan a’zo va bir nechta hamkor mamlakatlarni qamraydi; O‘zbekiston uchun foydasi kam. Rad etildi. |

### IMF foydalanish shartlari (iqtibos)
Manba: **IMF Copyright and Usage**, https://www.imf.org/en/about/copyright-and-terms (Markdown nusxasi:
https://www.imf.org/en/about/copyright-and-terms/index.md), 2026-12-24 da o‘qildi.

Statistik ma’lumotlar uchun alohida bo‘lim bor («Special Terms for Statistical Data»):

> For the purposes of these special terms, "Data" refers to published statistical data produced or curated by
> the IMF, including: […] World Economic Outlook database; […]

> Users may download, extract, copy, create derivative works, publish, distribute, and use Data obtained from IMF
> Sites subject to these conditions:
>
> Distributed or reproduced Data must appear accurately with attribution to the IMF as the source, e.g. "Source:
> International Monetary Fund, Database Name, <<link to the dataset>>."
>
> Users shall not infringe upon the integrity of the Data and shall refrain from any act of alteration of the Data
> that intentionally affects its nature or accuracy. If material transformation occurs, it must be stated
> explicitly along with the required source citation.
>
> Users who make IMF Data available to other Users through any type of distribution or download environment agree
> to take reasonable efforts to communicate and promote compliance by their users with these terms.

> For any potential commercial reuse of IMF Data, email copyright@imf.org to request permission.

Umumiy cheklovlar (shu sahifada):

> The IMF prohibits bulk download of information by automated technology without explicit permission and
> reserves the right to terminate access to its Sites or Content.

> The IMF does not permit use of its Content or Sites for the training of large language models (LLMs) without
> explicit permission.

> Users may not use the Sites or Content in a manner that: 1. disrupts, disables, or overburdens the IMF's
> administration and management of the Sites; […] 4. is misleading or implies endorsement by or affiliation with
> the IMF.

> The IMF Seal (logo), name, initials, and identifying marks are registered trademarks; expressed permission is
> required for their use.

API javobining o‘zida ham bor: `LICENSE="© International Monetary Fund Copyright. All Rights Reserved.
https://www.imf.org/external/terms.htm"` va `SUGGESTED_CITATION="International Monetary Fund. World Economic
Outlook (WEO), https://data.imf.org/en/datasets/IMF.RES:WEO. Accessed on [current date]."`. Eski
`/external/terms.htm` havolasi 2026-12-24 da yo‘naltirish sahifasiga olib boradi. Shuning uchun provenance’da
yuqoridagi kanonik shartlar sahifasi saqlanadi.

### Bizning foydalanishimiz shartlarga qanday mos keladi
- **Qayta tarqatish va hosila** (jadval, grafik, regressiya, DOCX hisobot) — «Special Terms for Statistical Data»
  bo‘yicha ruxsat etilgan. Shart — atributsiya. Har bir importda, UI da va DOCX da quyidagi qator bor:
  «International Monetary Fund, World Economic Outlook (WEO), https://data.imf.org/en/datasets/IMF.RES:WEO;
  foydalanish shartlari: https://www.imf.org/en/about/copyright-and-terms». Adabiyotlar ro‘yxatida —
  «International Monetary Fund. (yil). World Economic Outlook (WEO) [Data set]».
- **Ma’lumot yaxlitligi** — qiymatlar o‘zgartirilmaydi, masshtab ham o‘zgartirilmaydi. EconoAI faqat mamlakat,
  yil va ko‘rsatkichlarni tanlaydi hamda jadvalni mamlakat × yil ko‘rinishiga keltiradi. Bu DOCX dagi
  «O‘zgartirishlar» qatorida ochiq yoziladi. IMF prognozlari sukut bo‘yicha olinmaydi. Ular qo‘shilsa, yillari
  hisobotda va provenance’da alohida ko‘rsatiladi — haqiqiy ma’lumot sifatida ko‘rsatilmaydi.
- **Foydalanuvchilarga shartlarni yetkazish** — import blokining ostida va har bir to‘plam manbasida shartlar
  sahifasiga havola bor. Foydalanuvchi qo‘llanmasida (`docs/user-guide/imf.md`) shartlar qisqacha yozilgan.
- **Tijoriy emas** — ilova fakultetning o‘quv va tadqiqot vositasi. Tijoriy foydalanish boshlansa, avval
  copyright@imf.org dan ruxsat olinadi (bu ADR qayta ko‘riladi).
- **Ommaviy avtomatik yuklab olish yo‘q** — so‘rovlar faqat foydalanuvchi harakati bilan yuboriladi: bitta
  ko‘rsatkich uchun bitta so‘rov (≤30 mamlakat), 7 kunlik kesh. Butun bazani yuklab oluvchi fon jarayoni yo‘q.
  10–30 foydalanuvchi uchun bu «bulk download» emas. Agar IMF boshqacha baholasa, connector o‘chiriladi.
- **LLM o‘qitish yo‘q** — EconoAI modellarni o‘qitmaydi. LLM faqat hisoblangan natijani sharhlaydi (qoida 10).
  IMF ma’lumotini fine-tuning yoki o‘qitish uchun ishlatish **taqiqlanadi** (ruxsatsiz).
- **IMF logotipi ishlatilmaydi.** Faqat nom matn ko‘rinishida, manba sifatida yoziladi. Hamkorlik yoki IMF
  tasdig‘i haqida ishora qilinmaydi.
- **Public repozitoriydagi fixture’lar** (`services/api/tests/fixtures/datasources/imf/`) — IMF ma’lumotining
  kichik, aniq qismlari. Ular xuddi shu shartlar bo‘yicha atributsiya bilan saqlanadi (fixture README).

## Qaror

1. **Manba: IMF World Economic Outlook, rasmiy SDMX 2.1 API orqali**, kalitsiz. Faqat API endpointlari
   ishlatiladi, HTML o‘qilmaydi:

   | Maqsad | Endpoint | Tekshiruv (2026-12-24) |
   |---|---|---|
   | Ko‘rsatkichlar | `GET …/codelist/IMF.RES/CL_WEO_INDICATOR/latest` (JSON) | 200, 145 kod, nom va ta’rif (inglizcha) |
   | Mamlakatlar | `GET …/codelist/IMF.RES/CL_WEO_COUNTRY/latest` (JSON) | 200, 344 kod; ISO3 dan boshqasi (G001, U019 … — guruhlar) olinmaydi |
   | Mavjudlik | `GET …/availableconstraint/IMF.RES,WEO/UZB..A/all/INDICATOR?mode=available` (JSON) | 200, UZB uchun 38 ko‘rsatkich |
   | Ma’lumot | `GET …/data/IMF.RES,WEO/KAZ+UZB.NGDP_RPCH.A` (`Accept: application/vnd.sdmx.structurespecificdata+xml;version=2.1`) | 200, yillik qatorlar, 1992–2031 |

   - Ma’lumot **SDMX structure-specific XML** dan o‘qiladi, SDMX-JSON dan emas. Sabab: bir nechta mamlakatli
     JSON javobda guruh atributlari (masalan `LATEST_ACTUAL_ANNUAL_DATA` — prognoz bo‘lmagan oxirgi yil)
     qaysi mamlakatga tegishli ekani yo‘qoladi. XML dagi `<Group COUNTRY=.. INDICATOR=..>` buni aniq beradi.
     Tekshirilgan misol: KAZ — 2024, UZB — 2025.
   - XML stdlib `ElementTree` bilan o‘qiladi (arXiv connectori kabi). DOCTYPE bo‘lsa, javob rad etiladi. Yangi
     dependency yo‘q.
   - Noma’lum kod yoki ma’lumotsiz kalit uchun API `200` va bo‘sh data set qaytaradi. Connector buni
     `not_found` (404) deb ko‘rsatadi.

2. **O‘zbekiston bo‘yicha qamrov — haqiqiy so‘rov bilan tekshirildi** (WEO, 2026-yil oktabr nashri,
   `UPDATE_DATE=2026-10-13`). Misollar (2024, UZB):

   | Kod | Ko‘rsatkich (IMF nomi) | 2024 qiymati | Qator |
   |---|---|---|---|
   | `NGDP_RPCH` | GDP, constant prices, percent change | 6.676188 | 1992–2031 |
   | `PCPIPCH` | CPI, period average, percent change | 9.625642 | 1992–2031 |
   | `NGDPD` | GDP, current prices, US dollar | 121 352 102 000 | 1992–2031 |
   | `LUR` | Unemployment rate | 5.539366 | 2002–2031 |
   | `GGXWDG_NGDP` | Gross debt, general government, percent of GDP | 30.935714 | 1997–2031 |
   | `BCA_NGDPD` | Current account balance, percent of GDP | −4.716128 | 1992–2031 |
   | `LP` | Population | 37 543 200 | 1992–2031 |

   - Qolganlari (jami 38): davlat daromadi/xarajati/balansi, YaIM deflyatori, PPP ko‘rsatkichlari, jamg‘arma va
     investitsiya (% YaIM), eksport/import hajmi o‘sishi.
   - UZB uchun oxirgi haqiqiy yil — 2025. 2026–2031 — IMF xodimlari prognozi.
   - **Qiymatlar to‘liq birlikda.** `NGDPD` 2024 = 121 352 102 000 (`SCALE="9"` faqat ko‘rsatish ko‘paytuvchisi).
     IMF DataMapper xuddi shu qiymatni «121.352 Billions of U.S. dollars» deb ko‘rsatadi (2026-12-24 da
     solishtirildi). Connector masshtabni o‘zgartirmaydi; hisobotda «to‘liq birlikda» degan izoh yoziladi.

3. **Jadval shakli** (World Bank kabi, keng format): `iso3, country, year, imf_<KOD>, …`.
   - Har bir mamlakat va yil uchun bitta qator. Bir martada 1–5 ko‘rsatkich va 1–30 mamlakat olinadi;
     sukut — UZB.
   - **Prognozlar sukut bo‘yicha olinmaydi.** Har bir (mamlakat, ko‘rsatkich) uchun
     `LATEST_ACTUAL_ANNUAL_DATA` dan keyingi yillar olib tashlanadi va hisobotda yoziladi.
     `include_projections: true` bo‘lsa, ular qoladi; yillari hisobotda, provenance’da
     (`projection_years_included`), UI da va DOCX da ko‘rsatiladi.
   - Agar IMF oxirgi haqiqiy yilni e’lon qilmagan bo‘lsa, barcha yillar olinadi va bu haqda ogohlantirish
     yoziladi.
   - Qiymatlar o‘zgartirilmaydi, bo‘shliqlar to‘ldirilmaydi. Son bo‘lmagan qiymat bo‘sh qoladi va soni
     hisobotda yoziladi.
   - Ustun nomi `imf_<KOD>` barqaror. Uning ma’nosi (IMF nomi) provenance’dagi `indicator_meta[KOD].column`
     va `name` orqali AI promptlariga va web ustun tanlagichiga beriladi (`column_labels`, ADR-019 mexanizmi).

4. **Kesh va oflayn holat** — SIAT bilan bir xil mexanizm (`connector_cache`, stale-if-error).
   - TTL — **168 soat**, kodda doimiy qiymat (World Bank kabi). WEO yiliga ikki marta (aprel, oktabr) chiqadi.
   - Yangi `.env` sozlamasi qo‘shilmadi (sababi ADR-019, 4-band).
   - Keshlanadi: ikkala codelist (birga), har bir mamlakat mavjudligi va har bir (ko‘rsatkich, mamlakatlar)
     qatori. Qator butun yillar bilan keshlanadi, yillar lokal filtrlanadi. Shuning uchun ko‘rsatkich kartasi
     va import bitta keshdan foydalanadi.
   - API javob bermasa, oxirgi haqiqiy nusxa (30 kungacha) `stale: true` va asl `retrieved_at` bilan beriladi.
     Hisobotda «Diqqat: IMF hozir javob bermadi…» deb yoziladi. Kesh bo‘lmasa — 502 va o‘zbekcha sabab.
   - Mavjudlik so‘rovi muvaffaqiyatsiz bo‘lsa, qidiruv baribir ishlaydi; «ma’lumot bor/yo‘q» belgisi esa
     ko‘rsatilmaydi (`available: null`).

5. **So‘rov chegaralari.** IMF API uchun rasmiy limitni tekshirib bo‘lmadi:
   - IMF yordam sahifasi (`datahelp.imf.org`) bu muhitning proksi-serveridan ochilmadi
     (`CONNECT tunnel failed, response 502`);
   - `data.imf.org/en/Resource-Pages/IMF-API` sahifasida raqam yo‘q;
   - uchinchi tomon kataloglaridagi raqamlar tasdiqlanmagani uchun bu yerga yozilmadi.

   Shuning uchun ehtiyotkorlik choralari:
   - faqat foydalanuvchi harakati bilan so‘rov yuboriladi, ko‘rsatkich uchun bitta so‘rov, 7 kunlik kesh;
   - qayta urinish faqat 5xx, 429 va tarmoq xatosida — 2 marta, eksponensial kutish bilan; `Retry-After` hisobga
     olinadi (ko‘pi bilan 10 s);
   - importning umumiy chegarasi — 90 s; javob hajmi chegarasi — 20 MB.

   Rasmiy limit ma’lum bo‘lsa, ushbu band yangilanadi.

6. **API** (`/api/datasets/...`, World Bank va SIAT bilan bir xil auth, xato formati va `save_frame` yo‘li):
   - `GET /api/datasets/imf/indicators?q=&country=UZB&limit=` — codelist qidiruvi:
     - kod yoki inglizcha so‘zlar, ko‘plik «s» hisobga olinmaydi;
     - tartib: aniq kod, keyin `country` uchun ma’lumoti borlari, keyin nomida so‘z oldinroq kelganlari.
   - `GET /api/datasets/imf/indicators/{code}?countries=UZB,KAZ` — har bir mamlakat uchun yillar, oxirgi
     haqiqiy yil va prognoz yillari.
   - `POST /api/datasets/imf` — `{indicators, countries=["UZB"], year_from?, year_to?, include_projections=false,
     title?}`. Natija: `source = "imf"` bo‘lgan to‘plam.
   - Alembic `0010`: `datasets_source_check` ga `imf` qo‘shildi. Downgrade IMF to‘plamlarini `upload` ga
     o‘tkazadi; provenance saqlanadi.

7. **Provenance:**
   - `source: "imf"`, `via: "imf_sdmx_api"`, `publisher`, `title`, `url` (dataset sahifasi), `license`,
     `license_url` (shartlar sahifasi), `attribution` (IMF talab qilgan qator), `terms_note`;
   - `retrieved_at`, `indicators`, `indicator_codes` (tartib saqlanadi — JSONB kalit tartibini saqlamaydi),
     `request_urls`;
   - `indicator_meta` (ustun, nom, birlik kodi, `latest_actual`, olingan yoki tashlangan prognoz yillari,
     mamlakat metama’lumoti: metodologiya, asosiy yil, valyuta, `SCALE`, kesh holati);
   - `data_version` (WEO `UPDATE_DATE`), `countries`, `years`, `requested_years`, `include_projections`,
     `cached`, `stale`, `is_sample: false`.
   - DOCX (`docx_builder.imf_source`) quyidagilarni yozadi: manba qatori, API izohi, ko‘rsatkichlar,
     mamlakatlar, yillar, olingan sana, prognoz holati va o‘zgartirishlar tavsifi. Adabiyotlar ro‘yxatiga
     IMF WEO data set yozuvi qo‘shiladi.

## Oqibatlar
- Foydalanuvchi O‘zbekiston va boshqa mamlakatlar (masalan, Markaziy Osiyo) bo‘yicha IMF makroko‘rsatkichlarini
  bir xil manba va metodologiya bilan tahlilga oladi. Haqiqiy ma’lumot va prognoz aniq ajratiladi.
- Web: «Ma’lumot tahlili» sahifasidagi **IMF ko‘rsatkichlari (World Economic Outlook)** bloki (qidiruv →
  belgilash → import). UI matnlari `uz.ts` dagi yangi `imf` blokida. Qo‘llanma — `docs/user-guide/imf.md`.
- Testlar: `tests/unit/test_imf.py`, `tests/integration/test_imf_import.py` (yozib olingan haqiqiy javoblar,
  `MockTransport`), `tests/live/test_imf_live.py` (`-m live`, CI dagi mavjud «Academic APIs (real calls…)»
  ishiga avtomatik kiradi — u `-m live` bilan barcha live testlarni ishga tushiradi).
- Ma’lum cheklovlar:
  - ko‘rsatkich nomlari va ta’riflari inglizcha (IMF e’lon qilganidek, tarjima qilinmaydi);
  - faqat WEO (IFS, BOP, GFS va boshqa IMF bazalari ulanmagan);
  - faqat yillik ma’lumot;
  - rasmiy so‘rov limiti noma’lum (5-band);
  - `scripts/warm_cache.py` da IMF uchun oflayn kesh rejimi yo‘q;
  - Playwright e2e testi yozilmagan.
