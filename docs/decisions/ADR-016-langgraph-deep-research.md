# ADR-016: Deep Research — LangGraph grafi, fon vazifasi va `research_runs` jadvali (S5-4)

**Holat:** Qabul qilingan (5-bosqich, S5-4).

**Kontekst:**
- ADR-005 LangGraph’ni faqat ko‘p bosqichli research workflow uchun, faqat `research/` ichida ishlatishga ruxsat bergan.
- «Chuqur tadqiqot» (Deep Research) talabi: savolni kichik savollarga bo‘lish → har biri bo‘yicha ilmiy qidiruv →
  bo‘limlarni yozish → iqtiboslar va raqamlarni tekshirish → kerak bo‘lsa qayta yozish → kirish va xulosa.
  Bu sikl va holatga ega workflow: oddiy chat siklidan murakkabroq.
- Lokal CPU modeli sekin: butun jarayon bir necha daqiqa davom etishi mumkin, shuning uchun HTTP so‘rovi ichida emas,
  fon vazifasida bajarilishi kerak (ADR-004 navbati).
- Qoida 10 (raqamlar faqat manbadan), qoida 11 (har bir da’vo manbaga bog‘langan), qoida 6 (mock faqat `tests/` da).

## Qaror

1. **Kutubxona: `langgraph` 1.3.5**
   - Litsenziya: MIT. Faol yuritiladi (LangChain Inc.).
   - Yangi tranzitiv paketlar va litsenziyalari:
     - MIT: `langchain-core`, `langgraph-checkpoint`, `langgraph-prebuilt`, `langgraph-sdk`, `langsmith`, `langchain-protocol`;
     - BSD-3-Clause: `jsonpatch`, `jsonpointer`, `zstandard`, `uuid-utils`; BSD-2-Clause: `xxhash`;
     - Apache-2.0: `tenacity`, `requests-toolbelt`, `distro`; Apache-2.0 OR MIT: `ormsgpack`, `sniffio`;
     - `meteorjson`: MPL-2.0 AND (Apache-2.0 OR MIT). MPL-2.0 fayl darajasidagi copyleft — paket o‘zgartirilmasdan
       ishlatiladi, shuning uchun bizning kodimizga majburiyat yuklamaydi.
   - Ishlatiladigan qismi: faqat `StateGraph` (tugunlar, shartli o‘tish). Checkpointer, LangGraph Platform/SDK serveri
     va LangSmith ishlatilmaydi.
   - **LangSmith tracing o‘chiq.** `LANGSMITH_*` / `LANGCHAIN_*` o‘zgaruvchilari `.env.example` va compose’da yo‘q.
     Bundan tashqari, graf `tracing_context(enabled=False)` ichida ishga tushiriladi: o‘zgaruvchi tasodifan qo‘yilsa ham
     savol va manbalar tashqi xizmatga yuborilmaydi. Buni test tekshiradi.
   - LangGraph faqat `services/api/app/research/deep/` ichida import qilinadi.
   - Muqobil: oddiy ketma-ket funksiyalar. Revise sikli va tugundan keyingi progress yozuvi bilan graf o‘qilishi osonroq,
     ADR-005 ham aynan shu ish uchun LangGraph’ni tanlagan. `open_deep_research` kodi ko‘chirilmadi: u tashqi veb-qidiruv
     va bulut modellariga mo‘ljallangan; bizda faqat ilmiy connectorlar va lokal model.

