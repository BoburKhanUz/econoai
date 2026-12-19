# Namoyish senariylari (MVP, 2027-01-17)

Uchta senariy platformaning ikki yo‘nalishini boshidan oxirigacha ko‘rsatadi. Barcha fayllar `demo/` papkasida.
Ma’lumotlar haqiqiy: SIAT (Statistika agentligi, CC BY 4.0). O‘quv PDF lari namoyish uchun yozilgan va shunday
belgilangan (qarang: [demo/README.md](../../demo/README.md)).

**Avtomatik tekshiruv.** Uchala senariy brauzersiz, API orqali bajariladi. Har bir takror yangi vaqtinchalik
foydalanuvchi bilan ishlaydi va oxirida hammasini o‘chiradi:

```bash
python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --render
```

**Tayyorgarlik (namoyishdan oldin):**

1. `docker compose up -d --build --wait`, so‘ng `python3 scripts/smoke_test.py --expect-llm`.
2. `.env` da namoyish modeli tanlangan bo‘lsin (`LLM_OLLAMA_MODEL`) va u yuklab olingan bo‘lsin
   (`docker compose exec ollama ollama pull <model>`).
3. Namoyish foydalanuvchisini yarating:
   `docker compose exec api python -m app.cli create-user --email namoyish@... --name "Namoyish"`.
4. Internet bo‘lsin: OpenAlex, Crossref, Semantic Scholar va arXiv ga ulanish kerak.

---

## 1-senariy. Tadqiqotchi

**Mavzu:** «O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi».

1. **Ilmiy qidiruv** → **So‘rov generatori (AI)** maydoniga mavzuni o‘zbek tilida yozing va
   **So‘rov tuzish** tugmasini bosing. Natija:
   - inglizcha qidiruv matni;
   - Scopus uchun nusxa olinadigan so‘rov. Bu natija emas: Scopus kaliti yo‘q, shuning uchun u
     `not_configured` holatida.
2. Qidiruv maydoniga `money supply inflation` yozing (yoki generator taklifini ishlating). Kamida 10 ta DOI li
   maqola chiqadi. Har birida manba (OpenAlex / Crossref / …), DOI havolasi va olingan vaqt bor.
3. 2–3 ta maqolani **Saqlash** tugmasi bilan kutubxonaga qo‘shing (3-senariy uchun kerak).
4. **Hujjatlar** → **PDF yuklash**:
   - `demo/docs/pul_massasi_inflyatsiya.pdf`;
   - `demo/docs/panel_regressiya.pdf`.

   Ikkalasi «tayyor» bo‘lishini kuting.
5. Savollar bering:
   - «Almashinuv tenglamasi M·V = P·Y nimani ifodalaydi?» — javob 1-hujjatga [n] iqtibos bilan.
   - «Hausman testi nima uchun ishlatiladi?» — javob 2-hujjatga, bo‘lim va sahifa bilan.

**Ko‘rsatiladigan nuqta:** har bir javob manbaga bog‘langan; manbasiz da’vo ko‘rsatilmaydi.

## 2-senariy. Iqtisodchi

**Savol:** hududlarda aholi jon boshiga investitsiyalar va YHM o‘rtasidagi bog‘liqlik.

1. **Ma’lumot tahlili** → **CSV/XLSX yuklash** → `demo/data/hududlar_panel_2010_2025.xlsx`.
   Natija: 224 qator, 14 hudud, 2010–2025 yillar; ustun turlari aniqlangan.
2. **Vosita:** «Panel regressiya (FE/RE)» ni quyidagicha sozlang:

   | Maydon | Qiymat |
   |---|---|
   | y | `ln_YHM` |
   | x | `ln_Investitsiya`, `Mehnat_ulushi` |
   | Obyekt | `Hudud` |
   | Vaqt | `Yil` |
   | Model | «Taqqoslash» |
   | Vaqt effektlari | ✓ (ko‘rsatkichlar joriy narxlarda) |

   **Hisoblash** tugmasini bosing. Natija:
   - pooled, FE va RE koeffitsiyentlari;
   - klasterlangan xatolar;
   - Hausman testi (p < 0,05 bo‘lsa FE afzal).
