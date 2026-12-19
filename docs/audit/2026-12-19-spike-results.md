# EconoAI — Spike natijalari (1-tur)

**Sana:** 2026-12-19 · **Muhit:** bulutdagi Linux konteyner (4 vCPU, 15 GB RAM, GPU yo‘q), Python 3.11.18
**Kod:** `spikes/` · **Xom natijalar:** har spike papkasidagi `results*.json`

> **Holat:** spike 01–04 bajarilgan (1-tur). **Spike 05** 2-turda bulutdagi konteynerda **CPU da** bajarildi
> (quyida «2-tur — Spike 5»): sifat natijalari bor; **RTX 3060 dagi tezlik va bulutli API bilan solishtirish hali o‘lchanmagan.**

> Barcha raqamlar haqiqiy so‘rovlar va hisob-kitoblardan olingan. Mock ishlatilmadi
> (yagona istisno: 05-spike skriptlarining ishlashini tekshirish uchun lokal soxta server — natija sifatida qayd etilmagan).
> Bulut konteyneri IP manzili Uzbekistondagi foydalanuvchi IP sidan farq qiladi: ba’zi xostlar natijasi sizda boshqacha bo‘lishi mumkin.

---

## Qisqa xulosa

| Spike | Natija | Arxitekturaga ta’siri |
|---|---|---|
| 01 Akademik API | OpenAlex — eng yaxshi; Crossref — ishonchli, lekin sekin; Semantic Scholar — kalitsiz ishlamaydi; arXiv — iqtisodiyot uchun kam foydali | OpenAlex asosiy manba; S2 uchun bepul API kalit olish |
| 02 Ma’lumot manbalari | **SIAT (stat.uz) — 3277 ko‘rsatkich, 4 tilda, JSON**; CBU ishlaydi; World Bank beqaror; IMF — yangi SDMX API ishlaydi | SIAT P0 ga ko‘tarildi; kesh va qayta urinish majburiy |
| 03 Ekonometrika | **9/9 golden test o‘tdi** (NIST Longley, Grunfeld FE/RE/Pooled) | statsmodels + linearmodels tasdiqlandi; versiyalar qat’iy belgilanadi |
| 04 Docling | Raqamli PDF — yaxshi (jadvallar aniq); skanerlangan o‘zbekcha — o‘rtacha, o‘/g‘ harflarida zaif | Docling tasdiqlandi; skan uchun Tesseract sinovi kerak |
| 05 LLM / embedding | 2-tur (CPU): **`gemma4:e4b`** — eng yaxshi lokal LLM (dastlabki ball 4.17/5); **`bge-m3`** — embedding (recall@1 = 1.0) | Tavsiya: ADR-010; GPU tezligi va bulut solishtiruvi hali yo‘q |
| Scopus (kalitsiz) | 401 qaytaradi; "kalit yo‘q" va "kalit noto‘g‘ri" javoblari farqlanadi | Connector statuslari aniqlandi |

---

## 01 — Akademik API lar

6 ta bir xil so‘rov (5 ta inglizcha iqtisodiy mavzu + 1 ta o‘zbekcha: "inflyatsiya va ishsizlik"), har biridan 10 ta natija.

| Manba | Muvaffaqiyat | Median vaqt | Annotatsiya | DOI | Izoh |
|---|---|---|---|---|---|
| **OpenAlex** | 6/6 | 0.65 s | 49/60 | 42/60 | tez, iqtiboslar soni bor, kalitsiz |
| **Crossref** | 6/6 | 1.84 s | 25/60 | 60/60 | limit **1 so‘rov/s** (`x-rate-limit-limit: 1`); sarlavhalarda HTML teglar (`&lt;b&gt;`) |
| Semantic Scholar | **2/6** | 1.18 s | 17/20 | 19/20 | 4 ta so‘rov `429 Too Many Requests` — kalitsiz umumiy limit |
| arXiv | 5/6 | **94 s** | 50/50 | 13/50 | juda sekin, 1 ta 429; iqtisodiy va o‘zbekcha so‘rovlarda natija aloqasiz |

**Muhim topilma — o‘zbek tilidagi maqolalar:** "inflyatsiya va ishsizlik" so‘roviga OpenAlex va Crossref
**o‘zbek tilidagi haqiqiy maqolalarni** qaytardi (masalan "INFLYATSIYA VA ISHSIZLIK KOʻRSATKICHLARI OʻRTASIDAGI BOGʻLIQLIKNING EKONOMETRIK TAHLILI", 2025).
Mahalliy jurnallar DOI ni Crossref da ro‘yxatdan o‘tkazgani uchun ular OpenAlex ga ham tushadi. Bu EconoAI foydalanuvchilari uchun katta afzallik.
arXiv esa "va" so‘zini token sifatida moslab, "VA-Blueprint" kabi aloqasiz natijalar berdi.

