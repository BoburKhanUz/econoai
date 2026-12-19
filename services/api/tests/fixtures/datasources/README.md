# World Bank fixtures (test-only)

Recorded real responses (2026-12-19, no key, generic User-Agent). Used only by unit tests — never imported by `app/`.

| File | Request |
|---|---|
| `wb_data360_cpi_uzb_kaz.json` | `GET data360api.worldbank.org/data360/data?DATABASE_ID=WB_WDI&INDICATOR=WB_WDI_FP_CPI_TOTL_ZG&REF_AREA=UZB,KAZ&timePeriodFrom=2015&timePeriodTo=2020&skip=0` |
| `wb_data360_empty.json` | same endpoint with `INDICATOR=WB_WDI_NOT_A_CODE` → `count: 0` |
| `wb_v2_indicator_cpi.json` | `GET api.worldbank.org/v2/indicator/FP.CPI.TOTL.ZG?format=json` |

The v2 *data* endpoint (`/v2/country/.../indicator/...`) answered HTTP 502 on every attempt that day (as in Spike 02),
so no successful v2 data response could be recorded. The v2 success unit test builds a small payload in the test
itself from the documented v2 schema (`[{page, pages, ...}, [{indicator, country, countryiso3code, date, value}]]`)
and is labelled as such.
