# EconoAI — foydalanuvchi qo‘llanmasi

EconoAI iqtisodiyot kafedrasi o‘qituvchilari, tadqiqotchilar, doktorant, magistrant va talabalar uchun
platforma. Unda ikki yo‘nalish bor:

- **A. Ilmiy tadqiqot:** mavzu tanlash, adabiyot qidirish, PDF tahlili, adabiyotlar sharhi, metodologiya va
  gipotezalar, chuqur tadqiqot, iqtiboslar.
- **B. Iqtisodiy muammolar tahlili:** ma’lumot yuklash, regressiya, panel model, prognoz, ularning sharhi va
  dalilga asoslangan tavsiyalar.

Asosiy tamoyil: **raqamlarni dastur hisoblaydi, AI esa faqat sharhlaydi.** Statistika, koeffitsiyent va
prognozlar statsmodels/linearmodels kutubxonalarida hisoblanadi. AI matnidagi har bir raqam va [n] iqtibos
dastur tomonidan tekshiriladi. Tasdiqlanmagani sariq rang bilan belgilanadi.

> Namoyish senariylari (qadamma-qadam): [namoyish-senariylari.md](namoyish-senariylari.md)
> Namoyish noutbukini tayyorlash (GPU, model, isitish): [namoyish-noutbuk.md](namoyish-noutbuk.md)
> Namoyish kuni va oflayn rejim (kesh, qat’iy so‘rovlar): [namoyish-kuni.md](namoyish-kuni.md)

## 1. Kirish

1. Brauzerda platforma manzilini oching. Lokal o‘rnatishda bu <http://localhost:3000>.
2. **Kirish** tugmasini bosing. Hisobni administrator yaratadi — **Boshqaruv paneli → Foydalanuvchilar** bo‘limida
   yoki terminaldan (`docker compose exec api python -m app.cli create-user --email ...`).
   Yoki ochiq bo‘lsa, **Ro‘yxatdan o‘tish** orqali o‘zingiz yarating.
   Administrator bergan vaqtinchalik parol bilan kirgach, uni darhol o‘zgartiring (pastda «Profil»).
3. **Boshqaruv paneli** (`/admin`, chap menyu pastidagi ismingizni bosing) faqat administratorga ko‘rinadi. Uning
   beshta bo‘limi bor:
   - **Umumiy ko‘rinish** — foydalanuvchilar soni, hozir tizimda va 7 kunda kirganlar, savollar, tahlillar,
     hujjatlar, ma’lumot fayllari, chuqur tadqiqotlar va xatolar soni; so‘nggi 14 kunlik faollik grafigi
     (jadval ko‘rinishi ham bor; kunlar Toshkent vaqti bo‘yicha) va har bir foydalanuvchi nima qilgani.
     Faqat sonlar ko‘rsatiladi: savollar, fayllar va javoblarning matni bu yerda ko‘rinmaydi;
   - **Foydalanuvchilar** — qo‘shish, rol, faollik, parolni tiklash (pastda batafsil);
   - **Vazifalar va xatolar** — oxirgi 50 ta fon vazifasi (hujjatni o‘qish, chuqur tadqiqot, worker
     tekshiruvi): holati, urinishlar soni, egasi va xato matni; holat bo‘yicha filtr;
   - **Harakatlar tarixi** — administratorlar hisoblar bilan nima qilgani (yaratish, rol, faollik, parol
     tiklash), kim, kimga va qachon. Parol hech qachon yozilmaydi, faqat «vaqtinchalik parol berildi» belgisi;
   - **Tizim va modellar** — ma’lumotlar bazasi, pgvector, worker va «Tekshirish» tugmasi, til modellari
     (model nomlari, qaysi `.env` o‘zgaruvchisi kerakligi).

   Boshqa sahifalarda texnik bloklar yo‘q. `/admin` ni ochgan oddiy foydalanuvchi suhbatga qaytariladi (API ham
   uni rad etadi). Model ishlamasa, oddiy foydalanuvchi buni AI suhbat sahifasidagi ogohlantirishdan biladi.

**Interfeys (ADR-034).** Kirgandan keyin suhbat ochiladi: savolni yozasiz, kerakli vositani AI o‘zi tanlaydi.
Chap tomonda bitta panel bor (kichik ekranda u yuqoridagi ☰ tugmasi bilan ochiladi):
- **Yangi suhbat** va suhbatlarni nomi bo‘yicha qidirish (lupa belgisi);
- **Kutubxona va hisobotlar** — saqlangan ishlar va Word hisobot;
- **Vositalar** — har bir vosita alohida sahifada, ikki yo‘nalish bo‘yicha:
  - *Ilmiy tadqiqot:* mavzu tanlash, ilmiy qidiruv, hujjatlar (PDF, DOCX), chuqur tadqiqot;
  - *Iqtisodiy tahlil:* ma’lumot tahlili, metodologiya va gipoteza, dalilga asoslangan tavsiyalar;
- **suhbatlar** kun bo‘yicha; ochiq suhbat manzilda turadi, shuning uchun sahifani yangilash va «orqaga» ishlaydi;
- pastda **foydalanuvchi menyusi**: profil, boshqaruv paneli (faqat administratorda) va chiqish.

Kirmagan odam `/` da qisqa tanishtiruvni ko‘radi.

**Administrator (foydalanuvchilarni boshqarish).** Administrator rolidagi foydalanuvchi ismini bosganda ochiladigan
menyuda **Boshqaruv paneli** ni ko‘radi (`/admin`), undagi **Foydalanuvchilar** bo‘limini oching. Jadvalda har bir foydalanuvchining roli, holati,
faol seanslari soni va oxirgi kirish vaqti bor. Amallar qatordagi «…» tugmasida:
- **Faolsizlantirish** — foydalanuvchi tizimdan darhol chiqariladi va qayta kira olmaydi; ma’lumotlari
  (suhbatlar, hujjatlar, tahlillar) o‘chirilmaydi. **Faollashtirish** kirishni qaytaradi;
- **Administrator qilish / Oddiy foydalanuvchi qilish** — rolni almashtiradi;
- **Parolni tiklash** — tasdiqlagandan so‘ng dastur yangi kuchli vaqtinchalik parol yaratadi. Eski parol
  ishlamay qoladi, foydalanuvchining barcha seanslari darhol tugaydi va bloklash (ko‘p noto‘g‘ri urinishdan
  keyingi 15 daqiqa) olib tashlanadi.

**Foydalanuvchi qo‘shish** (jadval ustidagi tugma formani ochadi): email, ism-familiya va rol (Foydalanuvchi yoki
Administrator). Parol maydoni ixtiyoriy: bo‘sh qoldirilsa, dastur vaqtinchalik parol yaratadi (masalan
`Ab3d-Ef4g-Hj5k-Mn6p` ko‘rinishida; o‘xshash belgilar — 0/O, 1/l/I — ishlatilmaydi). Bir xil email bilan
ikkinchi foydalanuvchi yaratilmaydi («allaqachon mavjud» xabari).

**Vaqtinchalik parol faqat bir marta ko‘rsatiladi.** U «Vaqtinchalik parol» blokida chiqadi, **Nusxalash**
tugmasi uni buferga ko‘chiradi. Sahifa yangilansa yoki blok yopilsa, parolni qayta ko‘rib bo‘lmaydi: server
uni ochiq holda saqlamaydi va jurnalga yozmaydi (faqat argon2id xeshi saqlanadi). Kerak bo‘lsa, parolni qayta
tiklang. Parolni foydalanuvchiga xavfsiz yo‘l bilan bering va birinchi kirishdan so‘ng uni o‘zgartirishni
so‘rang. O‘z qatoringizda amallar yo‘q — o‘z parolingizni «Profil» sahifasida
o‘zgartirasiz (API orqali o‘z parolini tiklagan administratorning faqat joriy seansi ochiq qoladi).

Administrator o‘zini faolsizlantira yoki oddiy foydalanuvchiga aylantira olmaydi (oxirgi administrator
yo‘qolib qolmasligi uchun). Oddiy foydalanuvchi bu sahifani ochsa, «faqat administrator uchun» xabari
chiqadi; server ham har bir so‘rovda rolni tekshiradi (HTTP 403). Terminaldan (avvalgidek ishlaydi):
- `docker compose exec api python -m app.cli create-user --email ... --admin` — administrator yaratish;
- `docker compose exec api python -m app.cli set-role --email ... --role admin|user` — rolni o‘zgartirish;
- `docker compose exec api python -m app.cli set-password --email ...` — yangi parol (bloklash olib
  tashlanadi, barcha seanslar tugaydi).

**Profil (har bir foydalanuvchi).** Chap menyuning pastidagi ismingizni bosing va **Profil** ni tanlang
(`/account`). Bu yerda ismingizni o‘zgartirasiz (email va rol faqat ko‘rsatiladi) va parolni almashtirasiz.
Hozirgi parolni va yangi parolni (kamida 8 belgi, ikki
marta) kiriting. Yangi parol joriysidan farq qilishi kerak. O‘zgartirilgach, shu brauzerdagi seans ochiq
qoladi, boshqa qurilmalardagi seanslaringiz tugaydi. Hozirgi parol noto‘g‘ri kiritilsa, «Hozirgi parol
noto‘g‘ri» xabari chiqadi; bunday urinishlar kirish formasidagi noto‘g‘ri urinishlar bilan birga sanaladi —
5 tadan keyin (sukut bo‘yicha) hisob 15 daqiqaga bloklanadi (ochiq seans yopilmaydi; administrator «Parolni tiklash» bilan
bloklashni olib tashlashi mumkin).
- `docker compose exec api python -m app.cli rescan-confidential` — dastur avtomatik «maxfiy» deb belgilagan
  ma’lumotlar to‘plamlari va hujjatlarni (faqat hujjatlar: `--source document`) tuzatilgan detektor bilan qayta
  tekshiradi va ro‘yxatini chiqaradi (hech narsa
  o‘zgarmaydi). Ro‘yxatni ko‘rib, zaxira olgandan keyin (`python3 scripts/backup.py create`) `--apply` bilan
  ishga tushirilsa, endi hech narsa topilmagan to‘plamlardan belgi olib tashlanadi. Foydalanuvchi o‘zi qo‘ygan
  «maxfiy» belgisiga tegilmaydi (ADR-018, ADR-033, ADR-037).
