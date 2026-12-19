# EconoAI — foydalanuvchi qo‘llanmasi

EconoAI iqtisodiyot fakulteti o‘qituvchilari, tadqiqotchilar, doktorant, magistrant va talabalar uchun
platforma. Unda ikki yo‘nalish bor:

- **A. Ilmiy tadqiqot:** adabiyot qidirish, PDF tahlili, adabiyotlar sharhi, iqtiboslar.
- **B. Iqtisodiy muammolar tahlili:** ma’lumot yuklash, regressiya, panel model, prognoz va ularning sharhi.

Asosiy tamoyil: **raqamlarni dastur hisoblaydi, AI esa faqat sharhlaydi.** Statistika, koeffitsiyent va
prognozlar statsmodels/linearmodels kutubxonalarida hisoblanadi. AI matnidagi har bir raqam va [n] iqtibos
dastur tomonidan tekshiriladi. Tasdiqlanmagani sariq rang bilan belgilanadi.

> Namoyish senariylari (qadamma-qadam): [namoyish-senariylari.md](namoyish-senariylari.md)

## 1. Kirish

1. Brauzerda platforma manzilini oching. Lokal o‘rnatishda bu <http://localhost:3000>.
2. **Kirish** tugmasini bosing. Hisobni administrator yaratadi:
   `docker compose exec api python -m app.cli create-user --email ...`
   Yoki ochiq bo‘lsa, **Ro‘yxatdan o‘tish** orqali o‘zingiz yarating.
3. Bosh sahifadagi **Tizim holati** bloki ma’lumotlar bazasi, worker va til modellarining holatini ko‘rsatadi.

## 2. Ilmiy qidiruv (`Ilmiy qidiruv`)

- So‘rovni ingliz tilida yozing, masalan: `money supply inflation`. Natijalar OpenAlex, Crossref,
  Semantic Scholar va arXiv dan olinadi va birlashtiriladi. Har bir natijada manba, DOI va olingan vaqt bor.
- **So‘rov generatori (AI):** savolni o‘zbek tilida yozasiz. AI asosiy tushunchalarni ajratadi, qidiruv
  matnini esa dastur tuzadi. Scopus so‘rovi faqat nusxa olish uchun matn sifatida beriladi.
- **Scopus:** institutsional API kaliti sozlanmaguncha `not_configured` holatida turadi. Bu holatda Scopus
  hech qanday natija, shu jumladan namuna natija ham qaytarmaydi.
- Shaxsiy ma’lumot (JSHSHIR, pasport, telefon) bor so‘rov tashqi bazalarga yuborilmaydi.
- Har bir natija yonidagi **Saqlash** tugmasi uni shaxsiy kutubxonaga qo‘shadi. DOI bo‘lsa, to‘liq
  bibliografik ma’lumot Crossref dan olinadi.

## 3. Hujjatlar (`Hujjatlar`)

1. **PDF yuklash** tugmasini bosing. Fayl worker da Docling orqali tahlil qilinadi; bu bir necha daqiqa
   olishi mumkin. Holat «tayyor» bo‘lishini kuting.
2. **Hujjatlar bo‘yicha savol** maydoniga savol yozing va **So‘rash** tugmasini bosing. Javobda [1], [2]
   belgilari bor. Har bir belgi hujjat nomi, bo‘limi va sahifasini ko‘rsatadi.
3. Maxfiy deb belgilangan hujjat faqat lokal modelda tahlil qilinadi.

## 4. Ma’lumot tahlili (`Ma’lumot tahlili`)

1. **CSV/XLSX yuklash** orqali fayl yuklang (birinchi varaq o‘qiladi) yoki **World Bank ko‘rsatkichlari**
   bo‘limidan ko‘rsatkich oling. Dastur ustun turlarini aniqlaydi va o‘nlik vergullarni to‘g‘ri o‘qiydi.
   Tozalash hisobotini ham ko‘rsatadi.
2. **Vosita** ro‘yxatidan birini tanlang:
   - tavsifiy statistika;
   - korrelyatsiya;
   - OLS regressiya;
   - **Panel regressiya (FE/RE)**;
   - **Prognoz (ARIMA/ETS)**.

   So‘ng **Hisoblash** tugmasini bosing.
   - *Panel:* «Obyekt» — hudud ustuni, «Vaqt» — yil ustuni, model — «Taqqoslash». Bu pooled, FE, RE va
     Hausman testini birga hisoblaydi. **Vaqt effektlari** belgilansa, ular barcha modellarga kiritiladi.
     Joriy narxlardagi ko‘rsatkichlar uchun bu tavsiya etiladi.
   - *Prognoz:* qiymat va yil ustunini tanlang. Dastur ARIMA va ETS modellarini oxirgi kuzatuvlarda
     solishtiradi va 95% ishonch oralig‘i bilan grafik chizadi.
