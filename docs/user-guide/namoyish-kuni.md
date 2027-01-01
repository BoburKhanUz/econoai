# Namoyish kuni: tayyorgarlik va oflayn rejim

Bu ro‘yxat 2027-01-03 namoyishi uchun. Maqsad: internet bo‘lmasa ham asosiy ssenariylar ishlashi.
Noutbukni va modelni tayyorlash — [namoyish-noutbuk.md](namoyish-noutbuk.md); ssenariylarning o‘zi —
[namoyish-senariylari.md](namoyish-senariylari.md).

## Oflayn rejim qanday ishlaydi

Ilmiy qidiruv, Crossref DOI ma’lumotlari, mavzu yordamchisidagi OpenAlex trendlari, World Bank, SIAT va IMF importi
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

**OpenAlex limiti.** Kalitsiz kuniga taxminan 100 ta qidiruv beriladi va bu limit bitta tarmoqdagi (masalan,
universitet Wi‑Fi si) hammaga umumiy; band paytda kalitsiz so‘rov vaqtincha rad etiladi (HTTP 429, 2026-12-27 da
kuzatildi). Bepul kalit (openalex.org/settings/api) `.env` dagi `OPENALEX_API_KEY` ga yoziladi, so‘ng
`docker compose up -d --wait`.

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

**IMF (World Economic Outlook) importi** ham shu keshdan foydalanadi: ko‘rsatkich va mamlakat ro‘yxatlari, mamlakat
bo‘yicha mavjud ko‘rsatkichlar va har bir ko‘rsatkich fayli 7 kun saqlanadi; IMF javob bermasa oxirgi haqiqiy nusxa
beriladi («Diqqat: IMF import paytida javob bermadi — oxirgi saqlangan nusxa ishlatildi.»). `warm_cache.py`
namoyish ko‘rsatkichlarini keshlaydi: `NGDP_RPCH` (YaIM real o‘sishi) va `PCPIPCH` (inflyatsiya), mamlakat `UZB`.
Kesh yozuvi **ko‘rsatkich + mamlakatlar ro‘yxati** bo‘yicha: namoyishda aynan shu mamlakatlar bilan import qiling.
Boshqasi uchun: `python3 scripts/warm_cache.py --imf NGDP_RPCH PCPIPCH LUR --imf-countries UZB KAZ`.

**World Bank importi**: kesh yozuvi **ko‘rsatkich + mamlakatlar + yillar** bo‘yicha (7 kun). `warm_cache.py`
import formasining sukut so‘rovini keshlaydi: `FP.CPI.TOTL.ZG` (inflyatsiya), `UZB`, 2000–2024 (vaqtinchalik to‘plam
yaratiladi va o‘chiriladi). Formadagi yillar yoki mamlakatlar o‘zgartirilsa — bu boshqa so‘rov, oflayn ishlamaydi.
Boshqasi uchun: `python3 scripts/warm_cache.py --wb FP.CPI.TOTL.ZG NY.GDP.MKTP.KD.ZG --wb-countries UZB --wb-years 2000 2024`.

Tekshirilgan: 2026-12-25 da API konteyneri tashqi tarmoqsiz ishga tushirildi va butun kesh muddati sun’iy
o‘tkazildi (`docs/audit/logs/2026-12-25-e2e-imf-ocr/README.md`). World Bank `FP.CPI.TOTL.ZG` (UZB, 2000–2024)
keshdan berildi (HTTP 201, 14 qator, `is_sample=false`, asl olingan vaqt bilan); keshda yo‘q `NY.GDP.MKTP.KD.ZG` —
HTTP 502 «World Bank javob bermadi (ConnectError)…». IMF `NGDP_RPCH`+`PCPIPCH` — 34 qator, `stale=true`. Tarmoq
qaytgach `warm_cache.py` hamma qatorda jonli `OK`. O‘sha stek versiyasida eski World Bank nusxasi faqat «keshdan»
deb belgilanardi; endi to‘plam manbasida `stale: true` va hisobotda «Diqqat: World Bank hozir javob bermadi — oxirgi
saqlangan nusxa ishlatildi (…)» qatori chiqadi (avtomatik testlar bilan tekshirilgan; ishlab turgan stekda hali sinalmagan).
Brauzerda oflayn holatdagi IMF/World Bank ogohlantirishi ko‘rilmagan.

## 1 kun oldin (internet bilan)

1. `git pull`, so‘ng `docker compose up -d --build --wait`.
2. `python3 scripts/bench_llm.py` — model GPU da va tezligi yetarli ekanini tekshiring (2026-12-23 dagi
   natija: `100% GPU`, 79–95 tok/s — `docs/user-guide/namoyish-noutbuk.md`, 3-bo‘lim). Portlar o‘zgartirilgan
   bo‘lsa, keyingi skriptlarga `--base http://localhost:<WEB_PORT>` bering.
