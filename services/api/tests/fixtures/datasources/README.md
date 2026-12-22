# Data source fixtures (test-only): World Bank and SIAT

Recorded real responses (2026-12-19, no key, generic User-Agent). Used only by unit tests — never imported by `app/`.

| File | Request |
|---|---|
| `wb_data360_cpi_uzb_kaz.json` | `GET data360api.worldbank.org/data360/data?DATABASE_ID=WB_WDI&INDICATOR=WB_WDI_FP_CPI_TOTL_ZG&REF_AREA=UZB,KAZ&timePeriodFrom=2015&timePeriodTo=2020&skip=0` |
| `wb_data360_empty.json` | same endpoint with `INDICATOR=WB_WDI_NOT_A_CODE` → `count: 0` |
| `wb_v2_indicator_cpi.json` | `GET api.worldbank.org/v2/indicator/FP.CPI.TOTL.ZG?format=json` |
| `wb_v2_cpi_uzb_kaz.json` | (2026-12-20) `GET api.worldbank.org/v2/country/UZB;KAZ/indicator/FP.CPI.TOTL.ZG?format=json&source=2&per_page=1000&date=2015:2020&page=1` — header `sourceid: 2`, `lastupdated: 2026-12-16` |

The v2 *data* endpoint (`/v2/country/.../indicator/...`) answered HTTP 502 on every attempt on 2026-12-19 (as in
Spike 02); on 2026-12-20 it answered and `wb_v2_cpi_uzb_kaz.json` was recorded. Its values equal the Data360
recording to Data360's 6 published decimals (unit test `test_v2_and_data360_recorded_values_agree`). The v2 success unit test builds a small payload in the test
itself from the documented v2 schema (`[{page, pages, ...}, [{indicator, country, countryiso3code, date, value}]]`)
and is labelled as such.

## SIAT (`siat/`, ADR-019)

Recorded real responses of the SIAT portal (Statistics Agency of the Republic of Uzbekistan, CC BY 4.0),
User-Agent `EconoAI/0.1 (research prototype)`, **trimmed** to keep them small: only the listed rows and periods
are kept, the catalogue keeps only the branches leading to the listed indicators (and no `icon_svg`), and the
responsible officer's name, phone and e-mail metadata rows are removed (personal data; the app never stores
them either). Values are not changed. Used only by tests — never imported by `app/`.

| File | Request (recorded) | Kept |
|---|---|---|
| `catalog_trimmed.json` | `GET https://api.siat.stat.uz/sdmx/json/` (2026-12-22; 3277 indicators in full) | indicators 245, 246, 582, 660, 1189, 1582, 1900, 2401 |
| `sdmx_data_246_trimmed.json` | `GET https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_246.json` (2026-12-22) | codes 1700, 1735, 1703, 1706 + districts 1735401, 1703202; 2015–2022 |
| `sdmx_data_582_trimmed.json` | `…/sdmx_data_582.json` (2026-12-22) | 1700 (national only); 2015–2022 |
| `sdmx_data_1582_trimmed.json` | `…/sdmx_data_1582.json` (2026-12-22, quarterly) | 1700, 1703; 2023-Q1…2024-Q4 |
| `sdmx_data_2401_trimmed.json` | `…/sdmx_data_2401.json` (2026-12-22, monthly) | 1700, 1703 + district 1703202; 2024-M01…2024-M06 |
| `sdmx_data_1900_trimmed.json` | `…/sdmx_data_1900.json` (2026-12-20) | 1700, 1703; 2001–2003 + the stray `Unnamed: 26–28` columns the file really has |
| `sdmx_data_1189_trimmed.json` | `…/sdmx_data_1189.json` (2026-12-22, KQIT classifier, not territorial) | codes 100.0, 110, 120.0, 210; 2020–2023 |