3. **AI tahlil yordamchisi:** savolni o‘zbek tilida yozing. AI vositani tanlaydi, dastur hisoblaydi, AI esa
   natijani sharhlaydi. Sharh ostida raqamlar tekshiruvi ko‘rsatiladi. Natijada yo‘q raqam sariq rangda
   bo‘ladi.

## 5. Kutubxona, sharh va hisobot (`Hisobotlar`)

- **Manbalar kutubxonasi:**
  - qidiruvda saqlangan manbalar shu yerda;
  - **DOI bo‘yicha qo‘shish** orqali manbani to‘g‘ridan-to‘g‘ri qo‘shish mumkin;
  - **Uslub** maydonida APA 7 yoki GOST R 7.0.100-2018 tanlanadi;
  - «Crossref javob bermadi» belgisi to‘liq ma’lumot olinmaganini va qidiruv natijasidagi ma’lumot
    ishlatilganini bildiradi.
- **AI adabiyotlar sharhi:**
  - 2–20 ta manba tanlang va **Sharh yozish** tugmasini bosing;
  - AI faqat shu manbalarning sarlavha va annotatsiyalaridan foydalanadi;
  - dastur quyidagilarni tekshiradi: ro‘yxatda yo‘q [n] belgisi, manbasiz uzun xatboshi, annotatsiyada yo‘q
    raqam va birorta ham iqtibos yo‘qligi;
  - sharh **Hisobotga qo‘shish** tugmasi bilan hisobotga o‘tadi.
- **DOCX hisobot:**
  - sarlavha va muallifni yozing;
  - bo‘limlarni tartib bilan qo‘shing: **Matn bo‘limi**, **Tahlil natijasini qo‘shish** (jadval, grafik va
    AI sharhi bilan) va sharh;
  - so‘ng **DOCX yuklab olish** tugmasini bosing.

  Hujjatda quyidagilar bo‘ladi:
  - titul sahifa;
  - jadvallar va grafiklar (raqamlangan);
  - ma’lumot manbasi va «namuna» ogohlantirishi (agar namuna bo‘lsa);
  - tanlangan uslubdagi «Foydalanilgan adabiyotlar» ro‘yxati.

  Ishlatilgan dasturiy ta’minot (statsmodels, linearmodels) va World Bank ma’lumotlari ro‘yxatga avtomatik
  qo‘shiladi. Fayl Word va LibreOffice da ochiladi.

## 6. Muhim cheklovlar

- AI matni xato bo‘lishi mumkin. Da’volarni asl manbadan tekshiring. Sariq belgilangan raqam va iqtiboslarga
  alohida e’tibor bering.
- Kichik lokal model (masalan, `qwen2.5:0.5b`) faqat texnik sinov uchun. Uning o‘zbekcha matni sifatsiz
  bo‘lishi mumkin. Namoyish uchun kuchliroq lokal model (`.env` dagi `LLM_OLLAMA_MODEL`) tavsiya etiladi.
  GPU siz u sekin ishlaydi: masalan, sharh bir necha daqiqadan 15 daqiqagacha olishi mumkin.
- Bulut modellari sukut bo‘yicha o‘chiq (`LLM_CLOUD_ENABLED=false`). Maxfiy ma’lumot hech qachon bulutga
  yuborilmaydi.
- Scopus funksiyasi API kaliti va obuna tasdiqlanmaguncha ishlamaydi.

## 7. Muammo bo‘lsa

| Belgi | Sabab va yechim |
|---|---|
| «Til modeli hozir mavjud emas» | Ollama ishlamayapti yoki model yuklanmagan: `docker compose exec ollama ollama pull <model>` |
| PDF uzoq vaqt «navbatda» | Worker ishlamayapti: `docker compose ps`, `docker compose logs worker` |
| Qidiruvda manba «xato» holatida | Tashqi API vaqtincha javob bermayapti yoki limitga yetilgan; birozdan keyin qayta urinib ko‘ring |
| XLSX dagi kerakli varaq o‘qilmadi | Faqat birinchi varaq o‘qiladi; ma’lumotni birinchi varaqqa qo‘ying |