- `docker compose exec api python -m app.cli harvest-journals` — O‘zbekiston iqtisodiyot jurnallari maqolalari
  ro‘yxatini yig‘adi (16 jurnal; ADR-039, ADR-046, ADR-047). Buyruq berilmaguncha qidiruvda bu jurnallar bo‘lmaydi. Birinchi marta 40
  daqiqagacha oladi, internet kerak; keyin faqat yangilari so‘raladi — oyda bir marta takrorlash yetarli;
- `docker compose exec api python -m app.cli cleanup-orphan-files` — bazada hech bir hujjat yoki to‘plam
  ko‘rsatmaydigan fayllarni (masalan, eski versiyada o‘chirilgan foydalanuvchilardan qolganlar) ro‘yxatini
  chiqaradi; hech narsa o‘chirilmaydi. Zaxira olgandan keyin (`python3 scripts/backup.py create`) `--apply` bilan
  o‘chiriladi. 24 soatdan yangi fayllarga tegilmaydi (`--min-age-hours` bilan o‘zgartiriladi). Agar bazadagi
  fayllarning birortasi ham omborda topilmasa, buyruq hech narsa o‘chirmasdan to‘xtaydi. Bazada birorta ham fayl
  qatori bo‘lmasa (hamma fayl yetim), `--apply` bilan birga `--allow-empty-db` ham kerak (ADR-024).

AI yozgan matn binafsha rangli kartada, ✦ belgisi va «Lokal» yoki «Bulut» belgisi bilan ko‘rsatiladi.
Dastur hisoblagan natijalar esa «Σ Hisoblangan natija» belgili alohida ramkada. Qorong‘i rejim qurilmaning
sozlamasiga qarab o‘zi yoqiladi.

**Yozish maydoni.** Hamma vositada bir xil ishlaydi:
- **Enter** yuboradi, **Shift+Enter** yangi qator qo‘shadi. Javob kelayotganda yuborish tugmasi **To‘xtatish** ga aylanadi.
- Vosita ochilganda maydon o‘rtada turadi. Natija chiqqach, suhbatdagidek pastga tushadi; natija tepada qoladi.
  **Boshidan** tugmasi vositani boshlang‘ich holatga qaytaradi.
- Maydon ostidagi **namunalar** matnni maydonga qo‘yadi, lekin **yubormaydi**: tahrirlab, o‘zingiz yuborasiz.

**AI suhbatda ma’lumot tahlili (ADR-027).** Alohida sahifaga o‘tmasdan, suhbatning o‘zida fayl bo‘yicha savol
berish mumkin:
1. Suhbatdagi yozish maydonida **+** tugmasini bosing va faylni tanlang.
2. Kompyuterdan CSV/XLSX yuklang yoki oldin yuklangan faylni tanlang (World Bank, SIAT, IMF ma’lumotini
   **Ma’lumot tahlili** sahifasida oling — u ham shu ro‘yxatda chiqadi). Fayl nomi yozish maydoni ustida ko‘rinadi;
   ostida fayl ustunlaridan tuzilgan namuna savollar chiqadi.
3. Savolni o‘z so‘zingiz bilan yozing, masalan: «Investitsiyalar YHMga qanday bog‘liq? Regressiya bilan baholang.»
4. Javobda AI qadamlari ko‘rinadi: **Reja** (AI qaysi vositani tanladi) → **Hisob** (dastur hisobladi) →
   **Sharh** (AI natijani sharhladi) → **Tekshiruv** (sharhdagi raqamlar hisob bilan solishtirildi). So‘ng
   «Hisoblangan natija» kartasi: jadval, grafik va sharh.
5. Fayl biriktirilgan ekan, keyingi savollar ham shu fayl bo‘yicha tahlil qilinadi. **×** bilan faylni ajratsangiz,
   keyingi savol oddiy chatga ketadi — u yerda oldingi natija haqida so‘rash mumkin (sharh suhbat tarixida).
- Suhbat saqlanadi: qayta ochganda jadval va grafik saqlangan hisobdan yana chiqadi. Hisob yoki fayl o‘chirilsa,
  sharh matni qoladi.
- Maxfiy suhbatda yuklangan fayl maxfiy deb belgilanadi; maxfiy fayl biriktirilsa, suhbat ham maxfiy bo‘lib
  qoladi (faqat lokal model).
- Qo‘lda vosita va ustun tanlash kerak bo‘lsa — **Ma’lumot tahlili** sahifasi (4-bo‘lim).

**AI vositani o‘zi tanlaydi (ADR-028).** Fayl biriktirilmagan savolda AI kerakli yo‘lni tanlaydi:
- **Salomlashish** — «Salom», «Sen kimsan?», «Nima qila olasan?» savollariga dastur o‘zi darhol javob beradi va
  savol namunalarini ko‘rsatadi.
- **Muallif bo‘yicha qidiruv** — «Familiya Ism maqolalarini top». Dastur OpenAlex, Crossref, DOAJ va O‘zbekiston
  iqtisodiyot jurnallaridan shu odamning ishlarini topadi; topilmasa, shuni va shu familiyali boshqa mualliflarni aytadi. Keyin «qaysi yillarda chiqqan?» deb
  so‘rash mumkin.
- **Ilmiy qidiruv** — «Pul o‘tkazmalari haqida olimlar nima deydi?», «… bo‘yicha maqolalarni top». Ilmiy bazalardan
  topilgan ishlar raqamlangan ro‘yxat bo‘lib chiqadi, AI ular asosida qisqa xulosa yozadi. Xulosadagi [1], [2] — ro‘yxatdagi
  ish raqami. AI annotatsiyalarni o‘qiydi, 3 tagacha ishning esa ochiq PDF ini ham yuklab, savolga mos parchalarini
  oladi: ish ostidagi **To‘liq matndan … parcha** tugmasi ularni beti va PDF havolasi bilan ko‘rsatadi. Sayt
  yuklashga ruxsat bermasa yoki PDF skaner bo‘lsa, faqat annotatsiya ishlatiladi. Mahalliy ishlar OpenAlex dagi
  o‘zbek ishlari, ZiyoNET va O‘zbekiston iqtisodiyot jurnallaridan olinadi.
- **Hujjatlar** — yuklangan hujjatlaringizda nima yozilgani so‘ralsa yoki hujjat biriktirilsa. Javobda bet raqami
  turadi («48-bet»); uni bosing — hujjatning o‘sha joyi yonida ochiladi. Hujjat maqolalar to‘plami bo‘lsa (jurnal soni,
  konferensiya), manbada gapning o‘z muallifi va maqola nomi yoziladi.
- **Rasmiy ma’lumot** — «O‘zbekistonda inflyatsiya oxirgi 15 yilda qanday o‘zgargan?», «Investitsiya YaIMga qanday
  ta’sir qiladi?». Fayl kerak emas: dastur World Bank, SIAT yoki XVF (IMF) dan yillik ko‘rsatkichni oladi, hisoblaydi, AI
  sharhlaydi. Qaysi ko‘rsatkich olingani havolasi bilan ko‘rinadi — savolingizga mosligini tekshiring. Topilmasa,
  yaqin nomlar aytiladi. Faqat respublika (yoki boshqa mamlakat) darajasidagi yillik qatorlar; hududlar uchun —
  **Ma’lumot tahlili** sahifasi. Keyin «Endi 5 yilga prognoz qil» deb davom ettirish mumkin.
  Davlatlarni ham solishtiradi: «Qozog‘iston YaIMi bilan O‘zbekistonnikini solishtir» (4 tagacha davlat, bitta
  ko‘rsatkich, hammasi bitta manbadan). Davlat qarzi XVF dan olinadi; XVF prognozi qo‘shilmaydi.
  «2024-yilda ish haqi qancha bo‘lgan?», «Hozir inflyatsiya qancha?», «Ishsizlik qaysi yilda eng yuqori bo‘lgan?»
  kabi savollarga dastur o‘zi, AI ishtirokisiz javob beradi: qiymat, oldingi yilga nisbatan o‘zgarish, butun davr va
  grafik. «Hozir» — rasmiy manbadagi oxirgi yil; qaysi yil ekani javobda yoziladi.
- **Talab va taklif masalasi (ADR-035)** — masalani formulalari bilan yozing: «Qd = 100 - 4P, Qs = 10 + 5P. Muvozanatni
  toping, narx 15 bo‘lsa-chi?». Dastur o‘zi, AI ishtirokisiz va darhol yechadi: muvozanat narxi va miqdori, berilgan
  narxda ortiqcha talab yoki taklif, bir birlikka soliq yoki subsidiya, elastiklik. Keyin «narx 8 bo‘lsa-chi?» deb davom
  ettirish mumkin. Formulalar nusxalashda tushib qolgan bo‘lsa, dastur ularni so‘raydi. Kvota, iste’molchi yutug‘i va
  foizli soliq hisoblanmaydi: javobda shunday deb yoziladi.
