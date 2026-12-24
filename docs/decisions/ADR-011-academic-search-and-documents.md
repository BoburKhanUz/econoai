# ADR-011: Ilmiy qidiruv connectorlari va PDF hujjatlar (2-bosqich)

**Holat:** Qabul qilingan (2-bosqich). Docker Compose da smoke test bilan tekshirilgan.

**Kontekst:** 2-bosqichda ikkita ish bor:
- ochiq ilmiy manbalarda qidiruv;
- PDF yuklash → tahlil → manbali savol-javob.

Shartlar:
- mock va haqiqiy natija aralashmaydi;
- Scopus faqat rasmiy API orqali;
- har bir natijada `Provenance`;
- maxfiy ma’lumot faqat lokal LLM ga boradi (ADR-006, ADR-009).

## Qaror

### Qidiruv
1. **Connectorlar** (`app/connectors/`) — faqat `httpx`, yangi dependency yo‘q.
   - OpenAlex, Crossref, arXiv kalitsiz ishlaydi.
   - Semantic Scholar faqat kalit bilan ishlaydi: kalitsiz so‘rovlar bu IP dan doim 429 qaytardi.
   - Scopus faqat holat tekshiradi: kalitsiz `not_configured` va hech narsa yuborilmaydi; qidiruv hali amalga oshirilmagan.
   - Kalit va `mailto` so‘rovga qo‘shiladi, lekin `Provenance.request_url` va keshga yozilmaydi.
2. **Kesh:** Postgres `connector_cache` (TTL `SEARCH_CACHE_TTL_HOURS`). Faqat `ok` natija saqlanadi; keshdan kelgan natija `cached=true` bilan belgilanadi.
3. **Birlashtirish:** natijalar DOI, so‘ng sarlavha+yil bo‘yicha birlashtiriladi.
   - Maydonlar manbalar orasida aralashtirilmaydi: bitta manbaning yozuvi olinadi, qolganlari `sources` ro‘yxatida.
4. **So‘rov generatori:** LLM faqat tushunchalarni JSON shaklida ajratadi; OpenAlex/Crossref/arXiv/Scopus so‘rovlarini **kod** yig‘adi.
   - Scopus so‘rovi faqat matn sifatida beriladi, natija emas.

### Hujjatlar
5. **Docling** (MIT) — ixtiyoriy `docs` extra, faqat worker image da, lazy import.
   - Torch (BSD/Apache) va torchvision PyTorch CPU indeksidan **juftlab** pinlanadi (2.14 / 0.29). PyPI dagi torchvision 0.29 torch 2.16 bilan ishlamadi (`torchvision::nms` xatosi).
   - Asosiy API image yengil qoladi.
6. **OCR default o‘chiq** (`DOCS_OCR_ENABLED=false`): skan PDF matnsiz chiqadi va bu holda hujjat `failed` («matn topilmadi») bo‘ladi.
   - **2026-12-24: ADR-020 bilan almashtirildi** — OCR yoqilgan, lekin faqat matn qatlami yo‘q sahifalar uchun (Tesseract).
7. **Yuklash:** xom body (`application/pdf`) bilan qabul qilinadi, `python-multipart` dependency qo‘shilmaydi.
   - Hajm cheklovi oqim davomida tekshiriladi; `%PDF-` imzosi tekshiriladi.
   - Fayl `STORAGE_DIR/uploads/<uuid>.pdf` ga saqlanadi; tahlil Postgres navbatidagi `parse_document` ishi orqali bajariladi (ADR-004).
8. **Bo‘laklash:** sarlavha va sahifa raqami saqlanadi, shunda javob sahifa yoki bo‘limga havola bera oladi.
9. **Qidiruv (retrieval):** gibrid usul.
   - Postgres FTS (`simple` konfiguratsiya, normallashtirilgan matn, prefiks so‘rov — o‘zbek qo‘shimchalari uchun).
   - pgvector kosinus masofasi.
   - Ikkalasi RRF bilan birlashtiriladi.
   - `vector` ustuni o‘lchamsiz, ANN indeksi yo‘q (MVP hajmida to‘liq skan yetarli). Embedding modeli almashsa, hujjatlar qayta indekslanadi.
10. **Embeddinglar faqat lokal Ollama orqali** (`EMBEDDING_MODEL`; bo‘sh = o‘chiq, faqat FTS).
    - Hujjat matni bulutga embedding uchun yuborilmaydi.
11. **Maxfiylik:** maxfiy ma’lumot topilgan yoki foydalanuvchi belgilagan hujjat `confidential` bo‘ladi.
    - Bu belgi qaytarib olinmaydi.
    - Bunday hujjat bo‘yicha javoblar faqat lokal LLM da beriladi.

## Oqibatlar
- Worker image katta: ~2.9 GB (venv ~2.0 GB, shundan torch ~0.8 GB); api image ~370 MB.
  Docling modellari birinchi tahlilda Hugging Face dan yuklanadi va `appdata` volume da (`HF_HOME=/data/hf-cache`) qoladi.
  *Yangilanish (2026-12-22):* CI da Hugging Face 429 qaytargani uchun modellar endi worker image ga qurish vaqtida
  yuklanadi (`/opt/docling-models`, `DOCLING_ARTIFACTS_PATH`, ~0.7 GB); tahlil vaqtida yuklab olish yo‘q.
- Real API testlari (`pytest -m live`, 5 ta golden so‘rov) va Docling testi (`-m docling`) alohida CI job larda.
- FTS da o‘zak ajratish (stemming) yo‘q; prefiks so‘rov qisman o‘rnini bosadi.
- Semantic Scholar va Scopus kalit va obuna bo‘lmaguncha «ishlaydi» deb ko‘rsatilmaydi.