2. **Graf (`app/research/deep/graph.py`)**
   - `plan` — LLM savolni 2–4 kichik savolga bo‘ladi (JSON: o‘zbekcha savol + inglizcha qidiruv matni). Pydantic bilan
     tekshiriladi, xato bo‘lsa bitta tuzatish so‘rovi yuboriladi, yana xato bo‘lsa — jarayon o‘zbekcha xabar bilan to‘xtaydi.
   - `search` — har bir kichik savol uchun `run_search` (barcha yoqilgan connectorlar, Postgres kesh). Faqat annotatsiyasi
     bor ishlar olinadi, kichik savollar orasida DOI yoki sarlavha+yil bo‘yicha takrorlar olib tashlanadi, har bir savolga
     eng ko‘pi 5 ta ish; umumiy raqamlash [1..n].
   - `write` — har bir kichik savol uchun bo‘lim (faqat o‘sha savolga berilgan manbalar raqamlari bilan).
   - `synthesize` — kirish va xulosa (ular ham manbaga ishora qilishi shart).
   - `check` — har bir qism `check_review` bilan tekshiriladi va qism uchun berilmagan manbaga ishora ham xato hisoblanadi.
     Raqamlar savol, kichik savollar va manbalar metama’lumoti/annotatsiyasi bilan solishtiriladi.
     Faqat iqtibos belgilaridan iborat qator («[1]\n[2]…», model o‘zicha tuzgan ro‘yxat) hech narsani iqtibos
     qilmaydi: `clean_text` uni olib tashlaydi, `check_review` esa uni hisobga olmaydi (`citation_only_lines`).
     Sabab — haqiqiy model natijasi: bunday qator matnda ishlatilmagan manbani «keltirilgan» qilib ko‘rsatgan
     (`docs/audit/logs/2026-12-23-deep-citation-only-lines/`).
   - `revise` — faqat tekshiruvdan o‘tmagan qismlar aniq kamchiliklar ro‘yxati bilan qayta yoziladi, eng ko‘pi 2 marta.
     Qayta yozilgan matnda kamchilik ko‘paysa, oldingi variant qoladi.
   - `assemble` — natija JSON. Tekshiruvdan o‘tmagan qism `ok: false` bilan qoladi: «tasdiqlangan» deb ko‘rsatilmaydi.
   - Limitlar kichik (lokal model sekin): ≤4 kichik savol, ≤5 manba/savol, ≤2 revise.

3. **Fon vazifasi va jadval**
   - `research_runs` (migratsiya `0008`): savol, holat (`queued|running|done|failed`), `progress` JSONB (joriy tugun,
     kichik savollar, hisoblagichlar), `result` JSONB, `error`, vaqtlar. Foydalanuvchi o‘chirilsa — kaskad.
   - Worker vazifa turi `deep_research`: runtime va connectorlarni sozlamalardan quradi, har bir tugundan keyin `progress`
     yozadi, xatoda `failed` holati va o‘zbekcha xabar. Vazifa qayta urinilmaydi (`max_attempts=1`): LLM jarayonini
     takrorlash qimmat, foydalanuvchi yangi so‘rov yuborishi mumkin.
   - API: `POST/GET /api/research/deep`, `GET/DELETE /api/research/deep/{id}` (faqat o‘z yozuvlari). Maxfiy ma’lumotli
     savol 422 bilan rad etiladi, chunki u tashqi ilmiy bazalarga yuboriladi. Bir foydalanuvchida bir vaqtda eng ko‘pi
     2 ta faol (navbatdagi yoki bajarilayotgan) tadqiqot.

4. **Hisobot:** DOCX’da yangi bo‘lim turi `research` (tadqiqot id si). Matn va manbalar saqlangan natijadan olinadi,
   tekshiruv hisobot tuzilayotganda qayta hisoblanadi, manbalar adabiyotlar ro‘yxatiga tanlangan uslubda (APA/GOST) qo‘shiladi.

## Oqibatlar
- Yangi tashqi xizmat yo‘q: qidiruv mavjud connectorlar orqali, LLM mavjud marshrutlash (ADR-009) orqali.
- Lokal modelda 4 ta kichik savolli tadqiqot bir necha daqiqa davom etadi; foydalanuvchi `progress` orqali bosqichni ko‘radi.
- Graf testlari soxta LLM va soxta qidiruv funksiyasi bilan (tarmoqsiz), integratsiya testlari haqiqiy Postgres bilan.
- Haqiqiy lokal model (`gemma4:e4b`, CPU) bilan 2026-12-19 da 2 marta sinaldi: grafik oxirigacha ishlaydi (26–46 daqiqa),
  topilgan kamchiliklar (takroriy sarlavha, token chegarasida uzilgan matn) tuzatildi — natijalar va qolgan cheklovlar
  `docs/audit/2026-12-19-stage5-verification.md` da.