- **Amaliy mashg‘ulot masalalari (ADR-041)** — «Mahsulot tannarxi mavzusida 3 ta masala kerak». Tannarx, rentabellik,
  zararsizlik nuqtasi, talab elastikligi, foyda solig‘i va aylanma mablag‘lar bo‘yicha masalani dastur AI
  ishtirokisiz darhol tuzadi: berilganlar jadvali, savollar, oxirida qadam-baqadam yechim. Foyda solig‘ida Soliq
  kodeksi moddasiga havola turadi. «yana 3 ta» boshqalarini beradi (bir javobda 6 tagacha). Boshqa mavzularda shartni AI yozadi,
  dastur hisob va birliklarni tekshiradi; formula mavzuga mosligini darsdan oldin ko‘rib chiqing. Raqamlar o‘quv uchun
  shartli, xo‘jalik hisoboti emas.
- **Oddiy suhbat** — tushuntirish, maslahat, matn yozish.
- **Davom savollari.** «Xuddi shuni eksport uchun ham», «endi 5 yilga» — AI oldingi tahlilning vositasi va
  ustunlarini eslab qoladi (raqamlarini emas: har safar qayta hisoblanadi).
- **Aniqlashtiruvchi savol.** Savol noaniq bo‘lsa (masalan, qaysi ko‘rsatkichni prognoz qilish aytilmagan), AI
  taxmin qilmaydi, bitta savol beradi va tayyor variantlarni ko‘rsatadi: variantni bosing yoki ustun nomini yozing.
- AI noto‘g‘ri yo‘lni tanlasa, vositani o‘zingiz tanlab savolni qayta yuboring.
- Maxfiy suhbatda ilmiy qidiruv o‘chiq (qidiruv so‘zlari tashqi bazalarga yuboriladi). Maxfiy hujjatni AI o‘zi
  o‘qimaydi — uni biriktirish kerak, shunda suhbat maxfiy bo‘lib qoladi. Shunday hujjat haqida so‘rasangiz, chat
  buni aytadi. Nashr qilingan maqola yoki kitobdagi nashriyot telefoni va pochtasi hujjatni maxfiy qilmaydi (ADR-033).
- **Word hisobot** (suhbat sarlavhasidagi tugma) — butun suhbat bitta Word faylida: har bir savol alohida bo‘lim,
  hisoblangan jadval va grafiklar, AI sharhi, tekshiruv natijasi va manbalar. AI matnni qayta yozmaydi. Manbasiz
  oddiy javoblar «tekshirilmagan» deb belgilanadi; xato bilan tugagan javoblar kiritilmaydi.
- Har bir javob ostida: **Nusxa** (matn va raqamlangan manbalar ro‘yxati), **Word** (faqat shu savol va javob),
  oxirgi javobda **Qayta yozish** ham bor. Yangi javob eskisining o‘rniga yoziladi; u tugallanmasa, to‘liq eski
  javob joyida qoladi. Qilingan ishlar bitta qatorga yig‘iladi, ustiga bosilsa to‘liq ro‘yxat ochiladi.
- Hujjat o‘chirilsa, uning parchalari suhbatdan ham o‘chadi; AI yozgan javob matni qoladi.

## 2. Ilmiy qidiruv (`Ilmiy qidiruv`)

- So‘rovni ingliz tilida yozing, masalan: `money supply inflation`. Natijalar OpenAlex, Crossref,
  DOAJ, OpenAIRE, HAL, World Bank OKR, arXiv, Semantic Scholar (kalit bilan), ZiyoNET va
  «O‘zbekiston jurnallari»dan («Yashil iqtisodiyot va taraqqiyot», TDIU ning «Iqtisodiyot va innovatsion
  texnologiyalar»i, infocom.uz dagi «Raqamli iqtisodiyot», «Muhandislik va
  iqtisodiyot» va yana 12 tasi) olinadi va birlashtiriladi. Har bir natijada manba, DOI va olingan vaqt bor.
- **Yil** va **bazalar** maydonning o‘zida tanlanadi: davrni qisqartirish, faqat ba’zi bazalarda qidirish va har bazadan
  nechta natija olishni o‘zgartirish mumkin.
- **AI so‘rovi:** savolni o‘zbek tilida yozib, shu tugmani bosing. AI asosiy tushunchalarni ajratadi, qidiruv
  matnini esa dastur tuzadi; **Shu so‘zlar bilan qidirish** ularni maydonga qo‘yadi va qidiradi. Scopus so‘rovi faqat
  nusxa olish uchun matn sifatida beriladi.
- **«N ta ish topildi»** qatorini ochsangiz, har bir baza javob bergani ko‘rinadi. Javob bermagan baza alohida
  ogohlantirishda aytiladi.
- **Scopus:** institutsional API kaliti sozlanmaguncha `not_configured` holatida turadi. Bu holatda Scopus
  hech qanday natija, shu jumladan namuna natija ham qaytarmaydi.
- Shaxsiy ma’lumot (JSHSHIR, pasport, telefon) bor so‘rov tashqi bazalarga yuborilmaydi.
- Har bir natija yonidagi **Saqlash** tugmasi uni shaxsiy kutubxonaga qo‘shadi. DOI bo‘lsa, to‘liq
  bibliografik ma’lumot Crossref dan olinadi.

## 3. Hujjatlar (`Hujjatlar (PDF, DOCX)`)

1. Faylni **«Faylni shu yerga tashlang yoki tanlang»** joyiga tashlang (bir nechtasi ham mumkin). PDF va Word (.docx) fayllar qabul qilinadi; fayl turi nomidan
   emas, mazmunidan aniqlanadi. Eski Word formati (.doc) qabul qilinmaydi — uni Word da .docx yoki PDF qilib
   saqlang. Fayl worker da Docling orqali tahlil qilinadi; bu bir necha daqiqa olishi mumkin. Holat «tayyor»
   bo‘lishini kuting.
2. Hozir yuklangan hujjat o‘zi tanlanadi; boshqasini ro‘yxatdan belgilang (hech biri belgilanmasa, hammasidan
   qidiriladi). Tayyor savollardan birini bosing yoki o‘zingiznikini yozing. Javobda gap qaysi betdan olingani turadi
   («48-bet»). **Bet raqamini bosing** — o‘ng tomonda hujjatning o‘sha joyi asl matni bilan ochiladi, javobga mos gap
   bo‘yaladi. Aniq gap topilmasa (masalan, o‘zbekcha javobda raqam yo‘q, kitob inglizcha), hech narsa bo‘yalmaydi —
   matnni o‘zingiz o‘qib tekshirasiz. Word faylida sahifa tushunchasi yo‘q (sahifalar Word ochganda hisoblanadi),
   shuning uchun DOCX javobida bet o‘rnida manba raqami va bo‘lim ko‘rsatiladi. «Qisqacha mazmuni» so‘ralsa, javob
   hujjatning o‘z xulosa bo‘limlaridan yoziladi (ADR-036).
3. Maxfiy hujjat uchun yuklashdan oldin **Maxfiy** ni yoqing yoki keyin qatordagi «…» menyusidan belgilang. Bunday hujjat
   faqat lokal modelda tahlil qilinadi.
4. Bu sahifadagi savol-javoblar saqlanmaydi. Saqlanishi yoki Word faylga tushishi kerak bo‘lsa,
   **Suhbatda davom etish** ni bosing.
5. **Umumiy kutubxona** (ADR-037). Administrator o‘zi yuklagan kitobni qatordagi «…» menyusidan **Hammaga ochish** bilan
   barcha foydalanuvchilarga ochadi. Kitob ularning «Hujjatlar» sahifasida **Umumiy kutubxona** bo‘limida chiqadi, chatda
   esa AI undan biriktirmasdan ham foydalana oladi. Boshqalar kitobni faqat o‘qiydi: o‘zgartira ham, o‘chira ham olmaydi.
   - Kitob bir marta o‘qiladi, boshqalar uni qayta yuklab kutmaydi. Navbatda bir nechta fayl bo‘lsa, ular bittalab o‘qiladi.
   - Maxfiy hujjat ochilmaydi. Faqat tarqatishga ruxsat bor kitoblarni oching.
   - «Umumiy kutubxonadan olish» kitobni yana faqat egasiga qaytaradi. O‘chirilsa, u hammada yo‘qoladi.
   - Avval noto‘g‘ri «Maxfiy» bo‘lib qolgan darsliklar yangi versiyada `rescan-confidential --source document --apply`
     bilan ochiladi (yuqoriga qarang).
6. **Skanerlangan PDF** (matn qatlami yo‘q, faqat rasm) OCR bilan o‘qiladi: o‘zbek (lotin va kirill), rus va
   ingliz tillari. OCR faqat matni yo‘q sahifalarda ishlaydi; bunday hujjatda «N beti skanerdan o‘qildi» yozuvi chiqadi.
   Batafsil: [ocr.md](ocr.md).
   - **Maqolalar to‘plami** (bitta PDF da jurnal soni yoki konferensiya) maqolalarga ajratiladi: qatorda «N ta maqola»
     yozuvi chiqadi, javobda har bir maqolaning muallifi va nomi ko‘rsatiladi. Skaner va Word to‘plamlar ajratilmaydi;
     ilgari yuklangan to‘plamni qayta yuklang (ADR-048).