3. `python3 scripts/smoke_test.py --expect-llm` — butun stek. Bu Docling modellarini ham yuklab oladi
   (birinchi PDF tahlili internet talab qiladi; keyingilari oflayn ishlaydi).
   Shu bosqichda, internet bor paytda: `docker compose exec api python -m app.cli harvest-journals` (birinchi marta taxminan 40 daqiqa) —
   O‘zbekiston iqtisodiyot jurnallari bazaga yig‘iladi, keyin ularda qidiruv internetsiz ham ishlaydi.
4. `python3 scripts/warm_cache.py` — quyidagi so‘rovlar keshga yoziladi. Har bir qatorda `OK` bo‘lishi kerak.
   Mavzu trendi so‘rovi joriy yilni o‘z ichiga oladi, shuning uchun keshni namoyish yilida (2027-yil
   yanvarida) to‘ldiring — 2026-yilda yozilgan kesh 2027-yilda boshqa so‘rov hisoblanadi.
   - **SIAT:** natijada `siat catalogue`, `siat 1299` va `siat 1326` qatorlari ham `OK` bo‘lishi kerak.
     Namoyishda boshqa SIAT ko‘rsatkichi ishlatilsa, uni qo‘shing: `python3 scripts/warm_cache.py --siat 1299 1326 <id>`.
     Kesh umumiy (akkauntga bog‘liq emas). Oflayn holatda faqat keshlangan ko‘rsatkichlar import qilinadi.
   - **IMF:** `imf catalogue`, `imf NGDP_RPCH` va `imf PCPIPCH` qatorlari `OK`.
   - **World Bank:** `worldbank FP.CPI.TOTL.ZG (UZB, 2000–2024)` qatori `OK`.
   - `WARN … stale copy` — manba javob bermadi, keshdagi eski nusxa qaytdi (kesh yangilanmadi); skript `exit 1`.
     Internetni tekshirib, qayta ishga tushiring.
5. Namoyish akkauntini yarating (`docker compose exec api python -m app.cli create-user --email ...`) va
   shu akkaunt bilan **chuqur tadqiqotni oldindan ishga tushiring**:
   «O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga qanday ta’sir qiladi?». Natija saqlanadi va
   namoyishda ochib ko‘rsatiladi. Yangi chuqur tadqiqot oflayn ishlamaydi (model yangi qidiruv iboralarini
   yaratadi, ular keshda bo‘lmaydi).
6. Ixtiyoriy: `python3 scripts/demo_scenarios.py --expect-llm` — barcha ssenariylar bir marta; faqat xo‘jalik
   (5-senariy, namuna ma’lumot) — `--only 5`.
   **AI suhbat (6-senariy) uchun majburiy:** `python3 scripts/demo_scenarios.py --only 6 --expect-llm` — suhbatdagi
   savollarning World Bank javoblari keshga yoziladi (`warm_cache.py` ularni qamramaydi). Buni **2027-yil yanvarida**
   bajaring: yillar oralig‘i o‘tgan yilgacha olinadi, 2026-yilda yozilgan kesh yanvarda boshqa so‘rov bo‘ladi.
   **So‘ng namoyish akkaunti bilan 6-senariyni brauzerda bir marta bajaring** (vaqtinchalik foydalanuvchining
   suhbati o‘chiriladi). Suhbat tarixida ishlar, AI o‘qigan parchalar va sharh saqlanadi — internet yoki tezlik
   muammosida shu suhbatni ochib ko‘rsatasiz.
7. Hammasi tayyor bo‘lgach, zaxira oling: `python3 scripts/backup.py create --with-models`, so‘ng `verify`.
   Zaxirani tashqi diskka ham nusxalang. Namoyish kuni nimadir buzilsa:
   `python3 scripts/backup.py restore <papka> --yes` (`docs/user-guide/backup.md`).

## Namoyishda yoziladigan qat’iy so‘rovlar

| Sahifa | Maydon | Matn |
|---|---|---|
| Ilmiy qidiruv | Qidiruv maydoni; «Istalgan yil», bazalar menyusida «Har bazadan» = 10 | `money supply inflation` |
| Ilmiy qidiruv | Qidiruv maydoni (shu sozlamalar bilan) | `regional investment economic growth Uzbekistan` |
| Vositalar → Mavzu tanlash | Yozish maydoni | `O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish` |
| Vositalar → Mavzu tanlash | «Kalit so‘zlar» (ixtiyoriy) | `regional investment economic growth Uzbekistan` |
| Ma’lumot tahlili → IMF | Mamlakatlar = `UZB`; qidiruv | `NGDP_RPCH`, `PCPIPCH` (yillar bo‘sh, prognoz belgilanmagan) |
| Ma’lumot tahlili → Jahon banki | Sukut qiymatlar: inflyatsiya (`FP.CPI.TOTL.ZG`), `UZB`, 2000–2024 | — (formani o‘zgartirmang) |
| Suhbat | Yangi suhbat, fayl biriktirilmagan | `O‘zbekistonda investitsiya YaIMga qanday ta’sir qiladi?` |
| Suhbat | O‘sha suhbat davomida | `Endi YaIMni keyingi 3 yilga prognoz qil` |
| Suhbat | O‘sha suhbat davomida | `Investitsiya va iqtisodiy o‘sish bog‘liqligi bo‘yicha ilmiy maqolalarni top` |

