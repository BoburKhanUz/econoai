# Ma’lumotlar: jadval yuklash va World Bank importi

Modul egalari: `services/api/app/datasets/` (yuklash, tozalash), `services/api/app/datasources/` (World Bank),
`services/api/app/api/datasets.py` (API). Tamoyil: **hech narsa jim o‘zgartirilmaydi** — har bir tozalash qadami
ma’lumot to‘plamining `report` ro‘yxatida yoziladi.

## Jadval yuklash (`POST /api/datasets`)

Tana — xom CSV/XLSX fayl (multipart emas). So‘rov parametrlari: `filename`, `title`, `sheet`, `confidential`,
`long_format` (quyida).

| Holat | Nima qilinadi | Hisobotda |
|---|---|---|
| Kodlash | UTF-8 (BOM bilan ham), bo‘lmasa Windows-1251 | `Fayl kodlashi: cp1251.` |
| Ajratgich | Ko‘p qatorni bir xil (≥ 2) ustunga bo‘ladigan belgi; teng bo‘lsa `;` > tab > `,` > `|` | — |
| O‘nlik ajratgich | Har ustun uchun alohida, dalilga qarab (`14 154,60`, `1.234,5`, `1,234.5`) | noaniq bo‘lsa — ustun izohi |
| Foiz, unicode minus, NBSP | Belgi olib tashlanadi, qiymat 100 ga bo‘linmaydi | ustun izohi |
| Bo‘sh/yo‘q qiymat | `""`, `-`, `..`, `n/a`, `x`, ... → bo‘sh; to‘ldirilmaydi | `missing` soni |
| O‘qilmagan qiymat | ≥ 90 % son bo‘lsa ustun son; qolgani bo‘sh deb olinadi | `«ustun»: N ta qiymat ... o‘qilmadi` |
| Jadval nomi (sarlavha ustida) | Yuqoridagi bitta katakli qatorlar, keyingi qator sarlavhaga o‘xshasa | `Jadval sarlavhasi deb N ta yuqori qator o‘tkazib yuborildi: «...»` |
| Izohlar (jadval ostida) | `Izoh:`, `Manba:`, `Примечание`, `*`, `1)` bilan boshlanadigan bitta katakli oxirgi qatorlar | `Jadval ostidagi N ta izoh qatori ma’lumotga qo‘shilmadi: «...»` |
| Takror qatorlar | Olib **tashlanmaydi**, sanaladi | `N ta qator boshqa qatorning aynan takrori ...` |
| Yillar ustunlarda (SIAT eksporti) | O‘zgartirilmaydi, ogohlantiriladi | `Jadval keng formatda: yillar ustunlarda ...` |
| Shaxsiy ma’lumot | Faqat butun sonli va matn kataklari tekshiriladi (JSHSHIR, karta, hisob, telefon, e-pochta) | `confidential=true`, AI faqat lokal |

Cheklovlar: 200 000 qator, 200 ustun, `UPLOAD_MAX_MB` (standart 50 MB). Eski `.xls` qabul qilinmaydi.
Fayl tahlili API ning asosiy hodisalar siklini to‘xtatmaydi (threadpool). Taxminiy tezlik: 14 MB / 199 000 qatorli
CSV — band mashinada (`nice -n 19`) 18–20 soniya.

### Uzun format (`long_format=true`)

SIAT va stat.uz jadvallari ko‘pincha «keng»: `Code, Hudud, 2010, 2011, ...`. Vaqt qatori va panel vositalari
uzun formatni talab qiladi. `long_format=true` bilan yil ustunlari `Yil` va `Qiymat` ga aylantiriladi, qolgan
ustunlar har qatorda takrorlanadi. Qiymatlar o‘zgartirilmaydi, bo‘sh kataklar bo‘sh qoladi va sanaladi.
Kamida 2 ta sonli yil ustuni bo‘lmasa — 422 va o‘zbekcha xabar. Veb-interfeysda bu tanlov hali yo‘q (backlog).

## World Bank WDI importi (`POST /api/datasets/worldbank`)

- Avval v2 API (`source=2` — faqat World Development Indicators), ishlamasa Data360 (`DATABASE_ID=WB_WDI`).
  `source=2` siz v2 boshqa bazalar (masalan Global Economic Monitor) indikatorlarini ham beradi — ular WDI deb
  noto‘g‘ri belgilanardi.
- Faqat yillik kuzatuvlar olinadi; boshqa davrlar (`2020Q1`, `2020M01`) sanaladi va hisobotda aytiladi.
- Natija: `iso3, country, year, <kod>...`. Hech narsa to‘ldirilmaydi yoki interpolyatsiya qilinmaydi. Hisobotda:
  qiymati umuman yo‘q mamlakatlar, so‘ralgan davrda qiymati yo‘q yillar (mamlakat bo‘yicha), bir-biriga zid
  takror qiymatlar (bo‘sh qoldiriladi).
- Kesh: Postgres `connector_cache`, kalit = (indikator, saralangan mamlakatlar, yillar). Turli mamlakat/yil/indikator
  hech qachon bir kalitga tushmaydi (integratsiya testi). TTL `WORLDBANK_CACHE_TTL_HOURS` (168 soat). World Bank
  ishlamasa — muddati o‘tgan, lekin haqiqiy oxirgi javob (`cached: true`, asl `retrieved_at`).
- Butun import 90 soniyalik muddat bilan cheklangan; oshsa — 502 va o‘zbekcha xabar (yoki eski kesh).
- v2 va Data360 bir xil qiymat beradi, lekin Data360 6 o‘nlik xonagacha yaxlitlaydi (testda tekshirilgan).

### Provenance (`dataset.provenance`)

| Maydon | Ma’nosi |
|---|---|
| `source`, `license`, `is_sample` | `worldbank`, `CC BY 4.0`, `false` |
| `endpoints`, `request_urls` | Qaysi API va aniq so‘rov manzillari |
| `retrieved_at`, `cached` | Eng erta olingan vaqt; keshdanmi |
| `indicators` | kod → nom |
| `indicator_meta` | kod → `name, endpoint, retrieved_at, cached, unit / unit_code, unit_multiplier, source_organization, source_note, last_updated, source_id, non_annual_skipped` |
| `data_version` | WDI `lastupdated` (faqat v2 beradi) |
| `countries`, `years` | So‘rov |

Ustun izohida (`columns[].note`) birlik ko‘rsatiladi, masalan `Inflation, consumer prices (annual %) [PC_A]`
(Data360). v2 da birlik odatda indikator nomining o‘zida (`(annual %)`, `(current US$)`).

## Qayta tiklanuvchanlik

Tahlil (`analysis_runs`) → `dataset_id` → tozalangan CSV (o‘zgarmaydi) + `report` (tozalash qadamlari) +
yuklangan fayl uchun asl fayl va `sha256`, World Bank uchun `provenance`. Kamchiliklar va backlog —
`docs/audit/overnight/data.md`.

## Testlar

- `tests/unit/test_dataset_parsing.py`, `tests/unit/test_worldbank.py` (yozib olingan haqiqiy javoblar:
  `tests/fixtures/datasources/`)
- `tests/integration/test_datasets.py`, `tests/integration/test_worldbank_import.py` (haqiqiy Postgres, HTTP — MockTransport)
- `uv run pytest -q -m live tests/live/test_worldbank_live.py` — haqiqiy World Bank API