7. **Chatda kitob tanlash shart emas** (ADR-049). Oddiy savol ham avval siz yuklagan hujjatlar va umumiy kutubxona bilan
   solishtiriladi. Mavzusi ularda bo‘lsa, javob kitobdan, bet raqami bilan yoziladi.
   - AI o‘z bilimidan qo‘shgan gaplar alohida **Umumiy bilimdan qo‘shimcha** sarlavhasi ostida turadi: ularda manba yo‘q.
   - Kitobda javob bo‘lmasa, AI umumiy bilimidan javob beradi va buni yozib qo‘yadi. Manbasiz javob tagida «Manbasiz
     javob …» yozuvi chiqadi.
   - Mavzu kitobda faqat uchrashi mumkin bo‘lsa, umumiy javob tepasida kitob nomi aytiladi. Savolga «kitobda» deb qo‘shsangiz
     («Kitobda valyuta kursi haqida nima deyilgan?»), javob albatta kitobdan olinadi.
   - Maxfiy hujjat o‘zi ochilmaydi: savol mavzusi unda bo‘lsa, AI hujjatni biriktirishni taklif qiladi.
   - Kitoblarda mavzu topilmasa, AI oldin o‘qib saqlangan ochiq maqolalarga qaraydi (ADR-050) va mos kelsa, ulardan havola
     bilan javob beradi. Bu maqolalar hamma uchun umumiy. Mavzuni oldindan o‘qitish: `read-articles --topic "..."`.
   - Kitob va maqolalarga qaralmasin desangiz, «Javob usuli» dan **Suhbat** ni tanlang.
8. **Qidiruv qanday ishlaydi.** Savolga mos parchalar ikki usulda qidiriladi: so‘z bo‘yicha (matnli qidiruv)
   va ma’no bo‘yicha (embedding, lokal `bge-m3` modeli). Ma’no bo‘yicha qidiruv savol boshqa so‘zlar bilan
   yozilganda ham, kirill yozuvida yoki ruscha bo‘lsa ham lotin yozuvli hujjatdan mos parchani topadi.
   50 savolli sinovda kerakli parcha javobga beriladigan 6 ta parcha ichida 50 tadan 47 savolda bor edi, faqat
   matnli qidiruvda 30 tasida; kirill va ruscha savollarda matnli qidiruv hech narsa topmadi
   ([ADR-022](../decisions/ADR-022-document-embeddings-default.md)).
   - Hujjat qatorida **«faqat matnli qidiruv»** yozuvi bo‘lsa, bu hujjat uchun embedding hisoblanmagan
     (embedding yoqilishidan oldin yuklangan yoki yuklash paytida model javob bermagan). Hujjat ishlayveradi,
     faqat so‘z bo‘yicha qidiriladi. Administrator embeddinglarni qo‘shishi mumkin (pastga qarang).
   - Javob ostidagi **«Faqat matnli qidiruv ishlatildi»** — embedding modeli shu savolda javob bermagan
     (yoki tanlangan hujjatlarda embedding yo‘q). Javob baribir beriladi.

**Administrator uchun (embedding).** `.env` da `EMBEDDING_MODEL=bge-m3` (yangi `.env.example` da bor) va model
Ollama da bo‘lishi kerak: hostda `ollama pull bge-m3` (1.2 GB; compose modellarni o‘zi yuklamaydi).
`EMBEDDING_NUM_GPU=0` — model faqat CPU da ishlaydi va 6 GB GPU chat modeliga qoladi (GPU da hali
o‘lchanmagan; tekshirish: savol bergandan keyin `ollama ps` — `bge-m3` `100% CPU`). O‘zgartirgandan keyin
`docker compose up -d api worker`, so‘ng oldin yuklangan hujjatlar uchun:
- `docker compose exec api python -m app.cli reembed-documents --dry-run` — qaysi hujjatlar embeddingsiz
  (hech narsa o‘zgarmaydi);
- `docker compose exec api python -m app.cli reembed-documents` — ularning bo‘laklariga embedding qo‘shadi
  (fayl qayta o‘qilmaydi, har hujjat uchun jarayon ko‘rsatiladi). Qayta ishga tushirish xavfsiz: tayyorlari
  o‘tkazib yuboriladi. Model almashtirilsa, hujjatlar yangi model bilan qayta hisoblanadi; `--force` — hammasini
  qayta, `--document ID` — bitta hujjat. Ollama javob bermasa, buyruq xato bilan to‘xtaydi (kod 1).

## 4. Ma’lumot tahlili (`Ma’lumot tahlili`)

**Tezkor ish (UX-1):**
- Sahifa shu brauzerda **oxirgi ochilgan ma’lumotlar to‘plamini** eslab qoladi va keyingi safar uni o‘zi ochadi.
  Bitta to‘plamingiz bo‘lsa, u avtomatik ochiladi. Boshqa sahifadan kelgan havola (`/analysis?dataset=...`)
  doim ustun turadi. To‘plam o‘chirilsa, eslab qolingani ham o‘chadi.
