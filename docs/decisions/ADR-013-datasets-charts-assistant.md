# ADR-013: Ma’lumotlar to‘plami, World Bank, tahlil natijalari va grafiklar (3-bosqich)

**Holat:** Qabul qilingan (3-bosqich).

**Kontekst:**
- ADR-012 hisob dvigatelini belgiladi. Endi foydalanuvchi ma’lumotni yuklashi, World Bank’dan olishi,
  vositani ishga tushirishi va natija hamda grafikni ko‘rishi kerak.
- Qoida 6: mock va haqiqiy natija aralashmaydi. Qoida 10: raqamlar faqat hisobdan olinadi.
- Spike 02: World Bank v2 API beqaror, ma’lumot endpointi 502 qaytaradi.

## Qaror

1. **Ma’lumotlar to‘plami (`datasets`)**
   - Original fayl va tozalangan CSV `STORAGE_DIR/datasets` ichida saqlanadi.
   - Ustun turlari, tozalash hisoboti va provenance Postgres’da saqlanadi.
   - To‘plam o‘zgarmaydi: tahrirlangan versiya kerak bo‘lsa, yangi to‘plam yaratiladi. Shuning uchun natija qayta takrorlanadi.
   - Tozalashning har bir qadami (o‘nlik ajratkich, `%`, bo‘sh qator va ustunlar, NA tokenlar) hisobotda yoziladi.
     Hech narsa jimgina o‘zgartirilmaydi.
   - Shaxsiy ma’lumot aniqlansa (JSHSHIR, telefon va h.k.), to‘plam `confidential` deb belgilanadi va bu belgi olib tashlanmaydi.
     AI sharhi faqat lokal modelda bajariladi.

2. **World Bank (WDI)**
   - Avval v2 API (qayta urinishlar bilan), muvaffaqiyatsiz bo‘lsa Data360 API (`data360api.worldbank.org`).
   - Javob Postgres keshida saqlanadi (`connector_cache`, TTL `WORLDBANK_CACHE_TTL_HOURS`, standart 168 soat).
   - Provenance’ga quyidagilar yoziladi:
     - endpoint;
     - so‘rov URL’lari;
     - olingan vaqt;
     - `CC BY 4.0`;
     - `cached`;
     - `is_sample: false`.
   - Kalit talab qilinmaydi. Scraping ishlatilmaydi.
   - SIAT (stat.uz) foydalanish shartlari tekshirilmagan, shuning uchun hozircha qo‘shilmagan.

3. **Tahlil natijasi (`analysis_runs`)**
   - Har bir ishga tushirishda vosita nomi, to‘liq parametrlar (standart qiymatlar bilan to‘ldirilgan) va
     to‘liq `AnalysisResult` JSON saqlanadi.
   - Xato bilan tugagan qo‘lda ishga tushirish saqlanmaydi: foydalanuvchiga 422 va o‘zbekcha sabab qaytariladi.
   - `origin` ustuni `manual` yoki `assistant` qiymatini oladi. Yordamchi ham aynan shu `runs.execute` funksiyasini chaqiradi.

4. **Grafiklar: server tomonida, matplotlib → SVG**
   - Plotly yoki brauzerdagi grafik kutubxonasi ishlatilmaydi.
   - Sabab: xuddi shu grafik 4-bosqich hisobotiga (DOCX) ham kiradi. Bitta renderer bo‘lgani uchun UI va hisobotda bir xil rasm chiqadi.
   - Yangi frontend dependency kerak emas.
   - Grafik faqat saqlangan natijadan chiziladi. Istisno — scatter: unda nuqtalar to‘plamdan olinadi, chiziq esa saqlangan koeffitsientlardan.
   - Grafik turlari:
     - prognoz: tarix, prognoz va ishonch oralig‘i;
     - OLS bitta regressor bilan: scatter va OLS chizig‘i;
     - OLS bir nechta regressor bilan va panel: koeffitsientlar va 95% oraliq, FE/RE/pooled yonma-yon;
     - korrelyatsiya: diverging issiqlik xaritasi.
   - Tavsifiy statistika uchun grafik yo‘q (404).
   - Ranglar: tekshirilgan kategoriyali slotlar 1–3 va ko‘k↔kulrang↔qizil diverging shkala.
     Seriya faqat rang bilan emas, legenda va yorliqlar bilan ham ajratiladi. Jadval ko‘rinishi UI’da mavjud.
   - Xavfsizlik:
     - `svg.fonttype=none`, shuning uchun matn matnligicha qoladi;
     - matplotlib matnni escape qiladi;
     - javob `Content-Security-Policy: default-src 'none'` bilan qaytariladi.
   - SVG deterministik: sana metadata’si yo‘q, `svg.hashsalt` belgilangan.

