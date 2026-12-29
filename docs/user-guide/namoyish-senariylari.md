# Namoyish senariylari (MVP, 2027-01-03)

Oltita senariy platformaning ikki yo‘nalishini boshidan oxirigacha ko‘rsatadi. Barcha fayllar `demo/` papkasida.
1–4-senariylar qabul sinovidan (3 marta ketma-ket) o‘tgan — CPU da va RTX 3060 noutbukda (`--deep --render`,
3/3: 142, 127, 158 s). Wi‑Fi o‘chiq holatda (`--deep` siz) bir marta o‘tdi, 50 s (pastga qarang).
Ma’lumotlar haqiqiy: SIAT (Statistika agentligi, CC BY 4.0). O‘quv PDF lari namoyish uchun yozilgan va shunday
belgilangan. Yagona istisno — 5-senariydagi xo‘jalik: u **namuna** (o‘ylab topilgan) va shunday belgilangan
(qarang: [demo/README.md](../../demo/README.md)).

Bitta senariyni alohida ishga tushirish: `--only 5` (vergul bilan bir nechta; 3-senariy 1- va 2-ni ham bajaradi).

**Avtomatik tekshiruv.** Barcha senariylar brauzersiz, API orqali bajariladi. Har bir takror yangi vaqtinchalik
foydalanuvchi bilan ishlaydi va oxirida hammasini o‘chiradi:

```bash
python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --render
```

Chuqur tadqiqot ham kerak bo‘lsa, `--deep` qo‘shing (CPU dagi lokal modelda uzoq davom etadi; kutish chegarasi
`--deep-timeout`, default 3600 soniya):