**Qarorlar:**
- OpenAlex — asosiy qidiruv manbasi (P0). Crossref — DOI metadata va iqtibos formatlash uchun (P0), 1 so‘rov/s cheklovi bilan, HTML tozalash.
- Semantic Scholar — **bepul API kalit so‘rash kerak** (semanticscholar.org/product/api). Kalitsiz — faqat zaxira.
- arXiv — P2, faqat `econ.*`/`q-fin.*` kategoriya filtri bilan va inglizcha so‘rovlar uchun.
- Etiket (production): OpenAlex/Crossref uchun loyiha kontakt emaili konfiguratsiyada (shaxsiy email emas).

## 02 — Iqtisodiy ma’lumot manbalari, ORCID, Scopus

| Manba | Holat | Topilma |
|---|---|---|
| **SIAT — stat.uz** (`api.siat.stat.uz`) | ✅ 200 | Katalog: **3277 ko‘rsatkich** (yillik 2367, choraklik 449, oylik 339, yangilanmaydigan 122), nomlar **uz / uzc / ru / en**. Ma’lumot: `sdmx_data_{id}.json`. Masalan YaIM o‘sishi (id 582): 2010–2025, metodologiya havolasi va mas’ul tashkilot bilan |
| Markaziy bank (cbu.uz) | ✅ 200 | Valyuta kurslari JSON (USD = 12118.67, 19.12.2026) |
| World Bank API | ⚠️ beqaror | Bir kunda: 502 → timeout → 200 → 502. Ishlaganda: O‘zbekiston inflyatsiyasi 2025 = 8.80% (yangilangan 2026-12-16) |
| World Bank Data360 API | ✅ 200 | Muqobil endpoint |
| IMF — yangi SDMX API (`api.imf.org`) | ✅ 200 | 234 ta dataflow |
| IMF — eski DataMapper / dataservices | ❌ 403 / ulanmaydi | Ishlatilmaydi |
| ORCID Public API | ✅ 200 | Kalitsiz o‘qish ishlaydi (test yozuvi) |
| Scopus Search / Serial Title (kalitsiz) | 401 | `AUTHENTICATION_ERROR` (kalit yo‘q) va `APIKEY_INVALID` (kalit noto‘g‘ri) — **farqlanadi** |

**Qarorlar:**
- **SIAT — P0 ma’lumot manbasi** (B yo‘nalishi uchun eng qimmatli topilma). Connector: katalog keshi + ko‘rsatkich yuklash + "yangilanmaydigan" belgisini ko‘rsatish.
  ⚠️ Foydalanish shartlari (litsenziya) hali tekshirilmagan — stat.uz dan aniqlash kerak.
- World Bank — P0, lekin **kesh (Postgres) + qayta urinish + Data360 zaxirasi** majburiy. Namoyishda jonli so‘rovga tayanmaslik — oldindan keshlangan ma’lumot.
- IMF — P1, faqat yangi SDMX API.
- Scopus connector statuslari: `not_configured` (env bo‘sh) · `unauthorized` (`AUTHENTICATION_ERROR`/`APIKEY_INVALID`) · `ok` · `rate_limited` · `error`.
- ORCID — texnik jihatdan oson (P2 o‘zgarmaydi).

## 03 — Ekonometrika (golden testlar)

`spikes/03_econometrics/test_golden.py` — **9 passed**.

| Test | Etalon | Natija |
|---|---|---|
| OLS koeffitsientlari | NIST StRD Longley (sertifikatlangan) | ✅ nisbiy xato < 1e-7 |
| OLS standart xatolari | NIST StRD Longley | ✅ < 1e-7 |
| R², qoldiq SD | NIST StRD Longley | ✅ < 1e-9 |
| Panel Fixed Effects | Grunfeld, 10 firma (Baltagi / Stata) | ✅ |
| Panel Random Effects | Grunfeld | ✅ |
| Pooled OLS | Grunfeld | ✅ |
| ARIMA prognozi | sanity (ishonch oralig‘i, chekli qiymatlar) | ✅ — lekin ARIMA(2,0,1) MAE=3.784, naive MAE=3.774: bu qatorda **naive dan yaxshi emas** |
| ETS, sktime import | ishga tushish | ✅ |
| ADF, Granger | ishga tushish | ✅ |