Suhbatdagi **ilmiy qidiruv** so‘zlarini har safar model tanlaydi, shuning uchun oflayn holatda u keshdan
topilmasligi mumkin: internet bo‘lmasa, «Ilmiy qidiruv» sahifasidagi qat’iy so‘rovlardan foydalaning yoki oldindan
bajarilgan suhbatni ochib ko‘rsating. Oldin internet bilan berilgan
savollar oflayn holatda ham qayta bajariladi (2026-12-27 da stekda tekshirildi: 6-senariy to‘liq o‘tdi,
`docs/audit/logs/2026-12-27-demo6-fulltext/`); yangi savolga ma’lumot topilmaydi. Noutbukda Wi‑Fi o‘chirib hali
**sinalmagan**.

«AI so‘rovi» tugmasi lokal model bilan oflayn ham ishlaydi, lekin u har safar biroz boshqa inglizcha
ibora yaratishi mumkin. Oflayn bo‘lsangiz, uning natijasini ko‘rsatgandan so‘ng qidiruv maydoniga
yuqoridagi qat’iy matnni yozing.

arXiv tez-tez so‘rovlarni cheklaydi (`limit tugadi`); shunda u keshlanmaydi va oflayn rejimda «javob bermadi»
ko‘rinadi — qolgan manbalar natija beradi. `warm_cache.py` ni bir necha daqiqadan keyin qayta ishga tushirish mumkin.

Boshqa so‘rovlarni ham oldindan keshlash: `python3 scripts/warm_cache.py --extra "another query"`.

## Oflayn ishlaydigan va ishlamaydigan qismlar

| Ishlaydi (internet shart emas) | Ishlamaydi oflayn |
|---|---|
| Kirish, chat (lokal model) | Keshda yo‘q yangi qidiruv iboralari |
| Ma’lumot tahlili: `demo/data` fayllari, panel/OLS/prognoz, grafiklar, AI sharhi | Keshlanmagan DOI ni kutubxonaga qo‘shish |
| PDF yuklash va savol-javob (Docling modellari oldindan yuklangan bo‘lsa) | Keshlanmagan World Bank, SIAT va IMF ko‘rsatkichlari (yoki boshqa mamlakat/yillar bilan) |
| Kutubxona, adabiyotlar sharhi, DOCX hisobot | Yangi chuqur tadqiqot |
| Metodologiya, gipoteza testi, tavsiyalar | Bulutli LLM (default o‘chiq) |
| Keshlangan qidiruv, mavzu trendlari, keshlangan SIAT, IMF va World Bank ko‘rsatkichlari importi, oldindan bajarilgan chuqur tadqiqot | Scopus (kalitsiz doim `sozlanmagan`) |

## Oflayn tekshiruv ro‘yxati (namoyishdan 1 kun oldin, `warm_cache.py` dan keyin)

Internetni (Wi‑Fi) o‘chiring va namoyish akkaunti bilan brauzerda tekshiring:

- [ ] Ilmiy qidiruv: ikkala qat’iy so‘rov natija beradi («N ta ish topildi» qatori ochilganda «keshdan» yozuvi bilan).
- [ ] Mavzu tanlash: trend va ishlar chiqadi.
- [ ] Ma’lumot tahlili → SIAT: 1299 va 1326 import qilinadi.
- [ ] Ma’lumot tahlili → IMF: `UZB`, `NGDP_RPCH` va `PCPIPCH` → import; to‘plam manbasida IMF va olingan sana.
- [ ] Ma’lumot tahlili → Jahon banki: sukut so‘rov (`FP.CPI.TOTL.ZG`, `UZB`, 2000–2024) → import, hisobotda «keshdan».
- [ ] Suhbat: 6-senariyning 1- va 2-savoli hisob, grafik va sharh beradi; «Word hisobot» yuklanadi.
- [ ] PDF yuklash va savol (oflayn Docling).
- [ ] Wi‑Fi ni yoqing va `python3 scripts/warm_cache.py` ni qayta ishga tushiring (hamma qator `OK`).


## Namoyishdan 10 daqiqa oldin

1. `docker compose ps` — barcha xizmatlar `healthy`.
2. `python3 scripts/bench_llm.py --warm --runs 1` — model xotiraga yuklanadi.
3. Brauzerda namoyish akkaunti bilan kiring; chuqur tadqiqot natijasi ro‘yxatda borligini tekshiring.