5. **Panel: RE imkonsiz bo‘lsa**
   - Obyektlar soni regressorlar soni + 2 dan kam bo‘lsa, `compare` rejimida RE va Hausman testi o‘tkazib yuboriladi va bu haqda o‘zbekcha izoh beriladi.
   - Faqat `re` so‘ralgan bo‘lsa, o‘zbekcha xato qaytariladi.

6. **AI tahlil yordamchisi (o‘z tool router’imiz; LangGraph emas — ADR-005: bu bitta qadamli marshrut)**
   - **Reja.** LLM faqat JSON qaytaradi: `{"tool", "params"}`.
     - Reja vositalar registri (Pydantic) va to‘plam ustunlari bo‘yicha tekshiriladi.
     - Ustun nomida kichik xato bo‘lsa (masalan `inflatsiya` → `inflyatsiya`), yagona yaqin moslik avtomatik tuzatiladi va foydalanuvchiga ko‘rsatiladi.
     - Boshqa xato bo‘lsa, LLM'ga bitta tuzatish imkoniyati beriladi.
     - Reja ichida yozilgan har qanday "natija" e’tiborga olinmaydi.
   - **Hisob.** `runs.execute` (statsmodels/linearmodels) ishlaydi, natija `origin=assistant` bilan saqlanadi.
     Qo‘lda ishga tushirish bilan bir xil natija chiqadi, bu test bilan isbotlangan.
   - **Sharh.** LLM'ga natija JSON ko‘rinishida beriladi (6 ta muhim raqam, jadvalda ≤ 40 qator).
     Prompt raqam hisoblashni yoki o‘ylab topishni taqiqlaydi.
   - **Raqam tekshiruvi (`app/analysis/numbers.py`).** Sharhdagi har bir raqam natijadagi raqamlar bilan solishtiriladi:
     - matnda ko‘rsatilgan yaxlitlash darajasida;
     - foiz ko‘rinishida ham (×100);
     - savol, parametrlar, ustun nomlari va natija matnidagi raqamlar bilan;
     - 0–10 butun sonlar va 0.01/0.05/0.1 darajalari bilan.
     Mos kelmagan raqamlar `unverified` deb belgilanadi: SSE `done` hodisasida yuboriladi, `interpretation_meta.check` ga yoziladi va UI’da ogohlantirish sifatida chiqadi.
     Cheklov: ishora tekshirilmaydi, chunki solishtirish absolyut qiymat bo‘yicha.
   - **Maxfiylik.** Quyidagi holatlarda reja ham, sharh ham faqat lokal modelda bajariladi:
     - to‘plam `confidential`;
     - savolda shaxsiy ma’lumot aniqlangan.
     Bulut API ga hech narsa yuborilmaydi, bu test bilan isbotlangan.
   - **LLM bo‘lmasa** vositalar ishlayveradi:
     - `/runs` orqali qo‘lda;
     - `/ask` da vositani aniq ko‘rsatish orqali. Bu holda natija saqlanadi, faqat sharh bo‘lmaydi.
   - **Bir martalik qo‘lda sinov (2026-12-19, CPU).** CI'da emas, faqat lokal ishga tushirilgan:
     - `gemma4:e4b` ikkala savolni to‘g‘ri rejaladi (ikkinchisida ustun nomi tuzatildi). Prognoz sharhidagi 20 ta raqamning hammasi tasdiqlandi (~105 s).
     - `qwen2.5:0.5b` (CI modeli) bitta savolni rejaladi, ikkinchisida JSON qaytara olmadi. Uning sharhida o‘ylab topilgan `100000` qiymatlari bor edi va ular `unverified` deb belgilandi.

## API
- `POST /api/datasets?filename=...` — fayl yuklash (raw body).
- `POST /api/datasets/worldbank` — World Bank’dan import.
- `GET|PATCH|DELETE /api/datasets/{id}`.
- `GET /api/analysis/tools` — vositalar ro‘yxati, parametrlar JSON Schema’si bilan.
- `POST /api/analysis/runs`.
- `GET /api/analysis/runs?dataset_id=`.
- `GET|DELETE /api/analysis/runs/{id}`.
- `GET /api/analysis/runs/{id}/chart.svg`.
- `POST /api/analysis/ask` (SSE: `meta`, `plan`, `result`, `start`, `delta`, `done`/`error`).
- `POST /api/analysis/runs/{id}/interpret` (SSE).

## Oqibatlar
- Grafik interaktiv emas (hover yo‘q). Aniq qiymatlar natija jadvalida ko‘rsatiladi.
  Interaktivlik kerak bo‘lsa, keyinroq alohida ADR yoziladi.
- World Bank testlari Data360’dan yozib olingan haqiqiy javobda ishlaydi.
  Muvaffaqiyatli v2 javobini yozib olishning iloji bo‘lmadi, chunki v2 doim 502 qaytardi.
  v2 testidagi payload hujjatlangan sxemadan yozilgan va bu `tests/fixtures/datasources/README.md` da ko‘rsatilgan.
