# Connector fixtures (test-only)

Recorded real API responses (2026-12-19, no keys, generic User-Agent), trimmed by the request itself
(`per_page`/`rows`/`max_results` = 3). Used only by parser unit tests — never imported by `app/`.

| File | Request |
|---|---|
| `openalex_search.json` | `GET api.openalex.org/works?search=remittances household consumption&per_page=3&filter=publication_year:>2014&select=…` |
| `crossref_search.json` | `GET api.crossref.org/works?query.bibliographic=remittances+household+consumption&rows=3&select=…` |
| `arxiv_search.xml` | `GET export.arxiv.org/api/query?search_query=all:"inflation targeting" AND (cat:econ.GN OR cat:q-fin.GN)&max_results=3` |
| `s2_rate_limited.json` | Semantic Scholar paper search without a key → HTTP 429 body |
| `scopus_no_key.json` | Scopus search without a key → HTTP 401 body |

No recorded *successful* Semantic Scholar response exists (keyless requests were always 429); its parser test
uses a small payload written from the documented schema and is marked as such.
