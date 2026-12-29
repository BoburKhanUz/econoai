# Connector fixtures (test-only)

Recorded real API responses (2026-12-19, no keys, generic User-Agent), trimmed by the request itself
(`per_page`/`rows`/`max_results` = 3). Used only by parser unit tests — never imported by `app/`.

| File | Request |
|---|---|
| `openalex_search.json` | `GET api.openalex.org/works?search=remittances household consumption&per_page=3&filter=publication_year:>2014&select=…` |
| `crossref_search.json` | `GET api.crossref.org/works?query.bibliographic=remittances+household+consumption&rows=3&select=…` |
| `arxiv_search.xml` | `GET export.arxiv.org/api/query?search_query=all:"inflation targeting" AND (cat:econ.GN OR cat:q-fin.GN)&max_results=3` |
| `openalex_uz_search.json` | 2026-12-27: `GET api.openalex.org/works?search=investitsiya iqtisodiy o'sish&per_page=3&filter=language:uz&select=…` |
| `doaj_search.json` | 2026-12-27: `GET doaj.org/api/search/articles/foreign direct investment economic growth?pageSize=3` |
| `openaire_search.json` | 2026-12-27: `GET api.openaire.eu/graph/v3/research-products?search=foreign direct investment economic growth Uzbekistan&type=publication&pageSize=3&fromPublicationDate=2015-01-01` |
| `hal_search.json` | 2026-12-27: `GET api.archives-ouvertes.fr/search/?q=foreign direct investment economic growth&rows=3&fq=producedDateY_i:[2020 TO *]&fl=…` |
| `worldbank_okr_search.json` | 2026-12-27: `GET openknowledge.worldbank.org/server/api/discover/search/objects?query=foreign direct investment economic growth&dsoType=item&size=3&f.dateIssued=[2020 TO 2100],equals` |
| `ziyonet_search.json` | 2026-12-27: `GET api.ziyonet.uz/api/uz/search?search=investitsiya&books=1` |
| `journal_oai.xml` | written by hand after the real answers of two OJS journals (2026-12-29); titles and people are invented |
| `s2_rate_limited.json` | Semantic Scholar paper search without a key → HTTP 429 body |
| `scopus_no_key.json` | Scopus search without a key → HTTP 401 body |

No recorded *successful* Semantic Scholar response exists (keyless requests were always 429); its parser test
uses a small payload written from the documented schema and is marked as such.