- **SIAT** (stat.uz, O‘zbekiston rasmiy statistikasi) — qidiring → belgilang → import qiling ([4.1-bo‘lim](#41-siat-korsatkichlarini-import-qilish)).
- **IMF** (World Economic Outlook) — makroko‘rsatkichlar mamlakatlar bo‘yicha (haqiqiy
  qiymat va IMF prognozi alohida belgilanadi): [imf.md](imf.md).
- **Jahon banki** — World Development Indicators, mamlakatlar bo‘yicha, 1960-yildan.
- Vosita yoki AI yordamchisi yangi natija hisoblaganda sahifa **natija kartasiga o‘zi aylantiriladi**
  («harakatni kamaytirish» sozlamasi yoqilgan bo‘lsa — silliq animatsiyasiz).
- Savol maydoni ostida ochiq to‘plam ustunlaridan tuzilgan **3 ta namuna savol** bor (tavsifiy statistika,
  yil ustuni bo‘lsa — prognoz, ikki ustun bo‘lsa — korrelyatsiya). Namuna faqat maydonni to‘ldiradi.
- Har bir natija kartasidagi **Hisobotga qo‘shish** tugmasi natijani «Kutubxona va hisobotlar» sahifasidagi
  hisobot quruvchisiga bo‘lim sifatida qo‘shadi (shu brauzerda saqlanadi). Bir natija ikki marta qo‘shilmaydi;
  qo‘shilgach, **Hisobotni ochish →** havolasi chiqadi.

1. **Excel yoki CSV** tugmasi bilan fayl yuklang (birinchi varaq o‘qiladi) yoki **SIAT**, **Jahon banki**, **IMF** dan
   ko‘rsatkich oling. Dastur ustun turlarini aniqlaydi va o‘nlik vergullarni to‘g‘ri o‘qiydi.
   Tozalash hisobotini ham ko‘rsatadi.
   - *Ko‘p qatorli sarlavha:* sarlavha 2–3 qatordan iborat bo‘lsa (masalan, birlashtirilgan «YaIM, mlrd so‘m»
     katagi ostida «2023», «2024» ustunlari), ustun nomlari yuqoridan pastga « / » bilan birlashtiriladi:
     «YaIM, mlrd so‘m / 2023», «YaIM, mlrd so‘m / 2024». Birlashtirilgan katakning nomi uning ostidagi har bir
     ustunga beriladi, bir xil qism takrorlanmaydi («Izoh / Izoh» emas, «Izoh»). Hisobotda «Sarlavha 2 qatordan
     iborat: …» qatori chiqadi. Dastur ikkinchi qatorni faqat u ma’lumot bo‘la olmasa sarlavha deb oladi
     (sonli qator, ustundagi qiymatni takrorlovchi matn ma’lumot bo‘lib qoladi); shubha bo‘lsa, birinchi qator
     sarlavha bo‘ladi va hisobotda birlashtirish qatori chiqmaydi.
     «Uzun formatga o‘tkazish» tanlansa, «YaIM / 2023» kabi ustunlar ham yil ustuni hisoblanadi: bitta umumiy
     sarlavha bo‘lsa qiymatlar «Qiymat» ustuniga, bir nechta («YaIM», «Aholi») bo‘lsa har biri o‘z ustuniga
     o‘tadi (har qatorda: hudud, yil, YaIM, Aholi).
   - *SIAT ma’lumotlari:* XLSX faylda **«Manba»** varag‘i bo‘lsa va unda «Manba» qatorida SIAT portali
     (`siat.stat.uz`), «Litsenziya» qatorida **CC BY 4.0** yozilgan bo‘lsa, dastur manbani yozib oladi.
     Tozalash hisobotining birinchi qatorida «Manba: … SIAT portali …» chiqadi, jadval nomi ostida esa manba,
     yuklab olingan sana, litsenziya (CC BY 4.0 havolasi bilan) va ko‘rsatkich kodlari ko‘rinadi. `demo/data/` dagi namoyish
     fayllari shunday tuzilgan. Manba faqat shu aniq yozuvdan olinadi, ustun nomlaridan taxmin qilinmaydi.
     «Manba» varag‘i yo‘q fayl oddiy «foydalanuvchi yuklagan fayl» bo‘lib qoladi. Bu imkoniyatdan oldin
     yuklangan fayllar uchun SIAT manbasini ko‘rsatish kerak bo‘lsa, faylni qayta yuklang.
   - *SIAT ko‘rsatkichlarini to‘g‘ridan-to‘g‘ri import qilish* — quyidagi
     [4.1-bo‘lim](#41-siat-korsatkichlarini-import-qilish).
2. Savolni o‘z so‘zingiz bilan yozing (3-band) yoki **Modelni o‘zim tanlayman** ni bosib, vositani o‘zingiz tanlang:
   - tavsifiy statistika;
   - korrelyatsiya;
   - OLS regressiya;
   - **Panel regressiya (FE/RE)**;
   - **Prognoz (ARIMA/ETS)**;
   - **Statsionarlik testi (ADF)**;
   - **Granger sababiyat testi**;
   - **VAR modeli**, **Impuls javob funksiyalari (IRF)**, **Johansen kointegratsiya testi** — bir nechta vaqt
     qatorining o‘zaro dinamikasi: [var-irf-kointegratsiya.md](var-irf-kointegratsiya.md);
   - **Prognoz xatosi dispersiyasi dekompozitsiyasi (FEVD)** va **Engle–Granger kointegratsiya testi** (2 ta
     qator) — o‘sha qo‘llanmada;
   - **Farqlar farqi (difference-in-differences)** — siyosat yoki islohot ta’sirini tajriba va nazorat guruhini
     oldin/keyin solishtirib baholash: [farqlar-farqi.md](farqlar-farqi.md);
   - **Foyda va rentabellik tahlili** — xo‘jalik yoki korxona foydasi, zarari, rentabelligi, 1 gektar va
     1 birlik hisobiga ko‘rsatkichlar, xarajatlar tarkibi, zararsizlik nuqtasi:
     [foyda-rentabellik.md](foyda-rentabellik.md).

   So‘ng **Hisoblash** tugmasini bosing.
   - *Panel:* «Obyekt» — hudud ustuni, «Vaqt» — yil ustuni, model — «Taqqoslash». Bu pooled, FE, RE va
     Hausman testini birga hisoblaydi. **Vaqt effektlari** belgilansa, ular barcha modellarga kiritiladi.
     Joriy narxlardagi ko‘rsatkichlar uchun bu tavsiya etiladi.
   - *Prognoz:* qiymat va yil ustunini tanlang. Dastur ARIMA va ETS modellarini oxirgi kuzatuvlarda
     solishtiradi va 95% ishonch oralig‘i bilan grafik chizadi.
     ARIMA da farqlash tartibi d (0 yoki 1) birlik ildiz testlari bilan tanlanadi: ADF (H0: birlik ildiz) va
     KPSS (H0: statsionar), ikkalasi ham konstanta bilan, 5% darajada. d = 0 faqat ikkala test ham qatorni
     statsionar deb ko‘rsatsa tanlanadi; testlar zid bo‘lsa yoki aniq xulosa bermasa — ehtiyotkor tanlov
     d = 1. Qator 10 kuzatuvdan qisqa bo‘lsa, testlar o‘tkazilmaydi va d = 1. So‘ng AIC faqat shu d dagi
     (p, q) modellar orasida solishtiriladi. Yakuniy model ARIMA bo‘lsa, natijada «ARIMA farqlash tartibi
     (d)», «d tanlash asosi» va ikkala testning statistikasi, p-qiymati va 5% kritik qiymati jadvali chiqadi.
     KPSS p-qiymati statsmodels jadvalida 0.01–0.1 oralig‘i bilan chegaralangan.
   - *Statsionarlik testi (ADF):* tekshiriladigan qatorlarni va yil ustunini tanlang. Dastur (statsmodels)
     Dickey–Fuller testini darajada va birinchi farqda hisoblaydi. Natijada p-qiymat, MacKinnon kritik
     qiymatlari va integratsiya tartibi (I(0), I(1) yoki «aniqlanmadi») chiqadi. Lag soni sukut bo‘yicha AIC
     bilan tanlanadi. Qisqa qatorda (masalan, 16 yillik ma’lumot) testning kuchi past — dastur buni yozib
     qo‘yadi.
   - *Granger sababiyat testi:* natija qatori (y), ehtimoliy sabab (x), yil ustuni va eng ko‘p lag sonini
     tanlang. Dastur F testini ikkala yo‘nalishda (x → y va y → x) hisoblaydi va har bir qatorning
     statsionarligini ADF bilan tekshiradi. Qatorlar statsionar bo‘lmasa, **Birinchi farqlar bilan
     hisoblash** ni belgilang. Granger natijasi bashorat ma’nosidagi bog‘liqlik: u haqiqiy sabab-oqibatni
     isbotlamaydi. To‘liq VAR modeli, impuls javoblari (IRF) va Johansen kointegratsiya testi — alohida
     vositalar ([var-irf-kointegratsiya.md](var-irf-kointegratsiya.md)), dispersiya dekompozitsiyasi (FEVD) va
     Engle–Granger testi ham. VECM va strukturaviy VAR (SVAR) hisoblanmaydi.
3. **AI bilan:** savolni yozish maydoniga o‘zbek tilida yozing. AI vositani tanlaydi, dastur hisoblaydi, AI esa
   natijani sharhlaydi. Sharh ostida raqamlar tekshiruvi ko‘rsatiladi. Natijada yo‘q raqam sariq rangda
   bo‘ladi.
   - Dastur sharhdagi xulosalarni ham hisob bilan solishtiradi: test xulosasi (H0 rad etildimi, nima aniqlandi)
     va koeffitsiyentning 5% darajadagi ahamiyati. Hisobga zid gap bo‘lsa, sharh ostida **«Hisob natijasiga
     zid gaplar»** bloki chiqadi: gap, unda nima deyilgani va hisobda nima chiqqani. Bu tekshiruv kalit so‘zlar
     bo‘yicha ishlaydi, shuning uchun ayrim xatolarni o‘tkazib yuborishi yoki to‘g‘ri gapni belgilab qo‘yishi
     mumkin. Ogohlantirish chiqsa, gapni jadval bilan solishtiring.
   - Sharh tekshiruvdan o‘tmasa (natijada yo‘q raqam yoki hisobga zid gap), AI uni topilgan kamchiliklar
     ro‘yxati bilan **bir marta** avtomatik qayta yozadi. Bu holat sharh ostida yozib qo‘yiladi. Qayta yozilgan
     matnda kamchilik ko‘proq bo‘lsa yoki qayta yozish bajarilmasa, birinchi matn qoladi. Tekshiruv mezoni
     o‘zgarmaydi: kamchilik qolsa, u ko‘rsatiladi.
   - Dastur AI rejasidagi ma’lum xatolarni o‘zi tuzatadi va reja ostida **reja tuzatildi** belgisi bilan
     ko‘rsatadi:
     - logarifm ustunidan (`ln_`, `log_`) yana logarifm olinmaydi;
     - prognozda vaqt ustuni bo‘sh bo‘lsa, yil ustuni qo‘yiladi;
     - panel ma’lumotida (obyekt × yil) OLS o‘rniga panel regressiya hisoblanadi.
     - farqlar farqi (DiD) panel ma’lumotida obyekt yoki vaqt ustuni bo‘sh bo‘lsa, ular qo‘yiladi (standart
       xatolar obyekt bo‘yicha klasterlanadi).
   - Real model sinovi: `docs/audit/2026-12-20-p0-ai-planning-real.md`.
   - O‘zgaruvchilar, vaqt effektlari va model turini o‘zingiz tanlashni istasangiz, vositani qo‘lda sozlang.
     So‘ng natija kartasidagi **AI sharhi** tugmasini bosing.

### 4.1 SIAT ko‘rsatkichlarini import qilish

O‘zbekiston Respublikasi Statistika agentligining SIAT portalidagi (<https://siat.stat.uz>) 3277 ta
ko‘rsatkichni faylsiz, to‘g‘ridan-to‘g‘ri ma’lumotlar to‘plami sifatida olish mumkin (ADR-019).

**Sahifada (3 harakat):** `Ma’lumot tahlili` → «Ma’lumotlar to‘plamlari» kartasidagi
**SIAT ko‘rsatkichlari (stat.uz)** bloki. Blok World Bank blokidan yuqorida va sukut bo‘yicha ochiq turadi
(qidiruvgacha u qisqa). Uni yopsangiz, shu brauzer buni eslab qoladi; sarlavhani bosib qayta ochasiz.

1. **Qidiring.** Qidiruv maydoniga ko‘rsatkich nomini yozing (kamida 2 harf yoki raqam). Natija yozishni
   to‘xtatgach o‘zi chiqadi, tugma bosish shart emas.
   - So‘zlar o‘zbekcha (lotin yoki kirill), ruscha yoki inglizcha nomlardan qidiriladi.
     `o‘`, `o'` va `oʻ` bir xil hisoblanadi.
   - Raqam (`246`) — ko‘rsatkich id si bo‘yicha; `2.01.02` — agentlik kodi bo‘yicha.
   - **Tez qidiruv** tugmalari (YaIM (hududlar), Aholi soni, Investitsiyalar, Ishsizlik, Iste’mol narxlari,
     Eksport, O‘rtacha ish haqi) faqat qidiruv maydonini to‘ldiradi. Ro‘yxatdagi hamma narsa SIAT katalogidan
     haqiqiy qidiruv natijasi.
   - Har bir natijada nom, davriylik, agentlik kodi, id, oxirgi yangilanish sanasi va **SIAT sahifasi**
     havolasi bor. Ko‘pi bilan 20 ta natija ko‘rsatiladi; ko‘p bo‘lsa, so‘rovni aniqlashtiring.
2. **Belgilang.** Kerakli ko‘rsatkich(lar)ni katakcha bilan belgilang (1–5 ta). Tanlanganlar pastda yorliq
   bo‘lib turadi: o‘lchov birligi, davr (masalan `2010–2026`) va hududlar soni bilan. `×` — olib tashlash.
   - Turli davriylikdagi ko‘rsatkichlar (masalan, yillik va choraklik) tanlansa, ogohlantirish chiqadi va
     import tugmasi o‘chadi: ular bitta jadvalga birlashtirilmaydi.
   - Hududsiz (toifalar bo‘yicha) ko‘rsatkich faqat bittadan olinadi; bu ham yozib qo‘yiladi.
3. **Import qilish (N)** tugmasini bosing. Yangi to‘plam ro‘yxatda **SIAT (stat.uz)** belgisi bilan paydo
   bo‘ladi va darhol tanlanadi (keyingi safar ham shu to‘plam ochiladi). Xato bo‘lsa, sababi o‘zbekcha
   chiqadi; **Qayta urinish** tugmasi o‘sha so‘rovni qayta yuboradi.

**Yillar va hududlar (ixtiyoriy)** — tanlangan ko‘rsatkichlar ostidagi yig‘ilgan qator. Sarlavhasida joriy
tanlov ko‘rinadi (sukut: «barcha yillar · barcha hududlar»):
- **Yildan / Yilgacha** — bo‘sh qoldirilsa, mavjud barcha davr olinadi.
- **Hududlar:** «Barcha hududlar» (14 hudud: Qoraqalpog‘iston Respublikasi, 12 viloyat va Toshkent shahri;
  respublika jami qatori olinmaydi), «Faqat O‘zbekiston Respublikasi (jami)» yoki «Hududlarni o‘zim tanlayman» (ro‘yxat birinchi
  tanlangan ko‘rsatkich bo‘yicha).

Blok ostida manba qatori turadi: «Manba: O‘zbekiston Respublikasi Statistika agentligi, SIAT portali ·
CC BY 4.0» (havolalar bilan). SIAT javob bermay, katalogning saqlangan nusxasi ko‘rsatilsa, sariq
ogohlantirish chiqadi.

**API orqali (xuddi shu amallar):**

1. `GET /api/datasets/siat/indicators?q=doimiy aholi` — qidiruv (id, nom, davriylik, holat, yangilanish,
   SIAT sahifasi).
2. `GET /api/datasets/siat/indicators/246` — o‘lchov birligi, birinchi va oxirgi davr, hududlar ro‘yxati
   (SOATO kodlari bilan) va agentlik izohi.
3. `POST /api/datasets/siat`, masalan:

   ```json
   {"indicators": [246, 2835], "year_from": 2015, "year_to": 2020}
   ```

   - Bir martada 1–5 ta ko‘rsatkich olinadi. Ular hudud va davr bo‘yicha bitta jadvalga birlashtiriladi.
   - `regions` berilmasa, 14 hudud olinadi (respublika qatori olinmaydi). Faqat respublika kerak bo‘lsa:
     `"regions": ["1700"]`. Ayrim hududlar: `"regions": ["1703", "1726"]` (SOATO kodlari 2-qadamda
     ko‘rinadi).
   - Yillar berilmasa, mavjud barcha davr olinadi.
   - Tuman va shahar darajasidagi qatorlar olinmaydi.

**Natija jadvali:**
- Hududiy ko‘rsatkich: `Hudud`, `Yil`, `siat_246`, … — panel regressiya uchun «Obyekt» = `Hudud`,
  «Vaqt» = `Yil`.
- Faqat respublika: `Yil`, `siat_246`, … — prognoz va vaqt qatori testlari uchun.
- Choraklik va oylik ko‘rsatkichlarda `Yil` o‘rniga `Davr` ustuni bo‘ladi: `2024-Q1` yoki `2024-01`.
  Yillik va choraklik ko‘rsatkichni bitta jadvalga birlashtirib bo‘lmaydi.
- Hududsiz tasniflagichli ko‘rsatkichlar (masalan, mahsulot guruhlari bo‘yicha eksport): `Kod`, `Toifa`,
  `Yil`, `siat_<id>`. Bunday ko‘rsatkich bittadan olinadi.
- Ustun izohida ko‘rsatkich nomi va o‘lchov birligi ko‘rsatiladi.

**Tozalash hisoboti** quyidagilarni yozadi:
- manba, litsenziya va olingan sana;
- bo‘sh qiymatlar va so‘ralgan davrda yo‘q yillar (ular to‘ldirilmaydi);
- olinmagan tuman qatorlari;
- agentlik izohi (masalan, «2026-yilgi aholi ro‘yxati asosida qayta hisoblangan»).

Qiymatlar SIAT faylidagidek qoladi.

**Manba va litsenziya:**
- SIAT ma’lumotlari **CC BY 4.0** litsenziyasida: manbani ko‘rsatish sharti bilan erkin foydalanish mumkin.
- Jadval ostida va DOCX hisobotda quyidagilar avtomatik yoziladi:
  - «O‘zbekiston Respublikasi Statistika agentligi, SIAT portali»;
  - litsenziya havolasi, ko‘rsatkich sahifalari va olingan sana.
- Sahifada import qilingan to‘plam ostida «SIAT ochiq JSON fayllaridan EconoAI orqali olingan» yozuvi va
  yig‘ilgan **API so‘rovlari** ro‘yxati (ma’lumot fayli havolasi) ham bor. Import paytida portal javob bermay,
  saqlangan nusxa ishlatilgan bo‘lsa, sariq ogohlantirish chiqadi.
- Adabiyotlar ro‘yxatiga SIAT portali qo‘shiladi.

**Internet bo‘lmasa:**
- Bir marta olingan ko‘rsatkich va katalog 24 soat keshda turadi.
- Portal javob bermasa, oxirgi saqlangan nusxa (30 kungacha) ishlatiladi. Hisobotda «Diqqat: SIAT hozir
  javob bermadi — oxirgi saqlangan nusxa ishlatildi» deb yoziladi va asl olingan sana ko‘rsatiladi.
- Nusxa umuman bo‘lmasa, xato chiqadi. Dastur raqamni hech qachon o‘zi to‘ldirmaydi.

## 5. Kutubxona, sharh va hisobot (`Kutubxona va hisobotlar`)

- **Kutubxona** (chapda, telefonda yuqorida):
  - qidiruvda saqlangan manbalar shu yerda;
  - **DOI bo‘yicha qo‘shish** orqali manbani to‘g‘ridan-to‘g‘ri qo‘shish mumkin;
  - iqtibos uslubi — **APA** (APA 7) yoki **GOST** (GOST R 7.0.100-2018) — o‘ngdagi tugmalar bilan tanlanadi;
  - ish ustiga kelganda chiqadigan belgilar bilan iqtibosdan nusxa olinadi yoki ish o‘chiriladi;
  - «Crossref javob bermadi» belgisi to‘liq ma’lumot olinmaganini va qidiruv natijasidagi ma’lumot
    ishlatilganini bildiradi.
- **AI adabiyotlar sharhi:**
  - 2–20 ta ishni belgilang, ro‘yxat ostidagi **N ta ish bo‘yicha adabiyotlar sharhi yozish** ni, so‘ng
    **Sharh yozish** ni bosing;
  - AI faqat shu manbalarning sarlavha va annotatsiyalaridan foydalanadi;
  - dastur quyidagilarni tekshiradi: ro‘yxatda yo‘q [n] belgisi, manbasiz uzun xatboshi, annotatsiyada yo‘q
    raqam va birorta ham iqtibos yo‘qligi;
  - sharh **Hisobotga qo‘shish** tugmasi bilan hisobotga o‘tadi.
- **Word hisobot** (o‘ngda, telefonda pastda):
  - sarlavhani yozing (muallif — **Muallif va qo‘shimchalar** ichida);
  - **Bo‘lim qo‘shish** orqali matn yoki tahlil natijasini (jadval, grafik va AI sharhi bilan) qo‘shing;
  - bo‘limni bossangiz, u ochiladi: sarlavhasi, matni va tartibi o‘zgartiriladi yoki o‘chiriladi;
  - so‘ng **Word yuklab olish** tugmasini bosing.

  Hujjatda quyidagilar bo‘ladi:
  - titul sahifa;
  - jadvallar va grafiklar (raqamlangan);
  - ma’lumot manbasi va «namuna» ogohlantirishi (agar namuna bo‘lsa);
  - tanlangan uslubdagi «Foydalanilgan adabiyotlar» ro‘yxati.

  Ishlatilgan dasturiy ta’minot (statsmodels, linearmodels), World Bank va SIAT ma’lumotlari ro‘yxatga
  avtomatik qo‘shiladi. Fayl Word va LibreOffice da ochiladi.
  SIAT ma’lumotlari CC BY 4.0 litsenziyasida, shuning uchun hisobotda manba to‘liq ko‘rsatiladi:
  - muallif va nom: «O‘zbekiston Respublikasi Statistika agentligi, SIAT portali»;
  - havola: <https://siat.stat.uz>;
  - litsenziya: CC BY 4.0, havolasi bilan;
  - fayldagi ko‘rsatkich kodlari va olingan sana;
  - «O‘zgartirishlar» qatori: fayl tozalangan va CSV ga o‘tkazilgan, kerak bo‘lsa uzun formatga o‘tkazilgan.
    Fayl tayyorlovchisining izohi ham shu qatorga qo‘shiladi.

## 6. Tadqiqot vositalari

**Vositalar** sahifasida tadqiqotning boshlang‘ich bosqichlari uchun to‘rtta vosita bor: «Mavzu tanlash»,
«Metodologiya va gipoteza», «Tavsiyalar» va «Chuqur tadqiqot». Hammasi uchun bitta qoida amal qiladi:

> **AI taklif qiladi, dastur hisoblaydi va tekshiradi.** AI usul, gipoteza va matnni taklif qiladi. Nashrlar
> soni, koeffitsiyent, p-qiymat va gipoteza xulosasini dastur hisoblaydi. AI yozgan matnni ham dastur
> tekshiradi: har bir [n] belgisi ro‘yxatdagi manbaga mosmi, har bir xatboshida manba bormi, raqamlar
> ma’lumotlarda bormi. Natija ustidagi ✓ qatorini ochib, tekshiruvni o‘qing; kamchilik topilsa, u ochiq ko‘rinadi.

**Tekshiruv natijasini qanday o‘qish kerak:**

| Tekshiruvda | Ma’nosi va nima qilish kerak |
|---|---|
| «Iqtiboslar tekshirildi…» / «Tekshirildi…» | barcha [n] (va «Natija») belgilari to‘g‘ri, har bir xatboshida dalil bor, raqamlar manbada bor. Bu matn **to‘g‘ri** degani emas — faqat dalilga bog‘langan degani |
| «Ro‘yxatda yo‘q manba raqami» | AI mavjud bo‘lmagan manbaga ishora qilgan — bu da’voni ishlatmang |
| «… ta xatboshida dalil yo‘q» | manbasiz da’vo — o‘zingiz tekshiring yoki olib tashlang |
| sariq raqam, «… yo‘q raqamlar (ishonmang)» | raqam ma’lumotlarda topilmadi — AI o‘ylab topgan bo‘lishi mumkin |
| «Matnda birorta ham iqtibos yo‘q» | matnni dalilga bog‘lab bo‘lmaydi — qayta urinib ko‘ring yoki kuchliroq model ishlating |
| «Matnda ishlatilmagan manbalar» | ogohlantirish emas, ma’lumot: bu manbalar matnda tilga olinmagan |

### 6.1 Mavzu tanlash

1. Maydonga yo‘nalishni o‘zbek tilida yozing, masalan: «O‘zbekiston hududlarida
   investitsiyalar va iqtisodiy o‘sish».
2. Ixtiyoriy sozlamalar (maydonning o‘zida):
   - **So‘nggi 10 yil** — nashrlar davri, boshqa boshlang‘ich yil tanlash mumkin;
   - **Kalit so‘zlar** — inglizcha, masalan, `regional investment economic growth Uzbekistan`. Yozilsa, AI so‘rov
     tuzmaydi va aynan shu so‘zlar ishlatiladi. Aniqroq natija uchun kalit so‘zlarni o‘zingiz yozish tavsiya etiladi.
3. Yuboring. Bajarilish bosqichlari ko‘rinadi: kalit so‘zlarni ajratish (AI) →
   nashrlar dinamikasi (OpenAlex) → eng ko‘p iqtibos olgan ishlar (OpenAlex) → mavzu takliflarini yozish (AI).

Natijada:
- **Nashrlar soni yillar bo‘yicha** (diagramma yoki jadval). Raqamlar OpenAlex bazasidan olinadi, manba va olingan
  vaqt ko‘rsatiladi. **Joriy yil «to‘liq emas»** deb belgilanadi: yil tugamagan, shuning uchun undagi kamayish
  qiziqish pasayganini bildirmaydi.
- **O‘zgarish** — oxirgi to‘liq yil va undan 5 yilgacha oldingi yil solishtiriladi. Foizni dastur hisoblaydi, AI emas.
- **Manbalar** — davrning eng ko‘p iqtibos olgan va so‘nggi 3 yildagi ishlari: DOI, iqtiboslar soni va
  **Saqlash** tugmasi bilan. Saqlangan manbalar keyin tavsiyalar va hisobotda ishlatiladi.
- **Mavzu takliflari (AI)** — 2–3 ta dolzarb muammo va 3–5 ta tadqiqot mavzusi. Har bir da’vo [n] orqali
  manbaga bog‘langan; [n] ni bossangiz, o‘sha manbaga o‘tasiz.
- Matn dastur tekshiruvidan o‘tmasa (manbasiz xatboshi, ro‘yxatda yo‘q [n] yoki manbada yo‘q raqam), AI uni
  topilgan kamchiliklar ro‘yxati bilan **bir marta** avtomatik qayta yozadi. Bu holat matn ostida yozib qo‘yiladi.
  Tekshiruv mezoni o‘zgarmaydi: qayta yozilgan matn ham o‘tmasa, u o‘tmagan deb ko‘rsatiladi.
- Scopus uchun so‘rov — faqat Scopus da qo‘lda ishlatish uchun matn, natija emas.

Mavzu taklifi — boshlang‘ich g‘oya. Mavzuni ilmiy rahbar bilan muhokama qiling va manbalarni o‘qib chiqing.

**Mavzudan metodologiyaga.** Har bir taklif qilingan mavzu ostida **Metodologiya tuzish →** tugmasi bor. Bosilsa,
«Metodologiya va gipoteza» ochiladi va mavzu savol maydoniga qo‘yiladi: kerak bo‘lsa tahrirlab, yuborasiz.

### 6.2 Metodologiya va gipoteza

1. Maydonga tadqiqot savolini yozing (kamida 10 belgi), masalan: «Hududlarda aholi jon boshiga
   investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?»
2. **Ma’lumot tanlang** — ixtiyoriy. Tanlansa, gipotezalar shu to‘plam ustunlariga moslanadi va ularni
   dasturda tekshirish mumkin bo‘ladi. Tanlanmasa, gipotezalar faqat matn bo‘lib qoladi.
3. Yuboring.

**Usullar katalogi** tugmasi 8 ta ekonometrik usul ro‘yxatini ochadi. Har bir usulning qachon qo‘llanishi,
kerakli ma’lumot va adabiyoti (DOI havolasi bilan; DOI lar Crossref orqali tekshirilgan) ko‘rsatiladi. Har bir
usulda belgi bor:
- **«EconoAI da hisoblanadi»** — usul platformada bor (vosita nomi yoziladi): tavsifiy statistika va korrelyatsiya,
  OLS (robust xatolar), panel FE/RE + Hausman, ARIMA/ETS prognoz, birlik ildiz testi (ADF), kointegratsiya
  (Johansen testi — `cointegration`, ikki qator uchun Engle–Granger testi — `engle_granger`), VAR va Granger testi
  (VAR modeli, IRF va FEVD — alohida vositalar), farqlar farqi (DiD — `did`, klassik 2×2 va ikki yo‘nalishli
  fixed effects; [farqlar-farqi.md](farqlar-farqi.md));
- **«EconoAI da hozircha yo‘q»** — katalogdagi barcha usullar hozir hisoblanadi; bu belgi kelajakda qo‘shiladigan,
  lekin hali hisoblanmaydigan usullar uchun saqlanadi (AI ularni tavsiya qilishi mumkin, hisobni esa boshqa
  dasturda bajarish kerak).

AI faqat katalogdan usul tanlaydi va nega mosligini 1–2 gapda izohlaydi. Usul tavsifi va adabiyotni AI yozmaydi,
ular katalogdan olinadi. Natijada yana 2–4 ta **tadqiqot savoli** va 2–4 ta **gipoteza** bo‘ladi. Katalogda yo‘q
usul yoki to‘plam ustunlariga mos kelmagan gipoteza chiqarib tashlanadi va alohida ro‘yxatda ko‘rsatiladi.

**H0 va H1.** Har bir gipoteza uchun dastur ikki farazni yozadi:
- **H0** (nol gipoteza): «x» ning «y» ga ta’siri yo‘q (β = 0);
- **H1** (muqobil gipoteza): «x» «y» ga ijobiy (β > 0) yoki salbiy (β < 0) ta’sir qiladi — kutilgan ishoraga qarab.

Har bir gipotezada natija (y), asosiy omil (x), nazorat o‘zgaruvchilari, kutilgan ishora va model (OLS yoki panel)
ko‘rsatiladi. **Ahamiyatlilik darajasi (α)** ni tanlang (0,01; 0,05; 0,1) va **Tekshirish** tugmasini bosing.
Dastur tanlangan vositani ishga tushiradi va asosiy omil koeffitsiyentini o‘qiydi:
- *OLS* — oddiy regressiya natijasi olinadi;
- *Panel* — pooled, FE va RE modellari va Hausman testi hisoblanadi. Hausman p < 0,05 bo‘lsa fixed effects (FE),
  aks holda random effects (RE) natijasi olinadi. Tanlov sababi natijada yoziladi.

**Xulosalar** (AI emas, dastur chiqaradi; p-qiymat ikki tomonlama):

| Xulosa | Qachon | Qanday tushunish kerak |
|---|---|---|
| **Gipoteza qo‘llab-quvvatlandi** | p < α va ishora kutilganidek | ma’lumotlar H1 ga mos keladi. Bu bog‘liqlik, sabab-oqibat isboti emas |
| **Rad etildi: ta’sir teskari ishorali va ahamiyatli** | p < α, ishora teskari | ta’sir bor, lekin kutilgan yo‘nalishda emas — modelni va nazariyani qayta ko‘ring |
| **Tasdiqlanmadi: ta’sir statistik ahamiyatsiz** | p ≥ α | H0 rad etilmaydi. Bu «ta’sir yo‘q» degani emas: kuzatuvlar kam bo‘lishi yoki model noto‘g‘ri bo‘lishi mumkin |
| **Baholanmadi** | koeffitsiyent natijada topilmadi | gipoteza parametrlarini tekshiring |

Tekshiruv natijasi tahlil natijasi sifatida saqlanadi: uni **Ma’lumot tahlili** sahifasida ochish, «Tavsiyalar»
bo‘limida va DOCX hisobotda ishlatish mumkin.

### 6.3 Tavsiyalar

1. Maydondagi tugmadan **tahlil natijasini** tanlang: «Ma’lumot tahlili» sahifasidagi hisob yoki gipoteza testi natijasi. Eng
   yangi natija oldindan tanlangan bo‘ladi — boshqasi kerak bo‘lsa, ro‘yxatdan almashtiring.
2. Ixtiyoriy: **Masala** (masalan, «Hududlarda investitsiya samaradorligini qanday oshirish mumkin?») va
   kutubxonadan 10 tagacha **manba**.
3. Yuboring.

AI uch qismli matn yozadi: «Asosiy xulosa», «Tavsiyalar» (3–5 ta band) va «Cheklovlar». Matndagi belgilar:
- **Natija** — dastur **hisoblagan** tahlil natijasiga tayanadi (bosilsa, natija ochiladi; Word da `[Natija]`);
- **[n]** — kutubxonadan tanlangan n-manbaga tayanadi (manbalar ro‘yxati matn ostida).

Dastur tekshiradi: har bir xatboshi va har bir tavsiya bandida «Natija» yoki [n] bormi, [n] ro‘yxatga mosmi va har
bir raqam natija, manbalar annotatsiyasi yoki masala matnida bormi. Bundan tashqari, matn hisob natijasiga zid
bo‘lmasligi kerak: masalan, 5% darajada ahamiyatsiz koeffitsiyent «ahamiyatli» yoki «ta’siri aniqlangan» deb
yozilmasligi kerak (bunday gap tekshiruvdan o‘tmaydi). Manba tanlanmasa, tavsiyalar faqat hisob natijasiga
tayanadi. Ma’lumotlar to‘plami maxfiy bo‘lsa, faqat lokal model ishlatiladi. Tekshiruvdan o‘tmagan matnni AI
kamchiliklar ro‘yxati bilan bir marta avtomatik qayta yozadi. Ko‘rsatilgan tekshiruv natijasi ekrandagi yakuniy
matnga tegishli.

AI tavsiyalari — qaror emas, natija va manbalardan kelib chiqqan taklif. Regressiya sababiyatni isbotlamaydi.

### 6.4 Chuqur tadqiqot

Chuqur tadqiqot bitta savol bo‘yicha manbalarga asoslangan qisqa sharh tayyorlaydi:
1. Savolni yozasiz (10–1000 belgi), masalan: «O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga qanday
   ta’sir qiladi?» Yuborilgach, sahifani yopsangiz ham ish davom etadi.
2. AI savolning asosiy mavzusini ajratadi, uni 2–4 ta kichik savolga bo‘ladi va har biri uchun inglizcha qidiruv
   so‘rovini tuzadi.
3. Dastur mavzuning o‘zi va har bir kichik savol bo‘yicha ilmiy bazalarda qidiradi. Faqat annotatsiyasi bor va
   mavzuni tilga olgan ishlar olinadi (har bir savolga 5 tagacha), so‘ralgan hudud va O‘zbekiston haqidagilari
   birinchi turadi, takrorlar olib tashlanadi, manbalar [1..n] raqamlanadi. Mos ish bo‘lmasa, bo‘lim yozilmaydi.
4. AI har bir kichik savolga bo‘lim, so‘ng kirish va xulosa yozadi — faqat berilgan manbalar asosida.
5. Dastur har bir qismni tekshiradi (iqtiboslar, manbasiz xatboshi, raqamlar). Tekshiruvdan o‘tmagan qismlar
   kamchiliklar ro‘yxati bilan AI ga qaytariladi va **2 martagacha** qayta yoziladi.

Savolda viloyat aytilsa (masalan, «Andijon viloyati misolida»), hisobot boshida **rasmiy ko‘rsatkichlar jadvali**
chiqadi: SIAT (stat.uz) dagi oxirgi yil, 5 yil oldingi qiymat, 14 hudud ichidagi o‘rni yoki respublikadagi ulushi.
Jadvalni AI emas, dastur tuzadi. Viloyat haqida ilmiy maqola topilmasa yoki kam bo‘lsa, bu ham boshida yoziladi.
Tekshiruv havola va raqam manbada borligini ko‘radi. Gap manbadagi fikrga mosligini asl maqoladan o‘zingiz tekshiring.

Tadqiqot fon rejimida bajariladi: lokal modelda (GPU siz, CPU da) **bir necha daqiqadan ko‘proq** davom etadi.
Bajarilish bosqichi (reja, qidiruv, yozish, tekshiruv, qayta yozish) va manbalar soni yo‘l-yo‘lakay ko‘rinadi.
Natijada har bir qism o‘z tekshiruvi bilan beriladi. 2 marta qayta yozilgandan keyin ham iqtibossiz qolgan
xatboshi yakuniy matndan **olib tashlanadi** (har bir da’vo manbaga bog‘lanishi shart) va natijada
«… ta xatboshi olib tashlandi» degan ogohlantirish chiqadi; qism faqat iqtiboslisi qolsagina shu tarzda
tuzatiladi. Boshqa sabab bilan (masalan, manbada yo‘q raqam) tekshiruvdan o‘tmagan qism shunday
belgilanib qoladi — u «tasdiqlangan» deb ko‘rsatilmaydi. Har bir manbada DOI yoki havola va qaysi bazadan
olingani bor.

Cheklovlar: bir vaqtda ko‘pi bilan 2 ta tadqiqot; savol tashqi ilmiy bazalarga yuboriladi, shuning uchun unda
shaxsiy ma’lumot (JSHSHIR, pasport, telefon) bo‘lsa, so‘rov rad etiladi. Tadqiqotni DOCX hisobotga bo‘lim
sifatida qo‘shish mumkin: natija ostidagi **«Hisobotga qo‘shish»** tugmasi «Kutubxona va hisobotlar» sahifasini shu bo‘lim
bilan ochadi (manbalar adabiyotlar ro‘yxatiga APA yoki GOST da qo‘shiladi).

Javob uzunligi chegarasida uzilib qolgan qism tekshiruvdan o‘tmagan deb belgilanadi va qayta yoziladi; qayta
yozilgandan keyin ham uzilgan bo‘lsa, oxirgi to‘liq gapgacha qisqartiriladi va natijada ogohlantirish chiqadi.

## 7. Muhim cheklovlar

- AI matni xato bo‘lishi mumkin. Da’volarni asl manbadan tekshiring. Sariq belgilangan raqam va iqtiboslarga
  alohida e’tibor bering.
- Kichik lokal model (masalan, `qwen2.5:0.5b`) faqat texnik sinov uchun. Uning o‘zbekcha matni sifatsiz
  bo‘lishi mumkin. Namoyish uchun kuchliroq lokal model (`.env` dagi `LLM_OLLAMA_MODEL`) tavsiya etiladi.
  GPU siz u sekin ishlaydi: masalan, sharh bir necha daqiqadan 15 daqiqagacha olishi mumkin.
- Bulut modellari sukut bo‘yicha o‘chiq (`LLM_CLOUD_ENABLED=false`). Maxfiy ma’lumot hech qachon bulutga
  yuborilmaydi.
- Scopus funksiyasi API kaliti va obuna tasdiqlanmaguncha ishlamaydi.
- **Tadqiqot vositalari:**
  - Farqlar farqi (DiD) klassik 2×2 va ikki yo‘nalishli fixed effects ko‘rinishida hisoblanadi; bosqichma-bosqich
    joriy etish uchun Callaway–Sant’Anna usuli va event-study **yo‘q** ([farqlar-farqi.md](farqlar-farqi.md)).
  - OpenAlex dagi nashrlar soni tanlangan kalit so‘zlarga bog‘liq: boshqa so‘zlar boshqa son beradi. Bu sohadagi
    barcha nashrlar soni emas, taxminiy ko‘rsatkich. Joriy yil soni to‘liq emas.
  - Mavzu takliflari faqat OpenAlex dagi eng ko‘p iqtibos olgan ishlarga tayanadi; o‘zbek tilidagi va
    OpenAlex da yo‘q ishlar hisobga olinmaydi.
  - Kichik lokal modellar zaifroq matn yozadi: iqtibos tushib qoladi, raqam xato bo‘ladi. Dastur tekshiruvi buni
    belgilaydi, lekin matnni o‘zi tuzatmaydi.
  - AI taklif qilgan panel gipotezalari vaqt effektlarisiz tekshiriladi (API da `time_effects` bilan yoqiladi,
    veb sahifada hozircha tugma yo‘q). Joriy narxlardagi ko‘rsatkichlar (umumiy o‘sish va inflyatsiya) uchun natija
    «Ma’lumot tahlili» dagi vaqt effektli modeldan farq qilishi mumkin — muhim xulosani o‘sha yerda vaqt
    effektlari bilan ham tekshiring.
  - Gipoteza xulosasi faqat bitta koeffitsiyentning ishorasi va p-qiymatiga qaraydi; model to‘g‘riligini
    (tanlangan o‘zgaruvchilar, endogenlik, statsionarlik) tadqiqotchi o‘zi baholaydi.
  - Holat: barcha imkoniyatlar soxta model bilan avtomatik testlangan. Mavzu, metodologiya, gipoteza testi,
    tavsiyalar va chuqur tadqiqot lokal `gemma4:e4b` (CPU) bilan namoyish skriptida 2 marta o‘tgan
    (`docs/audit/2026-12-19-stage5-verification.md`). Web sahifalar haqiqiy server bilan brauzerda
    **sinalmagan** (faqat mock bilan).
  - Chuqur tadqiqot CPU da 26–46 daqiqa oladi. Model ba’zan kirish qismini juda uzun yozadi: u uzilsa,
    tekshiruvdan o‘tmagan deb belgilanadi.

## 8. Muammo bo‘lsa

| Belgi | Sabab va yechim |
|---|---|
| «Til modeli hozir mavjud emas» | Ollama ishlamayapti yoki model yuklanmagan: `docker compose exec ollama ollama pull <model>` |
| Hujjat (PDF/DOCX) uzoq vaqt «navbatda» | Worker ishlamayapti: `docker compose ps`, `docker compose logs worker` |
| Qidiruvda manba «xato» holatida | Tashqi API vaqtincha javob bermayapti yoki limitga yetilgan; birozdan keyin qayta urinib ko‘ring |
| XLSX dagi kerakli varaq o‘qilmadi | Faqat birinchi varaq o‘qiladi; ma’lumotni birinchi varaqqa qo‘ying |
| «OpenAlex hozir javob bermayapti» / «so‘rovlar limiti tugadi» | Internet yoki OpenAlex vaqtincha ishlamayapti; birozdan keyin qayta urinib ko‘ring |
| «Bu kalit so‘zlar bo‘yicha OpenAlex da ish topilmadi» | Inglizcha kalit so‘zlarni kengroq yozing (kamroq so‘z) |
| «Model javobidan metodologiya rejasini ajratib bo‘lmadi» | Model JSON formatida javob bera olmadi; qayta urinib ko‘ring yoki kuchliroq model ishlating |
| «Bir vaqtda eng ko‘pi 2 ta chuqur tadqiqot bajariladi» | Avvalgi tadqiqotlar tugashini kuting |