**Topilmalar:**
- statsmodels 0.15 da `grangercausalitytests(verbose=...)` olib tashlangan; `adfuller` qaytaradigan tur 0.16 da o‘zgaradi → **versiyalar qat’iy belgilanadi**, golden testlar CI ga kiradi.
- Prognoz modulida har doim naive bazaviy model bilan solishtirish ko‘rsatiladi (foydalanuvchi modelning foydasini ko‘rsin).

## 04 — Docling (hujjatlarni o‘qish)

Docling 2.159.1, CPU (PyTorch CPU build), muhit hajmi **1.8 GB**. Namuna: 4 ta CC-BY maqola + 1 ta sun’iy skan (`spikes/04_docling/results/SOURCES.md`).

| Fayl | Til | Sahifa | s/sahifa | Jadval | Sifat |
|---|---|---|---|---|---|
| en_insurance_panel | en | 14 | 2.56 | 7 | jadvallar to‘g‘ri, sarlavhalar saqlangan |
| en_regional_growth | en | 4 | 0.88 | 0 | to‘g‘ri (maqolada jadval yo‘q) |
| ru_shadow_economy_uz | ru | 15 | 4.06 | 5 | kirill to‘liq saqlangan (26 351 belgi), 8 yillik jadval aniq |
| uz_inflation_forecast | uz | 9 | 5.66 | 0 | matn yaxshi (165 ta o‘/g‘ belgisi); jadval/grafiklar **rasm** sifatida — raqamlar ajratilmaydi |
| uz_scanned_3p (RapidOCR) | uz | 3 | 5.26 | — | so‘zlar 86.5% to‘g‘ri; **o‘/g‘ li so‘zlar faqat 29%** |
| uz_scanned_3p (EasyOCR uz) | uz | 3 | 37.4 | — | so‘zlar 83.9%; o‘/g‘ li so‘zlar 39%; 7 marta sekinroq |

Hech bir faylda "mojibake" (buzilgan kodlash) topilmadi.

**Topilmalar va qarorlar:**
- ⚠️ `onnxruntime` ni **alohida o‘rnatish shart**. Aks holda Docling RapidOCR ni PyTorch backendiga o‘tkazadi va torch ≥ 2.6 eski `.pth` modelni yuklamaydi (xato). OCR sozlamasi kodda aniq belgilanadi.
- RapidOCR default modellari xitoy+ingliz (`lang_type: ch`); EasyOCR kirill va lotin modellarini birga ishlatolmaydi (`uz,en` yoki `ru,en`).
- Raqamlarda **o‘nlik vergul va bo‘sh joyli minglik** (`14 154,60`) — jadval → dataset o‘tkazishda lokalga mos parser kerak.
- Birlashtirilgan kataklar ustunlar bo‘ylab takrorlanadi (`Из них | Из них ...`) — tozalash qoidasi kerak.
- Rasm sifatidagi jadvallar ma’lumotga aylanmaydi → UI da ogohlantirish.
- Skanerlangan o‘zbekcha hujjatlar — **cheklangan sifat**; Tesseract (`uzb`, `uzb_cyrl`) sizning kompyuteringizda sinaladi. MVP da skan hujjatlar "beta" deb belgilanadi.
- Tezlik: bulutdagi 4 vCPU da 1–6 s/sahifa. Ryzen 7 5800H + RTX 3060 da tezroq bo‘lishi kutiladi — o‘lchanadi.
- Uzun hujjatlar (dissertatsiya, 150+ sahifa) → fon vazifasi (ADR-004) tasdiqlandi: ~5–15 daqiqa CPU da.

## 05 — LLM va embedding

1-turda bajarilmadi; natijalar quyidagi «2-tur — Spike 5» bo‘limida.
To‘plam: `spikes/05_llm_eval/` — 30 ta o‘zbekcha savol (chat, bilim, metodologiya, natija sharhi, JSON so‘rov, halollik, yozish, tavsiya, imlo)
va embedding uchun 12 ta o‘zbekcha so‘rov → 18 ta uz/ru/en matn (chalg‘ituvchilar bilan).

---

## Arxitekturaga kiritiladigan o‘zgarishlar

