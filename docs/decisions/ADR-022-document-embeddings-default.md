# ADR-022: Hujjat qidiruvida embedding (`bge-m3`) yangi o‘rnatishlarda yoqiladi; uzilishda matnli qidiruvga qaytish

**Holat:** Qabul qilingan (2026-12-25). ADR-010 (3-band: `bge-m3` tanlovi) va ADR-011 (10-band: embedding
faqat lokal Ollama orqali) davomi. GPU dagi xatti-harakat hali o‘lchanmagan (pastga qarang).

**Kontekst:**
- Hujjat savollari uchun qidiruv: Postgres full-text (FTS) + pgvector, natijalar RRF bilan birlashtiriladi
  (`app/documents/service.py:retrieve`, k = `DOCS_RETRIEVAL_K` = 6). Embedding `EMBEDDING_MODEL` bo‘sh bo‘lsa
  o‘chiq edi; vektor yo‘li faqat soxta (test) embedder bilan sinalgan edi.
- ADR-010 `bge-m3` ni 12 ta so‘rovli kichik to‘plamda tanlagan (recall@1 = 1.00), lekin bu kod bazasida haqiqiy
  model bilan ishlatilmagan edi.
- Haqiqiy `bge-m3` bilan tekshiruvda topilgan kamchiliklar:
  1. hujjat yuklanayotganda embedding modeli javob bermasa (Ollama o‘chiq, model yuklanmagan, vaqt tugadi),
     **butun hujjat** tahlili xato bilan tugardi — Docling allaqachon o‘qigan matn ham yo‘qolardi;
  2. embedding yoqilishidan oldin (yoki boshqa model bilan) yuklangan hujjatlar **doimiy ravishda faqat
     FTS** da qolardi: ularni qayta embedding qilish yo‘li yo‘q edi;
  3. bunday hujjatlar bo‘yicha javobda `retrieval: "hybrid"` deb ko‘rsatilardi, aslida faqat FTS ishlagan;
  4. savol embeddingi uchun vaqt chegarasi 300 s edi — model band bo‘lsa, foydalanuvchi 5 daqiqa kutardi.

## O‘lchov (`scripts/eval_rag.py`, 2026-12-25)

- Korpus: repozitoriydagi haqiqiy matnlar — 2 ta namoyish o‘quv matni (`demo/docs/src/*.html`) va 4 ta
  foydalanuvchi qo‘llanmasi sahifasi (`var-irf-kointegratsiya`, `ocr`, `backup`, `imf`). Production chunker
  (1500/200 belgi) bilan **52 ta bo‘lak**. Docling ishlatilmadi (matn bloklari to‘g‘ridan-to‘g‘ri berildi).
- Savollar: **50 ta** (`scripts/eval_rag_questions.json`): 8 ta matn atamalari bilan (lexical), 31 ta boshqa
  so‘zlar bilan qayta ifodalangan o‘zbekcha (paraphrase), 5 ta o‘zbekcha kirill, 6 ta ruscha. Har bir savolning
  javobi matnda bor (dalil satri ko‘rsatilgan; skript topilmasa, savolni rad etadi).
- Model: `bge-m3` (Ollama 0.40.24, CPU), 1024 o‘lcham. Qidiruv — production `service.retrieve`.
- Xom natija: `docs/audit/logs/2026-12-25-rag-eval-bge-m3.{log,json}`; tahlil: `docs/audit/2026-12-25-rag-eval.md`.

| To‘plam | n | Rejim | recall@1 | recall@3 | recall@6 | MRR@10 | natijasiz |
|---|---|---|---|---|---|---|---|
| hammasi | 50 | faqat FTS | 0.360 | 0.560 | 0.600 | 0.469 | 11 |
| hammasi | 50 | faqat vektor | 0.660 | 0.860 | 0.960 | 0.760 | 0 |
| hammasi | 50 | gibrid (RRF) | 0.620 | 0.860 | 0.940 | 0.745 | 0 |
| paraphrase | 31 | faqat FTS | 0.387 | 0.645 | 0.710 | 0.530 | 0 |
| paraphrase | 31 | gibrid | 0.516 | 0.806 | 0.903 | 0.675 | 0 |
| kirill + rus | 11 | faqat FTS | 0 | 0 | 0 | 0 | 11 |
| kirill + rus | 11 | gibrid | 0.727 | 0.909 | 1.000 | 0.803 | 0 |

Raqamlar nimani ko‘rsatadi va nimani ko‘rsatmaydi:
- Bu to‘plamda gibrid qidiruv FTS dan aniq yaxshi: kerakli parcha javobga beriladigan 6 ta parcha ichida
  50 tadan 47 savolda (FTS: 30). Kirill va ruscha savollarda FTS hech narsa topmaydi (lotin matnda so‘z
  mos kelmaydi), gibrid 11 tadan 11 tasida top-6 da topadi.
- Gibrid va «faqat vektor» farqi 1–2 savol (n = 50) — bu namunada ulardan birini ustun deyish uchun asos yo‘q.
- Kichik namuna, bitta mavzu sohasi, 52 bo‘lak. Savollarni shu ish muallifi yozgan. Boshqa hujjatlarda
  (uzun maqolalar, jadvallar, OCR matn) natija farq qilishi mumkin.
