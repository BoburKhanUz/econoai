# ADR-006: Scopus alohida connector va ma’lumot kelib chiqishi qoidasi

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Kontekst:** Scopus API institutsional obuna va kalitga bog‘liq; hozir ruxsat yo‘q. Mock va haqiqiy natijalar aralashmasligi kerak.

**Qaror:**
- `connectors/academic/scopus.py` — umumiy `AcademicConnector` kontraktini bajaradi; `SCOPUS_API_KEY` / `SCOPUS_INSTTOKEN` bo‘lmasa status `not_configured`
  va qidiruvlarda ishtirok etmaydi. Namuna natija qaytarmaydi.
- Har bir natijada `Provenance { source, retrieved_at, request_id, is_sample }`; UI manba belgisini ko‘rsatadi.
- Fixture/mock faqat `tests/` ichida; production kodda importi CI lint qoidasi bilan taqiqlanadi.
- Scopus sintaksisidagi so‘rov matni API siz ham ko‘rsatilishi mumkin — "so‘rov matni, natija emas" belgisi bilan.
- CiteScore ko‘rsatilganda Scopus sarlavha sahifasiga havola. Scraping yo‘q.

**Oqibatlar:** Ruxsat kelganda faqat env qo‘shiladi va `tests/live/test_scopus.py` ishga tushiriladi.