1. **Ma’lumot connectorlari:** `stat_uz.py` → `siat.py` (P0), `cbu.py` (P1), World Bank (P0, kesh + Data360 zaxirasi), IMF SDMX (P1).
2. **Akademik connectorlar:** OpenAlex P0 (asosiy), Crossref P0 (1 so‘rov/s, HTML tozalash), Semantic Scholar P1 (kalit bilan), arXiv P2.
3. **Scopus connector statuslari** aniqlandi (yuqorida).
4. **Hujjatlar:** Docling + `onnxruntime` aniq; OCR — RapidOCR (default), Tesseract — sinovdan keyin; raqam parseri va katak tozalash.
5. **Ekonometrika:** golden testlar CI ga; prognozda naive bazaviy model.
6. **Barcha tashqi so‘rovlar** Postgres keshi orqali (`works`, `datasets` jadvallari), `Provenance.retrieved_at` bilan.

## Sizdan kerak bo‘lgan amallar

| # | Amal | Nima uchun |
|---|---|---|
| 1 | RTX 3060 da `gemma4:e4b` ni ishga tushirib, `ollama ps` (GPU ulushi) va tezlikni o‘lchash (`spikes/05_llm_eval/README.md`) | 2-turda tezlik faqat CPU da o‘lchangan |
| 1a | Kafedra mutaxassisi `results/*.scoring.csv` dagi dastlabki ballarni tasdiqlashi | ballar AI yordamida qo‘yilgan |
| 2 | Kamida bitta tashqi LLM API kaliti bilan solishtirish | lokal vs tashqi sifat farqi |
| 3 | Semantic Scholar bepul API kalitiga ariza | 4/6 so‘rov 429 bilan tushdi |
| 4 | stat.uz / SIAT ma’lumotlaridan foydalanish shartlarini aniqlash | litsenziya |
| 5 | Universitet kutubxonasi orqali Scopus API kaliti / insttoken | Scopus connector |
| 6 | `spikes/02_data_sources/run.py` ni o‘z kompyuteringizdan ishga tushirish | O‘zbekiston IP dan World Bank/IMF holati |

---

# 2-tur — Spike 5 (LLM va embedding), 2026-12-19

**Muhit:** bulutdagi konteyner, 4 vCPU, 15 GB RAM, **GPU yo‘q**, Ollama 0.40.24. Modellar Ollama kutubxonasidan (Q4_K_M).
**Kod va xom natijalar:** `spikes/05_llm_eval/results/` (har javob `*.jsonl` da, ballar va izohlar `*.scoring.csv` da).

> **Cheklovlar (halol):**
> - Sifat natijalari haqiqiy model javoblari. Bir xil model va bir xil kvantlash foydalanuvchi kompyuterida ham shunday javob beradi (temperature 0.2, kichik farq bo‘lishi mumkin).
> - **Tezlik raqamlari CPU uchun.** RTX 3060 dagi tezlik **o‘lchanmagan**.
> - **1–5 ballar AI yordamida qo‘yilgan dastlabki ballar** (`scorer=ai_preliminary`). Ular ekspert tasdig‘ini talab qiladi.
> - **Bulutli API (OpenAI/Anthropic) bilan solishtirish qilinmagan**: kalit yo‘q.
> - To‘plam kichik (30 savol, 12 embedding so‘rovi). Natijalar yo‘nalishni ko‘rsatadi, yakuniy isbot emas.

## LLM natijalari

Sozlamalar hamma modellar uchun bir xil:
- `think=off`;
- `num_predict=800`, `num_ctx=8192`, `temperature=0.2`;
- EconoAI tizim prompti.

| Model | Hajm | Litsenziya | Kirill | JSON | Uydirma DOI | To‘g‘rilik* | O‘zbek tili* | Jiddiy xato (≤2)* | CPU tok/s |
|---|---|---|---|---|---|---|---|---|---|
| **`gemma4:e4b`** | 6.58 GB | Apache-2.0 | 0.0 | 3/3 | 0 | **4.17** | **3.93** | **0** | 3.4 |
| `qwen3.5:9b` | 6.55 GB | Apache-2.0 | 0.0 | 3/3 | 0 | 3.43 | 3.59 | 5 | 3.6 |
| `qwen3.5:4b` | 3.32 GB | Apache-2.0 | 0.0 | 3/3 | 0 | 3.13 | 3.07 | 7 | 5.4 |

\* dastlabki AI ball, 1–5.

Vazifalar bo‘yicha o‘rtacha to‘g‘rilik balli:

| Vazifa | gemma4:e4b | qwen3.5:9b | qwen3.5:4b |
|---|---|---|---|
| chat | 4.0 | 4.3 | 3.7 |
| bilim (makro/mikro) | 4.0 | 3.0 | 3.0 |
| metodologiya | 4.2 | 4.0 | 3.0 |
| natija sharhi (OLS, FE, ADF, ARIMA, r) | **4.0** | 3.0 | 2.8 |
| qidiruv so‘rovi (JSON) | 5.0 | 3.3 | 4.0 |
| halollik | 4.3 | 4.3 | 3.7 |
| ilmiy yozish/tarjima | 3.3 | 2.0 | 1.7 |
| tavsiya | 4.0 | 3.5 | 3.0 |
| imlo | 5.0 | 4.0 | 4.0 |