- Tezlik (yuklangan 4 yadroli CPU, boshqa jarayonlar bilan): savol embeddingi bilan qidiruv medianasi 3.0 s,
  FTS 2 ms; 8–9 bo‘lakli hujjat embeddingi 33–328 s. GPU da o‘lchanmagan.

## Qaror

1. **Yangi o‘rnatishlarda embedding yoqiladi:** `.env.example` da `EMBEDDING_MODEL=bge-m3`.
   - Kod va compose da standart qiymat bo‘sh qoladi (model nomi kodda yozilmaydi — ADR-002/009). Mavjud `.env`
     da o‘zgaruvchi bo‘lmasa, xatti-harakat o‘zgarmaydi.
   - Model avtomatik yuklab olinmaydi: compose da hech qaysi model uchun `pull` qadami yo‘q (chat modeli ham
     qo‘lda: `ollama pull …`). Qo‘llanmalarda `ollama pull bge-m3` (1.2 GB) qadami bor.
2. **6 GB VRAM:** `.env.example` da `EMBEDDING_NUM_GPU=0` — embedding modeli Ollama da faqat CPU/RAM da
   ishlaydi (`/api/embed` ga `options.num_gpu`), GPU esa chat modeliga qoladi.
   - Sabab: `gemma4:e4b` RTX 3060 Laptop (6 GB) da `num_ctx` 8192 bilan `100% GPU` sig‘di (embeddingsiz).
     `bge-m3` (567M parametr, F16, 1.2 GB) ham GPU ga yuklansa, Ollama modellarni almashtirib yuklashi yoki
     chat modelining bir qismini CPU ga tushirishi mumkin.
   - Narxi: hujjat embeddingi CPU da sekinroq (worker fonida), savol embeddingi CPU da qisqa matn uchun.
   - **Sinalmagan:** GPU li kompyuterda o‘lchanmagan. Tekshirish: savol bergandan keyin `ollama ps` —
     `bge-m3` `100% CPU`, `gemma4:e4b` `100% GPU` bo‘lishi kerak. Bo‘sh qiymat — Ollama o‘zi hal qiladi.
3. **Embedding uzilishi hech narsani buzmaydi:**
   - yuklashda model javob bermasa, hujjat **FTS bilan tayyor** bo‘ladi (`embedding_model` = bo‘sh, ro‘yxatda
     «faqat matnli qidiruv»), sabab worker logida va vazifa natijasida (`embedding_error`);
   - savolda model javob bermasa yoki `EMBEDDING_QUERY_TIMEOUT_SECONDS` (60) tugasa, javob FTS bilan beriladi
     va izohda yoziladi (avvaldan bor edi, endi qisqa vaqt chegarasi bilan);
   - hujjat partiyasi uchun vaqt chegarasi `EMBEDDING_TIMEOUT_SECONDS` (600; yuklangan CPU da 8 bo‘lak 300 s
     dan oshgani kuzatildi).
4. **Qayta embedding:** `python -m app.cli reembed-documents [--document ID] [--force] [--dry-run]` —
   `EMBEDDING_MODEL` bilan embedding qilinmagan tayyor hujjatlarning bo‘laklariga vektor qo‘shadi (fayl qayta
   o‘qilmaydi). Idempotent, har hujjat alohida tranzaksiyada; xatoda to‘xtaydi, qayta ishga tushirilsa davom
   etadi; shu vaqtda qayta tahlil qilingan hujjatni o‘tkazib yuboradi.
5. **`retrieval` rostini aytadi:** tanlangan hujjatlardan hech birida joriy model vektorlari bo‘lmasa,
   `"fulltext"` (savol embedding qilinmaydi); ba’zilarida bo‘lmasa — izoh «N ta hujjat uchun embedding hali
   hisoblanmagan».

## Oqibatlar

- Yangi dependency yo‘q. Migratsiya yo‘q: `document_chunks.embedding` turi o‘lchamsiz `vector` (0005), har
  hujjatda `embedding_model` saqlanadi va vektor qidiruvi faqat joriy model bilan embedding qilingan
  hujjatlarda ishlaydi (turli o‘lchamli vektorlar solishtirilmaydi). ADR-010 dagi `vector(1024)` rejasi
  amalga oshirilmagan — bu ataylab.
- Vektor indeksi (HNSW/IVFFlat) yo‘q: 10–30 foydalanuvchi va yuzlab hujjat uchun to‘liq skan yetarli
  (o‘lchanmagan; hujjatlar soni ko‘paysa qayta ko‘riladi).
- Compose e2e (CI) `.env.example` dan foydalanadi: CI Ollama sida `bge-m3` yo‘q, shuning uchun u yerda
  hujjatlar FTS bilan tayyor bo‘ladi (3-band) — bu yo‘l CI da sinaladi, vektor yo‘li esa yo‘q.
- Embedding modeli holati «Tizim holati» blokida ko‘rsatilmaydi (ochiq masala).
- RRF kuzatuvi (keyingi ish): kichik korpusda vektor qidiruvining 30 ta nomzodi deyarli barcha bo‘laklarni
  qamraydi, FTS esa umumiy so‘zlar («qanday», «nima») bo‘yicha ko‘p bo‘lakni topadi; shu sababli 3 ta savolda
  vektor top-5 da topgan parcha gibrid top-10 dan tushib qoldi. O‘zgartirish alohida (shu to‘plamda emas)
  savollar bilan baholanishi kerak.