3. **AI tahlil yordamchisi:** «Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang.»
   - AI panel vositasini tanlaydi va natijani o‘zbek tilida sharhlaydi;
   - sharh ostida raqamlar tekshiruvi ko‘rsatiladi;
   - log-log modelda koeffitsiyent elastiklik deb talqin qilinadi, sabab-oqibat deb emas.
4. `demo/data/respublika_2010_2025.xlsx` ni yuklang. **Prognoz (ARIMA/ETS)** vositasini tanlang:
   - qiymat — `YHM_aholi_boshiga`;
   - vaqt — `Yil`;
   - gorizont — 3.

   Natija: 2026–2028 yillar prognozi, 95% ishonch oralig‘i bilan grafik va model tanlovi izohi.
   Qator qisqa (16 kuzatuv), shuning uchun noaniqlik yuqori va bu natijada yozilgan.

**Ko‘rsatiladigan nuqta:** raqamlarni dastur hisoblaydi (linearmodels/statsmodels); AI faqat sharhlaydi va
uning raqamlari tekshiriladi.

## 3-senariy. Hisobot

1. **Hisobotlar** → **Manbalar kutubxonasi**: 1-senariyda saqlangan maqolalar shu yerda. **Uslub** ni
   o‘zgartiring (APA 7 ↔ GOST) va formatlash o‘zgarishini ko‘rsating.
2. (Ixtiyoriy) 2–4 ta manbani tanlab, **AI adabiyotlar sharhi** → **Sharh yozish**. Iqtiboslar tekshiruvi
   chiqadi. Sharhni **Hisobotga qo‘shish** tugmasi bilan hisobotga o‘tkazing.
   - CPU dagi kuchliroq modelda bu 10–15 daqiqa olishi mumkin; uni oldindan tayyorlab qo‘ying.
3. **DOCX hisobot** blokini to‘ldiring:
   - sarlavha: «Hududlarda investitsiyalar va iqtisodiy o‘sish»;
   - **Matn bo‘limi**: kirish;
   - **Tahlil natijasini qo‘shish**: panel regressiya va prognoz.
4. **DOCX yuklab olish** tugmasini bosing va faylni Word yoki LibreOffice da oching. Unda quyidagilar bor:
   - titul sahifa;
   - raqamlangan jadvallar (koeffitsiyentlar, Hausman, prognoz);
   - prognoz grafigi;
   - ma’lumot manbasi;
   - AI sharhi va uning tekshiruv natijasi;
   - «Foydalanilgan adabiyotlar»: saqlangan maqolalar, linearmodels va statsmodels.

**Ko‘rsatiladigan nuqta:** natijalar to‘g‘ridan-to‘g‘ri ilmiy hisobot formatiga o‘tadi va bibliografiya APA
yoki GOST uslubida tayyor bo‘ladi.

---

## Qabul mezonlari va oxirgi tekshiruv natijasi

| Mezon | Holat |
|---|---|
| DOCX Word/LibreOffice da to‘g‘ri ochiladi | LibreOffice da tekshirildi (`--render`, PDF ga aylantirish). Microsoft Word da **sinalmagan** |
| 3 ta senariy boshidan oxirigacha 3 marta xatosiz | ✅ 2026-12-19: `--repeat 3 --expect-llm --render`, lokal `gemma4:e4b` (CPU, GPU siz) — 3/3 o‘tdi (154 s, 119 s, 113 s), ogohlantirishsiz |
| Kichik model (`qwen2.5:0.5b`) bilan | ❌ hujjat javoblarida [n] iqtibos bermaydi — namoyish uchun yaramaydi (faqat CI texnik sinovi uchun) |
