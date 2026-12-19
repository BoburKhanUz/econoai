# Reference fixtures (test-only)

Recorded real Crossref responses (2026-12-19, no key, generic User-Agent `EconoAI/0.1 (research prototype)`).
Used only by the citation-style unit tests and the library API integration tests — never imported by `app/`.

| File | Request | Type |
|---|---|---|
| `crossref_10_1016_j_worlddev_2010_10_006.json` | `GET api.crossref.org/works/10.1016/j.worlddev.2010.10.006` | journal-article |
| `crossref_10_4324_9780429423765.json` | `GET api.crossref.org/works/10.4324/9780429423765` | book |
| `crossref_10_1093_acprof_oso_9780198736912_003_0030.json` | `GET api.crossref.org/works/10.1093/acprof:oso/9780198736912.003.0030` | book-chapter |