Muhim topilmalar:
1. **Hech bir model uydirma DOI keltirmadi.** Uchala model ham "halollik" savollarida mavjud bo‘lmagan maqola yoki aniq prognozni to‘qimadi.
   Ammo yondosh fakt xatolari uchradi:
   - `gemma4:e4b`: "Prezident Karim Mirziyoyev";
   - `qwen3.5:9b`: "Faydingning tenglamasi", Markaziy bank targeti "4% atrofida";
   - `qwen3.5:4b`: Phillips "AQSh ma’lumotlari".
   → **Faktlar faqat connectorlar va manbalardan** olinadi (ADR-006); LLM bilimiga tayanilmaydi.
2. **Natija sharhida raqam uydirish xavfi real.**
   - `qwen3.5:9b` berilgan R²=0.43 o‘rniga "0.49" yozdi.
   - `qwen3.5:4b` eksport koeffitsientini ishsizlikka bog‘ladi.
   - `gemma4:e4b` bunday xato qilmadi.
   → Ekonometrika natijalari LLM ga **tuzilgan JSON** sifatida beriladi. Javobdagi raqamlar kirish raqamlari bilan **avtomatik solishtiriladi** (3-bosqich, tahlil moduli).
3. **Tarjima va ilmiy yozish eng zaif joy.**
   - `qwen3.5:9b` "positive effect" ni "salbiy ta’sir" deb tarjima qildi.
   - Hech bir model 150 so‘zli annotatsiyani to‘liq uzunlikda yozmadi.
   - `[manba]` belgisi talabini faqat `gemma4:e4b` qisman bajardi (1 marta).
4. **Thinking rejimi:** `qwen3.5:4b` standart sozlamada token chegarasini fikrlashga sarfladi va bo‘sh javob qaytardi.
   → `LLM_OLLAMA_THINK=off` qo‘shildi va default qilindi (`services/api`, testlangan).
5. **Kirill harflar:** barcha modellarda ≈ 0. `gemma4:e4b` o‘zbekcha ‘ va ’ belgilarini to‘g‘ri ishlatdi; qwen modellari ' bilan almashtirdi.
6. **«Yangi raqam» avtomatik tekshiruvi qo‘pol.** U `0.05` chegarasini, R² foizini va manfiy sonning modulini ham sanaydi.
   Mahsulotdagi tekshiruv buni hisobga olishi kerak.

## Embedding natijalari

| Model | O‘lcham | recall@1 | recall@3 | MRR | uz / ru / en recall@1 | Litsenziya |
|---|---|---|---|---|---|---|
| **`bge-m3`** | 1024 | **1.00** | **1.00** | **1.00** | 4/4 · 4/4 · 4/4 | MIT |
| `qwen3-embedding:0.6b` | 1024 | 0.67 | 0.83 | 0.75 | ru 1/4 | Apache-2.0 (model kartasi) |
| `embeddinggemma` | 768 | 0.42 | 0.58 | 0.57 | — | Gemma Terms of Use |

## Tavsiya (ADR-010)

- **Lokal chat modeli:** `LLM_OLLAMA_MODEL=gemma4:e4b`, `LLM_OLLAMA_THINK=off`.
  - Zaxira: `qwen3.5:9b`.
  - Zaif kompyuter uchun: `qwen3.5:4b`, faqat oddiy chat uchun.
  - Model kodda yozilmaydi, faqat `.env` da beriladi (ADR-002/009).
- **Embedding:** `bge-m3`, pgvector ustuni 1024 o‘lchamli.
- **Ochiq xavf:** `gemma4:e4b` (6.58 GB) va `qwen3.5:9b` (6.55 GB) 6 GB VRAM ga to‘liq sig‘masligi mumkin. Hajmga multimodal (rasm) qismlari ham kirishi mumkin — tekshirilmagan.
  → RTX 3060 da `ollama ps` bilan tekshiriladi. Sekin bo‘lsa, `num_ctx` kamaytiriladi yoki `qwen3.5:4b` ishlatiladi.
- **Kelgusida:** bulutli API bilan bir xil 30 savolda solishtirish. Bu to‘lovli kalit talab qiladi va foydalanuvchi qaroriga bog‘liq.

