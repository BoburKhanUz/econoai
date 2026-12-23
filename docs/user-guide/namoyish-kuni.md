# Namoyish kuni: tayyorgarlik va oflayn rejim

Bu ro‘yxat 2027-01-17 namoyishi uchun. Maqsad: internet bo‘lmasa ham asosiy ssenariylar ishlashi.
Noutbukni va modelni tayyorlash — [namoyish-noutbuk.md](namoyish-noutbuk.md); ssenariylarning o‘zi —
[namoyish-senariylari.md](namoyish-senariylari.md).

## Oflayn rejim qanday ishlaydi

Ilmiy qidiruv, Crossref DOI ma’lumotlari, mavzu yordamchisidagi OpenAlex trendlari va World Bank importi
PostgreSQL keshida saqlanadi. Jonli so‘rov bajarilmasa (internet yo‘q, limit tugagan, manba javob bermadi),
API shu so‘rovning **oxirgi haqiqiy javobini** qaytaradi — kesh muddati o‘tgan bo‘lsa ham (30 kungacha saqlanadi).

- Bu namuna ma’lumot emas: natija manbadan olingan javobning o‘zi. Har bir ishda «keshdan» belgisi va
  manbadan olingan vaqt (belgi ustiga sichqoncha olib borilganda) ko‘rinadi.
- Qidiruv sahifasidagi manba belgisida «eski kesh: jonli so‘rov bajarilmadi» yoziladi; belgi ustidagi
  izohda sabab ko‘rsatiladi.
- Faqat **aynan bir xil** so‘rov keshdan olinadi. Shuning uchun namoyishda quyidagi qat’iy so‘rovlar yoziladi.

Tekshirilgan: 2026-12-20 da API konteyneri tashqi tarmoqsiz (ishlamaydigan proksi orqali) ishga tushirildi va
kesh muddati sun’iy ravishda o‘tkazildi. Keshlangan ikkala qidiruv, Crossref DOI va mavzu trendi natija berdi;
keshlanmagan so‘rov va DOI aniq xato bilan qaytdi (`docs/audit/logs/2026-12-20-offline-check.log`).
2026-12-23 da RTX 3060 noutbukda Wi‑Fi o‘chiq holatda (`curl` → `OFFLINE`) 1–4-senariylar (`--deep` siz)
o‘tdi: 50 s, ogohlantirishsiz. Kesh o‘sha kuni to‘ldirilgan edi, ya’ni manbalar muddati o‘tmagan keshdan
berildi; muddati o‘tgan kesh + Wi‑Fi o‘chiq holati noutbukda sinalmagan (`docs/audit/logs/2026-12-23-rtx3060/README.md`).

**SIAT importi** (O‘zbekiston rasmiy statistikasi, «Ma’lumot tahlili» sahifasi) ham shu keshdan foydalanadi:
katalog va har bir ko‘rsatkich fayli 24 soat saqlanadi, portal javob bermasa oxirgi haqiqiy nusxa beriladi
(«Diqqat: SIAT hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi …» ogohlantirishi bilan).
`warm_cache.py` SIAT katalogini va namoyish ko‘rsatkichlarini (1299 — hududiy YaIM, 1326 — asosiy kapitalga
investitsiyalar) keshlaydi; boshqa ko‘rsatkichlar uchun `--siat 1299 1326 <id> ...`.

Tekshirilgan: 2026-12-23 da API konteyneri tashqi tarmoqsiz ishga tushirildi va SIAT kesh muddati sun’iy
o‘tkazildi. Qidiruv, 1299/1326 kartalari va ularning importi (2015–2024, 140 qator) keshdan natija berdi;
keshda yo‘q ko‘rsatkich (2401) aniq xato bilan qaytdi (`docs/audit/logs/2026-12-23-siat-offline/README.md`).
Web sahifadagi ogohlantirish oflayn holatda brauzerda ko‘rilmagan. Noutbukdagi oflayn sinovda SIAT importi
alohida bajarilmagan (namoyish ssenariylari SIAT ni `demo/` dagi fayllardan oladi).

## 1 kun oldin (internet bilan)

1. `git pull`, so‘ng `docker compose up -d --build --wait`.
2. `python3 scripts/bench_llm.py` — model GPU da va tezligi yetarli ekanini tekshiring (2026-12-23 dagi
   natija: `100% GPU`, 79–95 tok/s — `docs/user-guide/namoyish-noutbuk.md`, 3-bo‘lim). Portlar o‘zgartirilgan
   bo‘lsa, keyingi skriptlarga `--base http://localhost:<WEB_PORT>` bering.
3. `python3 scripts/smoke_test.py --expect-llm` — butun stek. Bu Docling modellarini ham yuklab oladi
   (birinchi PDF tahlili internet talab qiladi; keyingilari oflayn ishlaydi).
