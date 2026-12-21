# World Bank fixtures (test-only)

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