```bash
python3 scripts/demo_scenarios.py --expect-llm --deep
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
2. Qidiruv maydoniga `money supply inflation` yozing (yoki «AI so‘rovi» taklifini ishlating). Kamida 10 ta DOI li
   maqola chiqadi. Har birida manba (OpenAlex / Crossref / …), DOI havolasi va olingan vaqt bor.
3. 2–3 ta maqolani **Saqlash** tugmasi bilan kutubxonaga qo‘shing (3-senariy uchun kerak).
4. **Vositalar → Hujjatlar**: ikkala faylni yuklash joyiga tashlang:
   - `demo/docs/pul_massasi_inflyatsiya.pdf`;
   - `demo/docs/panel_regressiya.pdf`.

   Ikkalasi «tayyor» bo‘lishini kuting.
5. Savollar bering:
   - «Almashinuv tenglamasi M·V = P·Y nimani ifodalaydi?» — javobda 1-hujjatning beti turadi. Bet raqamini
     bosing: hujjatning o‘z matni o‘ngda ochiladi.
   - «Hausman testi nima uchun ishlatiladi?» — javobda 2-hujjatning beti turadi.

**Ko‘rsatiladigan nuqta:** har bir javob manbaga bog‘langan; manbasiz da’vo ko‘rsatilmaydi.

## 2-senariy. Iqtisodchi

**Savol:** hududlarda aholi jon boshiga investitsiyalar va YHM o‘rtasidagi bog‘liqlik.

1. **Vositalar → Ma’lumot tahlili** → **Excel yoki CSV** → `demo/data/hududlar_panel_2010_2025.xlsx`.
   Natija: 224 qator, 14 hudud, 2010–2025 yillar; ustun turlari aniqlangan.
2. **Modelni o‘zim tanlayman** → «Panel regressiya (FE/RE)» ni quyidagicha sozlang:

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
3. **AI sharhi:** panel natijasi kartasidagi **AI sharhi** tugmasini bosing.
   - AI hisoblangan natijani o‘zbek tilida sharhlaydi (Hausman testi bo‘yicha FE yoki RE asosida);
   - sharh ostida raqamlar tekshiruvi ko‘rsatiladi;
   - koeffitsiyent bog‘liqlik sifatida talqin qilinishi kerak, sabab-oqibat deb emas — sharhni shu jihatdan
     ko‘zdan kechiring.

   > **Muhim:** namoyishda panelni qo‘lda sozlang. Real model sinovida (P0-2,
   > `docs/audit/2026-12-20-p0-ai-planning-real.md`) qo‘lda hisoblangan panel + «AI sharhi» yo‘li 4/4 marta
   > o‘tdi, barcha raqamlar tasdiqlandi.
   > Yozish maydonidagi erkin savolda AI hali ham OLS ni tanlaydi. Dastur buni panel regressiyaga
   > almashtiradi va reja ostida «reja tuzatildi» belgisi bilan ko‘rsatadi (3/3). Lekin AI o‘zgaruvchilarni
   > boshqacha tanlaydi (`ln_Investitsiya` va `Mehnat_ulushi` o‘rniga `Investitsiya_aholi_boshiga`) va vaqt
   > effektlarisiz hisoblaydi. Shuning uchun natija yuqoridagi sozlamadan farq qiladi.
4. `demo/data/respublika_2010_2025.xlsx` ni yuklang. **Prognoz (ARIMA/ETS)** vositasini tanlang:
   - qiymat — `YHM_aholi_boshiga`;
   - vaqt — `Yil`;
   - gorizont — 3.

   Natija: 2026–2028 yillar prognozi, 95% ishonch oralig‘i bilan grafik va model tanlovi izohi.
   Qator qisqa (16 kuzatuv), shuning uchun noaniqlik yuqori va bu natijada yozilgan.

5. **Ixtiyoriy — SIAT importi** (internet bilan jonli; oflayn — `warm_cache.py` keshlagan bo‘lsa, oxirgi saqlangan
   nusxadan: [namoyish-kuni.md](namoyish-kuni.md), 4-qadam). «Ma’lumot tahlili» → **SIAT**:
   - qidiruvga `yalpi hududiy mahsulot` yozing va «Yalpi ichki (hududiy) mahsulot hajmi (yillik)» ni belgilang (SIAT 1299, birinchi natija);
   - `investitsiyalar` ni qidiring va «Asosiy kapitalga investitsiyalar hajmi (yillik)» ni belgilang (SIAT 1326, birinchi natija);
   - **Yillar va hududlar**: 2015–2024, barcha hududlar (14 ta, respublika jami olinmaydi);
   - **Import qilish** tugmasini bosing. Natija: `Hudud, Yil, siat_1299, siat_1326` jadvali, manba va
     CC BY 4.0 litsenziyasi bilan. Ustun tanlash ro‘yxatlarida ko‘rsatkich nomi va birligi ko‘rinadi.

   So‘ng yozish maydoniga yozing: «Asosiy kapitalga investitsiyalar hududlarda yalpi hududiy
   mahsulotga qanday ta’sir qiladi? Regressiya bilan baholang.» Real model o‘lchovida (API orqali, CPU)
   reja 8/8 marta to‘g‘ri bo‘ldi (panel, y = YaIM, x = investitsiya) va sharh hisoblangan yo‘nalishni yozdi
   (`docs/audit/logs/2026-12-22-siat-column-labels-probe/README.md`).

   > **Diqqat:** savolni teskari yo‘nalishda («YaIM investitsiyaga qanday ta’sir qiladi?») bersangiz, model
   > baribir y = YaIM deb rejalashtiradi (0/8). Rejadagi y va x ni ko‘rsating yoki vositani qo‘lda tanlang.

**Ko‘rsatiladigan nuqta:** raqamlarni dastur hisoblaydi (linearmodels/statsmodels); AI faqat sharhlaydi va
uning raqamlari tekshiriladi.

## 3-senariy. Hisobot

1. **Kutubxona va hisobotlar**: 1-senariyda saqlangan maqolalar shu yerda. Iqtibos uslubini
   o‘zgartiring (**APA** ↔ **GOST**) va formatlash o‘zgarishini ko‘rsating.
2. (Ixtiyoriy) 2–4 ta ishni belgilab, **N ta ish bo‘yicha adabiyotlar sharhi yozish** → **Sharh yozish**. Iqtiboslar tekshiruvi
   chiqadi. Sharhni **Hisobotga qo‘shish** tugmasi bilan hisobotga o‘tkazing.
   - CPU dagi kuchliroq modelda bu 10–15 daqiqa olishi mumkin; uni oldindan tayyorlab qo‘ying.
3. **Word hisobot** ni to‘ldiring:
   - sarlavha: «Hududlarda investitsiyalar va iqtisodiy o‘sish»;
   - **Bo‘lim qo‘shish** → **Matn yozish**: kirish;
   - **Bo‘lim qo‘shish** → tahlil natijasi: panel regressiya va prognoz.
4. **Word yuklab olish** tugmasini bosing va faylni Word yoki LibreOffice da oching. Unda quyidagilar bor:
   - titul sahifa;
   - raqamlangan jadvallar (koeffitsiyentlar, Hausman, prognoz);
   - prognoz grafigi;
   - ma’lumot manbasi: SIAT portali (<https://siat.stat.uz>), CC BY 4.0 litsenziyasi havolasi bilan,
     ko‘rsatkich kodlari va «O‘zgartirishlar» qatori;
   - AI sharhi va uning tekshiruv natijasi;
   - «Foydalanilgan adabiyotlar»: saqlangan maqolalar, SIAT portali, linearmodels va statsmodels.

**Ko‘rsatiladigan nuqta:** natijalar to‘g‘ridan-to‘g‘ri ilmiy hisobot formatiga o‘tadi va bibliografiya APA
yoki GOST uslubida tayyor bo‘ladi.

## 4-senariy. Tadqiqot vositalari (5-bosqich)

> **Holat:** `scripts/demo_scenarios.py --repeat 3 --expect-llm --deep` lokal `gemma4:e4b` (CPU) bilan compose
> stekida 2026-12-22 da 3/3 marta ogohlantirishsiz o‘tdi (`04916f1`; 4695 s, 2562 s, 3756 s). Keyingi bir martalik
> sinovlar ham o‘tdi (`2c2650d` — 2780 s; `fde5572` — 2283 s, 66 PASS / 0 FAIL / 0 WARN). Chuqur tadqiqot CPU da
> 26–46 daqiqa oladi — namoyishda uni oldindan ishga tushirib qo‘ying. Brauzerda: Playwright `04-methodology`
> (haqiqiy model bilan oqim natija yoki o‘zbekcha xato bilan tugaydi) va `07-deep-research` (navbatga qo‘yish, ro‘yxat, o‘chirish — natija kutilmaydi) haqiqiy
> stekda o‘tadi. RTX 3060 noutbukda (2026-12-23, `c8758df`) `--expect-llm --render --deep` 1/1 marta o‘tdi —
> 137 s, shundan chuqur tadqiqot 80 s; 1 WARN — ziddiyat tekshiruvchisining soxta signali (`docs/audit/logs/2026-12-23-rtx3060/README.md`).
> `31b79e6` da GPU da 3 marta ketma-ket ham o‘tdi (142, 127, 158 s; 2 WARN — model xatolari, tekshiruvchi to‘g‘ri belgilagan).

**Mavzu:** «O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish». Ma’lumotlar — 2-senariydagi hududlar
paneli (`demo/data/hududlar_panel_2010_2025.xlsx`, 14 hudud × 2010–2025).

1. **Vositalar → Mavzu tanlash**:
   - yo‘nalish: «O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish»;
   - **Kalit so‘zlar**: `regional investment economic growth Uzbekistan`;
   - yuboring.

   Natija: OpenAlex dagi nashrlar soni yillar bo‘yicha (joriy yil «to‘liq emas»), dastur hisoblagan o‘zgarish
   foizi, eng ko‘p iqtibos olgan ishlar va AI yozgan 3–5 ta mavzu — har bir da’vo [n] bilan, ostida tekshiruv.
   2–3 ta DOI li manbani **Saqlash** tugmasi bilan saqlang (3-qadam uchun).
2. **Metodologiya va gipoteza**:
   - savol: «Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?»;
   - **Ma’lumot tanlang**: `hududlar_panel_2010_2025.xlsx` (2-senariyda yuklangan);
   - yuboring.

   Natija: katalogdan 1–3 ta usul (DOI li adabiyot bilan; «EconoAI da hisoblanadi» / «hozircha yo‘q» belgisi),
   tadqiqot savollari va to‘plam ustunlariga moslangan gipotezalar (H0/H1 bilan). **Usullar katalogi** da
   8 ta usul va ularning adabiyotini ko‘rsating.
3. Gipotezani tekshiring. AI taklif qilgan gipoteza mos bo‘lsa, o‘shani oling; aks holda skriptdagi gipoteza:

   | Maydon | Qiymat |
   |---|---|
   | Natija (y) | `ln_YHM` |
   | Asosiy omil (x) | `ln_Investitsiya` |
   | Model | Panel regressiya (FE/RE, Hausman) |
   | Obyekt / Vaqt | `Hudud` / `Yil` |
   | Kutilgan ishora | + |
   | α | 0,05 |

   **Tekshirish** → dastur panel modelini hisoblaydi, Hausman testi bo‘yicha FE yoki RE ni tanlaydi va xulosa
   chiqaradi: koeffitsiyent, p-qiymat va «Gipoteza qo‘llab-quvvatlandi / Rad etildi / Tasdiqlanmadi». Xulosani AI
   emas, dastur chiqarishini ta’kidlang. Natija havolasi orqali uni «Ma’lumot tahlili» sahifasida oching.
   - Veb sahifadagi «Tekshirish» vaqt effektlarisiz hisoblaydi, 2-senariyda esa ular bor — koeffitsiyentlar farq
     qiladi. Bu farqni tushuntiring (joriy narxlardagi umumiy o‘sish vaqt effektlarisiz koeffitsiyentga
     qo‘shiladi). `demo_scenarios.py` 4-senariysi 2-senariydagi modelni (Mehnat_ulushi, vaqt effektlari) API orqali
     tekshiradi.
4. **Tavsiyalar**:
   - tahlil natijasi: 3-qadamdagi gipoteza testi;
   - masala: «Hududlarda investitsiyalar samaradorligini oshirish uchun qanday choralar ko‘rish mumkin?»;
   - manbalar: 1-qadamda saqlanganlar;
   - **Tavsiya yozish**.

   Natija: «Asosiy xulosa», 3–5 ta tavsiya va «Cheklovlar»; har bir band «Natija» belgisi (hisob natijasi) yoki [n] (manba)
   bilan, ostida tekshiruv (dalilsiz band, natijada yo‘q raqam).
5. (Ixtiyoriy, oldindan tayyorlang) **Chuqur tadqiqot**: «O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga
   qanday ta’sir qiladi?». CPU da yarim soat yoki ko‘proq oladi, noutbuk GPU sida ancha tez; `--deep` bilan
   skript orqali ham bajariladi. Natija: kichik savollar, bo‘limlar, har bir qism tekshiruvi va manbalar
   ro‘yxati; skript uni DOCX hisobotga `research` bo‘limi sifatida ham qo‘shib tekshiradi.

**Kutilgan natija:** mavzu → usul → gipoteza → hisob → tavsiya zanjiri ketma-ket vositalarda ko‘rinadi; har bir raqam
dasturdan yoki OpenAlex dan, har bir da’vo manbaga yoki hisob natijasiga bog‘langan, tasdiqlanmagani belgilangan.

**Muammo bo‘lsa (zaxira yo‘llar):**

| Holat | Nima qilish kerak |
|---|---|
| OpenAlex javob bermayapti (internet yo‘q, limit) | 1-qadamni o‘tkazib yuboring — skript buni xato emas, ogohlantirish deb hisoblaydi. Tavsiyalarni manbasiz (faqat «Natija») yozdiring |
| Metodologiya: «Model javobidan … ajratib bo‘lmadi» | Qayta urinib ko‘ring; bo‘lmasa 3-qadamdagi jadval bo‘yicha gipotezani qo‘lda tekshiring (u AI siz ishlaydi) |
| AI matni tekshiruvdan o‘tmadi (sariq raqam, dalilsiz band) | Yashirmang — bu dasturning tekshiruvi ishlayotganini ko‘rsatadi. Kuchliroq model bilan qayta yozdirish mumkin |
| Lokal model sekin | Mavzu va tavsiyalarni namoyishdan oldin tayyorlab qo‘ying; chuqur tadqiqotni oldindan ishga tushiring |
| Chuqur tadqiqot «failed» | Xato xabari o‘zbekcha; savolni aniqroq yozib qayta ishga tushiring. Namoyishda bu qadam ixtiyoriy |

**Ko‘rsatiladigan nuqta:** AI taklif qiladi (mavzu, usul, gipoteza, matn), dastur hisoblaydi va tekshiradi
(nashrlar soni, koeffitsiyent, p-qiymat, xulosa, iqtiboslar).

---

## 5-senariy. Xo‘jalik: foyda, zarar va rentabellik (namuna ma’lumot)

> **Holat:** `scripts/demo_scenarios.py --only 5 --expect-llm --repeat 3` lokal `gemma4:e4b` (CPU) bilan compose
> stekida 2026-12-26 da 3/3 marta o‘tdi (435 s, 234 s, 376 s; 42 PASS, 0 FAIL). Har uchala takrorda AI
> savoldan o‘zi foyda va rentabellik vositasini tanladi, daromad «tushum» va 5 ta xarajat ustunini oldi. 1 WARN —
> tavsiyalardagi bitta band [R] siz yozilgan (model xatosi, tekshiruvchi to‘g‘ri belgilagan). Log:
> `docs/audit/logs/2026-12-26-demo-farm-x3.log`. GPU noutbukda va brauzerda (qo‘lda) sinalmagan.

**Fayl:** `demo/data/namuna_xojalik_2021_2024.xlsx` — **namuna**, haqiqiy xo‘jalik emas. Buni tomoshabinlarga
aytib o‘ting. 4 ekin × 2021–2024, ming so‘m.

1. **Ma’lumot tahlili** → faylni yuklang. Fayl nomi va «Manba» varag‘ida «namuna» belgisi bor.
2. AI yordamchisiga yozing (vosita va ustunlarni tanlamang — AI o‘zi tanlaydi):
   «Xo‘jaligimning foydasi va rentabelligi qanday? Qaysi ekin zarar ko‘ryapti? Xo‘jalikni rivojlantirish
   uchun nimalarga e’tibor berish kerak?»

   Natija:
   - AI rejasi: **Foyda va rentabellik tahlili**; daromad — `tushum`, xarajatlar — 5 ta ustun, mahsulot — `ekin`;
   - jami: daromad 9 401 050, xarajat 7 314 000, foyda 2 087 050; xarajat rentabelligi 28.54%, sotish
     rentabelligi 22.20%;
   - zarar ko‘rgan ekin — paxta (−28 498); grafikda qizil ustun;
   - eng katta xarajat moddasi — ish haqi (31.97%);
   - AI sharhi, ostida raqam va xulosa tekshiruvi.
3. **Modelni o‘zim tanlayman** ni bosing (**Foyda va rentabellik tahlili**) va zararsizlik nuqtasini ko‘rsating:
   - daromad `tushum`; xarajatlar — 5 ta ustun; mahsulot `ekin`; yil `yil`; maydon `maydon_ga`;
     hajm `hosil_t`; doimiy xarajat `ijara`.

   Natija (oxirgi yil, 2024): bug‘doy 43.3 t (haqiqiy 212 t), sabzavot 12.8 t, bog‘ 8.9 t. Paxtada zararsizlik
   nuqtasi **yo‘q**: narx (7500) birlik o‘zgaruvchan xarajatidan (≈8000) past — har bir tonna zarar keltiradi.
   Birinchi va oxirgi yil solishtiruvi: daromad +20.26%, xarajat +17.89% — xarajat sekinroq o‘sgan.
4. **Vositalar → Tavsiyalar**: tahlil natijasi — 2-qadamdagi run; masala: «Xo‘jalik foydasini
   oshirish va zararni kamaytirish uchun nima qilish kerak?». Manba tanlanmasa, tavsiya faqat hisob natijasiga tayanadi.

**Ko‘rsatiladigan nuqta:** foydalanuvchi oddiy savol yozadi; AI vosita va ustunlarni tanlaydi, natijani
tushuntiradi va maslahat beradi. Har bir raqamni esa dastur hisoblaydi va sharhdagi raqamlarni tekshiradi.

**Muammo bo‘lsa:**

| Holat | Nima qilish kerak |
|---|---|
| AI boshqa vosita yoki ustun tanladi | 3-qadamdagidek vositani qo‘lda tanlang — hisob AI siz ishlaydi |
| Sharhda sariq raqam yoki ziddiyat belgisi | Yashirmang: tekshiruv ishlayapti. Dastur bir marta avtomatik qayta yozdiradi |
| Lokal model sekin | Savolni namoyishdan oldin bir marta berib qo‘ying (natija saqlanadi) |

---

## 6-senariy. AI suhbat: savoldan Word hisobotgacha

Fayl ham, sahifa ham tanlanmaydi: foydalanuvchi suhbatda savol yozadi, AI kerakli vositani o‘zi tanlaydi.
Ma’lumot haqiqiy (World Bank, CC BY 4.0). Ilmiy maqolalarni ham AI o‘zi topadi va ochiq to‘liq matnini o‘zi
yuklab o‘qiydi (ADR-032) — fayl yuklash kerak emas. Internet yoki oldindan to‘ldirilgan kesh kerak.

| Qadam | Suhbatda yoziladi | Nima ko‘rinadi |
|---|---|---|
| 1 | `O‘zbekistonda investitsiya YaIMga qanday ta’sir qiladi?` | Rasmiy ko‘rsatkichlar topiladi va yuklanadi, regressiya hisoblanadi, grafik, tekshirilgan AI sharhi |
| 2 | `Endi YaIMni keyingi 3 yilga prognoz qil` | O‘sha jadval davom etadi: prognoz va ishonch oralig‘i |
| 3 | `Investitsiya va iqtisodiy o‘sish bog‘liqligi bo‘yicha ilmiy maqolalarni top` | Qadamlar: «Qidiruv» (inglizcha so‘zlar) → «To‘liq matn» (nechta maqola o‘qildi) → «Xulosa» → «Tekshiruv». 20 tagacha haqiqiy ish va [n] havolali qisqa sharh |
| 4 | Ish kartasida «To‘liq matndan N ta parcha» | AI o‘qigan parchalar: beti, litsenziyasi, olingan vaqti va asl PDF havolasi |
| 5 | «Word hisobot» tugmasi | Butun suhbat DOCX da: jadvallar, grafiklar, manbalar, adabiyotlar ro‘yxati |

Avtomatik tekshiruv: `python3 scripts/demo_scenarios.py --only 6 --expect-llm --render`.

**4-qadamda nima deyiladi:** «Bu parchani AI maqolaning o‘zidan oldi. Mana beti, mana asl PDF — ochib solishtirish
mumkin.» Bitta parchani asl PDF bilan solishtirib ko‘rsating. Yopiq bazalar (Scopus, ScienceDirect) chetlab
o‘tilmaydi: faqat ochiq litsenziyali yoki muallif ochiq qo‘ygan matnlar o‘qiladi.

**Ikkinchi savol (ixtiyoriy):** `Pul o‘tkazmalari kambag‘allikka qanday ta’sir qilishi haqida ilmiy maqolalarni top`.
Qidiruv «Remittances poverty» so‘zlari bilan ketadi; xalqaro manbalardan tashqari o‘zbek ishlari ham chiqishi mumkin.

**Qo‘shimcha ko‘rsatish mumkin:** «Ma’lumot biriktirish» orqali `demo/data/respublika_2010_2025.xlsx` ni qo‘shib,
`5 yilga prognoz qiling` deb yozing. Ko‘rsatkich aytilmagani uchun AI taxmin qilmaydi: «Qaysi ko‘rsatkichni
prognoz qilay?» deb so‘raydi va variantlar beradi.

**Halol ayting:** regressiya bog‘liqlikni ko‘rsatadi, sabab-oqibatni isbotlamaydi; dasturning o‘zi ham
avtokorrelyatsiya va kuzatuvlar kamligi haqida ogohlantiradi. Maqolalar sharhini kichik lokal model yozadi: ayrim
so‘zlar noto‘g‘ri tarjima bo‘lishi mumkin, shuning uchun parcha va manba yonida turadi.

**Muammo bo‘lsa:**

| Holat | Nima qilish kerak |
|---|---|
| «Ochiq to‘liq matn olinmadi — annotatsiyalar ishlatiladi» | Xato emas: saytlar PDF bermadi. Javob annotatsiyalar asosida, [n] havolalar bilan yoziladi. Davom eting |
| Ayrim manba javob bermadi (arXiv, Crossref limiti) | Qolgan manbalar natija beradi. Bir daqiqadan keyin qayta so‘rash mumkin |
| Internet yo‘q | Oldindan bajarilgan suhbatni oching: ishlar, parchalar va sharh suhbat tarixida saqlangan |
| Lokal model sekin (GPU siz bitta savol 3–5 daqiqa) | Savolni namoyishdan oldin berib qo‘ying va tayyor suhbatni ko‘rsating |

---

## Qabul mezonlari va oxirgi tekshiruv natijasi

| Mezon | Holat |
|---|---|
| DOCX Word/LibreOffice da to‘g‘ri ochiladi | LibreOffice da tekshirildi (`--render`, PDF ga aylantirish). Microsoft Word da **sinalmagan** |
| 1–3-senariylar boshidan oxirigacha 3 marta xatosiz | ✅ 2026-12-19: `--repeat 3 --expect-llm --render`, lokal `gemma4:e4b` (CPU, GPU siz) — 3/3 o‘tdi (154 s, 119 s, 113 s), ogohlantirishsiz |
| 4-senariy (Tadqiqot vositalari) | ✅ 2026-12-22: `--repeat 3 --expect-llm --deep`, `04916f1` — 3/3 o‘tdi (4695 s, 2562 s, 3756 s), ogohlantirishsiz (`docs/audit/logs/2026-12-22-regress-demo-x3-deep-04916f1.log`). Oldingi holat — 🟡 2026-12-19: `--repeat 1 --expect-llm --render --deep`, lokal `gemma4:e4b` (CPU) — 2 marta o‘tdi (2605 s, ogohlantirishsiz; 3763 s, 1 ogohlantirish: chuqur tadqiqotning bitta qismi tekshiruvdan o‘tmagan deb belgilangan); o‘sha paytda 3 marta ketma-ket bajarilmagan edi. Loglar: `docs/audit/logs/`, hisobot: `docs/audit/2026-12-19-stage5-verification.md` |
| RTX 3060 noutbuk (GPU) | ✅ 2026-12-23, `c8758df`: `--expect-llm --render --deep` — 1/1 o‘tdi (137 s, 66 PASS, 1 WARN — tekshiruvchining soxta signali); Wi‑Fi o‘chiq, `--expect-llm` — 1/1 o‘tdi (50 s, ogohlantirishsiz). `31b79e6`: `--repeat 3 --expect-llm --render --deep` — 3/3 o‘tdi (142, 127, 158 s; 2 WARN, ikkalasi to‘g‘ri topilgan); `08b7da5`: 3/3 o‘tdi (663, 772, 332 s — sekinlik sababi aniqlanmagan; 2 WARN, biri soxta signal — PR #66) (`docs/audit/logs/2026-12-23-rtx3060/README.md`) |
| 6-senariy (AI suhbat, to‘liq matn bilan) | ✅ 2026-12-27: `--only 6 --repeat 3 --expect-llm --render`, lokal `gemma4:e4b` (CPU), `90d6902` — 3/3 o‘tdi (438, 439, 439 s), ogohlantirishsiz, har safar 3 ta ochiq maqola o‘qildi. Oldingi kodda 3-takror yiqilgan, sababi tuzatilgan. Internetsiz, oldin berilgan savollar bilan (`853d9cb`) — 1/1 o‘tdi (687 s) (`docs/audit/logs/2026-12-27-demo6-fulltext/README.md`). GPU noutbukda hali **sinalmagan** |
| Hamma ssenariy birga (`--expect-llm --deep --render`) | ✅ 2026-12-27, `f65af49`, lokal `gemma4:e4b` (CPU): 1/1 o‘tdi (3930 s), ogohlantirishsiz; brauzer testlari 46/46, zaxira sinovi o‘tdi (`docs/audit/logs/2026-12-27-final-regression/README.md`) |
| Kichik model (`qwen2.5:0.5b`) bilan | ❌ hujjat javoblarida [n] iqtibos bermaydi — namoyish uchun yaramaydi (faqat CI texnik sinovi uchun) |