4. `python3 scripts/warm_cache.py` — quyidagi so‘rovlar keshga yoziladi. Har bir qatorda `OK` bo‘lishi kerak.
   Mavzu trendi so‘rovi joriy yilni o‘z ichiga oladi, shuning uchun keshni namoyish yilida (2027-yil
   yanvarida) to‘ldiring — 2026-yilda yozilgan kesh 2027-yilda boshqa so‘rov hisoblanadi.
   - **SIAT:** natijada `siat catalogue`, `siat 1299` va `siat 1326` qatorlari ham `OK` bo‘lishi kerak.
     Namoyishda boshqa SIAT ko‘rsatkichi ishlatilsa, uni qo‘shing: `python3 scripts/warm_cache.py --siat 1299 1326 <id>`.
     Kesh umumiy (akkauntga bog‘liq emas). Oflayn holatda faqat keshlangan ko‘rsatkichlar import qilinadi.
5. Namoyish akkauntini yarating (`docker compose exec api python -m app.cli create-user --email ...`) va
   shu akkaunt bilan **chuqur tadqiqotni oldindan ishga tushiring**:
   «O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga qanday ta’sir qiladi?». Natija saqlanadi va
   namoyishda ochib ko‘rsatiladi. Yangi chuqur tadqiqot oflayn ishlamaydi (model yangi qidiruv iboralarini
   yaratadi, ular keshda bo‘lmaydi).
6. Ixtiyoriy: `python3 scripts/demo_scenarios.py --expect-llm` — barcha ssenariylar bir marta.
7. Hammasi tayyor bo‘lgach, zaxira oling: `python3 scripts/backup.py create --with-models`, so‘ng `verify`.
   Zaxirani tashqi diskka ham nusxalang. Namoyish kuni nimadir buzilsa:
   `python3 scripts/backup.py restore <papka> --yes` (`docs/user-guide/backup.md`).

## Namoyishda yoziladigan qat’iy so‘rovlar

| Sahifa | Maydon | Matn |
|---|---|---|
| Ilmiy qidiruv | Qidiruv maydoni; «Har manbadan» = 10, «Yildan»/«Yilgacha» bo‘sh | `money supply inflation` |
| Ilmiy qidiruv | Qidiruv maydoni (shu sozlamalar bilan) | `regional investment economic growth Uzbekistan` |
| Tadqiqot yordamchisi → Mavzu | Tadqiqot yo‘nalishi | `O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish` |
| Tadqiqot yordamchisi → Mavzu | Inglizcha kalit so‘zlar (ixtiyoriy) | `regional investment economic growth Uzbekistan` |

«So‘rov generatori (AI)» lokal model bilan oflayn ham ishlaydi, lekin u har safar biroz boshqa inglizcha
ibora yaratishi mumkin. Oflayn bo‘lsangiz, generator natijasini ko‘rsatgandan so‘ng qidiruv maydoniga
yuqoridagi qat’iy matnni yozing.

arXiv tez-tez so‘rovlarni cheklaydi (`limit tugadi`); shunda u keshlanmaydi va oflayn rejimda «javob bermadi»
ko‘rinadi — qolgan manbalar natija beradi. `warm_cache.py` ni bir necha daqiqadan keyin qayta ishga tushirish mumkin.

Boshqa so‘rovlarni ham oldindan keshlash: `python3 scripts/warm_cache.py --extra "another query"`.

## Oflayn ishlaydigan va ishlamaydigan qismlar

| Ishlaydi (internet shart emas) | Ishlamaydi oflayn |
|---|---|
| Kirish, chat (lokal model) | Keshda yo‘q yangi qidiruv iboralari |
| Ma’lumot tahlili: `demo/data` fayllari, panel/OLS/prognoz, grafiklar, AI sharhi | Keshlanmagan DOI ni kutubxonaga qo‘shish |
| PDF yuklash va savol-javob (Docling modellari oldindan yuklangan bo‘lsa) | Keshlanmagan World Bank va SIAT ko‘rsatkichlari |
| Kutubxona, adabiyotlar sharhi, DOCX hisobot | Yangi chuqur tadqiqot |
| Metodologiya, gipoteza testi, tavsiyalar | Bulutli LLM (default o‘chiq) |
| Keshlangan qidiruv, mavzu trendlari, keshlangan SIAT ko‘rsatkichlari importi, oldindan bajarilgan chuqur tadqiqot | Scopus (kalitsiz doim `sozlanmagan`) |

## Namoyishdan 10 daqiqa oldin

1. `docker compose ps` — barcha xizmatlar `healthy`.
2. `python3 scripts/bench_llm.py --warm --runs 1` — model xotiraga yuklanadi.
3. Brauzerda namoyish akkaunti bilan kiring; chuqur tadqiqot natijasi ro‘yxatda borligini tekshiring.
