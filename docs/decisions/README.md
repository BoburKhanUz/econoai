# Arxitektura qarorlari (ADR)

Har bir muhim texnik qaror qisqa fayl sifatida yoziladi: kontekst → qaror → oqibatlar.
Holatlar: `Taklif` · `Qabul qilingan` · `Almashtirilgan (ADR-xxx bilan)`.

| ADR | Qaror | Holat |
|---|---|---|
| [001](ADR-001-single-python-backend.md) | MVP da Go yo‘q; Next.js + FastAPI | Qabul qilingan |
| [002](ADR-002-pluggable-llm-providers.md) | Almashtiriladigan LLM provayderlari (Ollama + tashqi API) | Qabul qilingan |
| [003](ADR-003-postgres-pgvector.md) | PostgreSQL + pgvector | Qabul qilingan |
| [004](ADR-004-postgres-job-queue.md) | MVP da Redis o‘rniga Postgres navbati | Qabul qilingan |
| [005](ADR-005-langgraph-scope.md) | LangGraph faqat real workflow uchun | Qabul qilingan |
| [006](ADR-006-scopus-connector-provenance.md) | Scopus alohida connector; ma’lumot kelib chiqishi qoidasi | Qabul qilingan |
| [007](ADR-007-local-first-deployment.md) | Avval lokal, keyin server | Qabul qilingan |
| [008](ADR-008-stack-libraries-and-tooling.md) | Skelet kutubxonalari va vositalari | Qabul qilingan |
| [009](ADR-009-llm-routing-auth-chat.md) | LLM adapterlari, maxfiy marshrutlash, auth, SSE chat (1-bosqich) | Qabul qilingan |
| [010](ADR-010-local-model-and-embedding-choice.md) | Lokal LLM (`gemma4:e4b`) va embedding (`bge-m3`) tanlovi — Spike 5 | Taklif |
| [011](ADR-011-academic-search-and-documents.md) | Ilmiy qidiruv connectorlari, Docling, gibrid retrieval (2-bosqich) | Qabul qilingan |
| [012](ADR-012-analysis-engine.md) | Tahlil dvigateli: statsmodels, linearmodels, golden testlar (3-bosqich) | Qabul qilingan |
| [013](ADR-013-datasets-charts-assistant.md) | Ma’lumotlar to‘plami, World Bank, tahlil natijalari, SVG grafiklar, AI tahlil yordamchisi (3-bosqich) | Qabul qilingan |
| [014](ADR-014-docx-reports-references.md) | DOCX hisobot (python-docx), manbalar kutubxonasi, APA/GOST uslublari (4-bosqich) | Qabul qilingan |
| [015](ADR-015-demo-data-siat.md) | Namoyish ma’lumotlari: SIAT ochiq statistikasi (CC BY 4.0), o‘quv PDF lari (4-bosqich) | Qabul qilingan |
| [016](ADR-016-langgraph-deep-research.md) | Deep Research: LangGraph grafi, `deep_research` fon vazifasi, `research_runs` jadvali (5-bosqich) | Qabul qilingan |
| [017](ADR-017-playwright-browser-e2e.md) | Brauzer e2e testlari: Playwright, haqiqiy stek, so‘rovlarni soxtalashtirmasdan | Qabul qilingan |
| [018](ADR-018-rescan-detector-confidential-flags.md) | Detektor qo‘ygan «maxfiy» belgisini qayta tekshirish (D-01), ADR-009 ga istisno | Qabul qilingan |
| [019](ADR-019-siat-connector.md) | SIAT connectori: katalog qidiruvi, ko‘rsatkich importi, kesh, CC BY 4.0 provenance (backend) | Qabul qilingan |
| [020](ADR-020-ocr-scanned-pdf.md) | Skanerlangan PDF uchun OCR: Tesseract (uzb, uzb_cyrl, rus, eng), faqat matn qatlami yo‘q sahifalarda | Qabul qilingan |
| [021](ADR-021-imf-weo-connector.md) | IMF World Economic Outlook connectori: SDMX API, haqiqiy ma’lumot va prognoz ajratilishi, kesh, IMF atributsiyasi (B modul) | Qabul qilingan |
| [022](ADR-022-document-embeddings-default.md) | Hujjat qidiruvida `bge-m3` embedding yangi o‘rnatishlarda yoqiladi (50 savolli baho: top-6 da 0.94 / FTS 0.60), CPU da (`EMBEDDING_NUM_GPU=0`), uzilishda FTS, `reembed-documents` | Qabul qilingan |
| [023](ADR-023-fevd-engle-granger-did.md) | FEVD, Engle–Granger testi va farqlar farqi (DiD): alohida vositalar, CR1 klaster xatolari, TWFE dummy lar bilan (B modul) | Qabul qilingan |
| [024](ADR-024-storage-interface.md) | Fayl ombori interfeysi `Storage` (`app/storage/`): MVP da `LocalStorage` (joylashuv va zaxira o‘zgarmagan), `STORAGE_BACKEND=local`; S3-mos backend keyin, kafolatlari bilan | Qabul qilingan |
| [025](ADR-025-profitability.md) | Foyda va rentabellik tahlili `profitability`: yig‘indilar nisbati, xarajatlar tarkibi, zararsizlik nuqtasi (oxirgi davr), foyda/zarar xulosasi tekshiruvi (B modul, mikro tahlil) | Qabul qilingan |
| [026](ADR-026-admin-panel-audit-log.md) | Boshqaruv paneli: faqat sonlardan iborat faollik ko‘rinishi, fon vazifalari va xatolar, `admin_audit_log` harakatlar jurnali (parolsiz) | Qabul qilingan |
| [027](ADR-027-chat-analysis-turns.md) | Chatga asoslangan interfeys: fayl biriktirilgan savol — suhbat ichidagi tahlil (AI qadamlari, saqlangan run), rejimni qoida tanlaydi | Qabul qilingan |
| [028](ADR-028-chat-tool-router.md) | Chatda vositani AI tanlaydi: ilmiy qidiruv va hujjatlar, manbalar javob bilan saqlanadi, maxfiy suhbatda qidiruv yo‘q | Qabul qilingan |
| [029](ADR-029-auto-data.md) | Savoldan rasmiy ma’lumotni avtomatik topish: LLM faqat atamani ajratadi, kod World Bank/SIAT ko‘rsatkichini tanlaydi, taxmin qilinmaydi | Qabul qilingan |
| [030](ADR-030-follow-up-and-clarify.md) | Davom savollari (oldingi savol, vosita va parametrlar — raqamsiz) va noaniq savolda bitta aniqlashtiruvchi savol | Qabul qilingan |
| [031](ADR-031-conversation-report.md) | Suhbatdan Word hisobot: har savol bitta bo‘lim, jadval va grafik saqlangan run dan, model chaqirilmaydi | Qabul qilingan |
| [032](ADR-032-open-sources-full-text.md) | Ochiq PDF ni o‘qish va yangi manbalar (DOAJ, OpenAIRE, HAL, World Bank OKR, OpenAlex: O‘zbekiston, ZiyoNET); yopiq bazalar scraping qilinmaydi | Qabul qilingan |
| [033](ADR-033-published-documents-and-comparison.md) | Nashr qilingan ishdagi aloqa ma’lumoti hujjatni maxfiy qilmaydi; chat XVF ma’lumotini oladi va davlatlarni solishtiradi; qiymat savoliga dastur o‘zi javob beradi; so‘rov kutayotganda baza ulanishini band qilmaydi | Qabul qilingan |
| [034](ADR-034-chat-shell.md) | Suhbat asosidagi yagona interfeys: bitta yon panel, «Vositalar», bir xil vosita sahifalari, yig‘iladigan qadamlar | Qabul qilingan |
| [035](ADR-035-supply-and-demand.md) | Talab va taklif masalasini dastur o‘zi aniq hisoblaydi, model chaqirilmaydi; formula bo‘lmasa so‘raydi | Qabul qilingan |
| [036](ADR-036-document-answers.md) | Hujjat javobida bet raqami va hujjatning asl matni; gap faqat aniq mos kelsa bo‘yaladi; umumiy savol xulosa bo‘limlaridan javob oladi | Qabul qilingan |
| [037](ADR-037-shared-library.md) | Umumiy kutubxona: admin o‘z hujjatini hammaga ochadi, maxfiy hujjat ochilmaydi; darslikdagi «maxfiylik» so‘zi uni maxfiy qilmaydi | Qabul qilingan |
| [038](ADR-038-author-search.md) | Muallif bo‘yicha qidiruv: ismni dastur taniydi, mualliflar ro‘yxatini solishtiradi va javobni o‘zi yozadi; topilgan ro‘yxatdagi yillarni ham dastur aytadi | Qabul qilingan |
| [039](ADR-039-uzbek-journals.md) | O‘zbekiston iqtisodiyot jurnallari: maqolalar ro‘yxati OAI-PMH orqali o‘z bazamizga yig‘iladi va o‘sha yerda qidiriladi | Qabul qilingan |
| [040](ADR-040-deep-research-evidence.md) | Chuqur tadqiqot: faqat mavzuni tilga olgan ishlar manba bo‘ladi; hudud so‘ralsa, SIAT ko‘rsatkichlarini dastur jadval qiladi; hudud haqida manba kam bo‘lsa, boshida aytiladi | Qabul qilingan |
| [041](ADR-041-practice-problems.md) | Amaliy mashg‘ulot masalalari: hisob va birliklarni dastur tekshiradi va yechadi; tannarx, rentabellik, zararsizlik, talab elastikligi, foyda solig‘i, aylanma mablag‘lar — AI ishtirokisiz; raqamlar shartli deb yoziladi | Qabul qilingan |
| [042](ADR-042-uzbek-text-quality.md) | O‘zbekcha matn sifati: lokal model 0,2 temperatura va umumiy uslub qoidasi bilan yozadi; mundarija qidiruvga kirmaydi; halol «topilmadi» javobi ogohlantirilmaydi | Qabul qilingan |
| [043](ADR-043-article-memory.md) | O‘qilgan maqolalar xotirasi: ochiq litsenziyali matnlar doimiy saqlanadi, fonda ko‘payadi va keyingi savollarda ichidan qidiriladi | Qabul qilingan |
| [044](ADR-044-fuller-answers.md) | To‘liqroq va aniqroq javoblar: tuzilma, raqamli parchalar, hujjatda yo‘q narsani cho‘zmaslik | Qabul qilingan |
| [045](ADR-045-claim-source-check.md) | Javobdagi fikr ko‘rsatilgan manbada bormi: ma’nosi bo‘yicha tekshiriladi, adashgan havola to‘g‘ri ishga ko‘chiriladi | Qabul qilingan |
| [046](ADR-046-infocom-journal.md) | infocom.uz dagi «Raqamli iqtisodiyot»: ro‘yxat sonlar sahifasidan yig‘iladi; litsenziya yo‘qligi uchun matni savol paytida o‘qiladi, doimiy saqlanmaydi | Qabul qilingan |
| [047](ADR-047-more-uzbek-journals.md) | Yana 13 ta O‘zbekiston iqtisodiyot jurnali: tanlash tartibi, saytda yozilgan litsenziya; AI ni qaytargan saytlar ulanmaydi, ruxsat so‘raladi | Qabul qilingan |
| [048](ADR-048-collections.md) | Yaxlit to‘plam (jurnal soni, konferensiya) maqolalarga ajratiladi: har bir parcha o‘z muallifi bilan ko‘rsatiladi; muallif noaniq bo‘lsa, taxmin qilinmaydi | Qabul qilingan |
| [049](ADR-049-books-first.md) | Oddiy chat avval yuklangan kitob va hujjatlarga qaraydi: mos kelsa, bet raqami bilan javob; umumiy bilim alohida sarlavhada, manbasiz javob belgilanadi | Qabul qilingan |
| [050](ADR-050-articles-in-plain-chat.md) | Oddiy savolga o‘qilgan maqolalar ham javob beradi: mavzusi yaqin bo‘lsa, havolalar bilan, bazalarga so‘rovsiz | Qabul qilingan |
