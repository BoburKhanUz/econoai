# Foyda va rentabellik tahlili

Bitta xo‘jalik, fermer xo‘jaligi yoki korxonaning foydasi, zarari va rentabelligi. Barcha raqamlarni dastur
hisoblaydi. AI faqat savolga mos ustunlarni tanlaydi, natijani tushuntiradi va maslahat yozadi. Formulalar va
qarorlar: [ADR-025](../decisions/ADR-025-profitability.md).

## Ma’lumot qanday bo‘lishi kerak
CSV yoki XLSX fayl. Har bir qator — bitta mahsulot (ekin), bitta yil yoki ikkalasi. Masalan:

| yil | ekin | maydon_ga | hosil_t | tushum | urug | ogit | yoqilgi | ish_haqi | ijara |
|---|---|---|---|---|---|---|---|---|---|

Ustunlar:
- **Daromad** (sotishdan tushum) — majburiy.
- **Xarajat ustunlari** — majburiy, kamida bitta. Jami xarajat ularning yig‘indisi.
  - Jami xarajat ustuni bo‘lsa, faqat shuni tanlang. Uni tarkibiy xarajatlar bilan birga tanlasangiz, dastur
    xato beradi: aks holda xarajat ikki marta hisoblanardi.
- **Mahsulot, ekin yoki bo‘lim** — ixtiyoriy.
- **Yil yoki davr** — ixtiyoriy.
- **Maydon, gektar** — ixtiyoriy, 1 gektar hisobiga ko‘rsatkichlar uchun.
- **Ishlab chiqarish hajmi** (tonna, dona) — ixtiyoriy: tannarx, o‘rtacha narx, zararsizlik nuqtasi uchun.
- **Doimiy xarajatlar** (ijara, amortizatsiya) — ixtiyoriy, xarajat ustunlari ichidan. Qolganlari
  o‘zgaruvchan (hajmga mutanosib) deb olinadi.

Pul birligi qanday bo‘lsa, shunday qoladi (so‘m yoki ming so‘m): dastur uni o‘zgartirmaydi. Xo‘jalik
ma’lumotlari maxfiy bo‘lsa, yuklashda **«Maxfiy»** belgisini qo‘ying: unda faqat lokal model ishlaydi.

## Qanday ishlatiladi
1. **Ma’lumot tahlili** sahifasida faylni yuklang.
2. AI yordamchisiga savol yozing, masalan:
   - «Xo‘jaligimning foydasi va rentabelligi qanday? Qaysi ekin zarar ko‘ryapti?»
   - «Har bir ekin bo‘yicha 1 gektar hisobiga foyda va xarajatlar tarkibini hisoblang.»
   - «Ekinlar bo‘yicha zararsizlik nuqtasi qancha? Ijara — doimiy xarajat.»

   Yoki vositani qo‘lda tanlang: **Foyda va rentabellik tahlili**, so‘ng ustunlarni belgilang.
3. Natija hisobotga (DOCX) qo‘shiladi. **Tadqiqot yordamchisi → Tavsiyalar** bo‘limi shu natija va
   kutubxonadagi manbalar asosida tavsiya yozadi.

## Natijada nima bo‘ladi
- **Jami:** daromad, jami xarajat, foyda (zarar), xarajat va sotish rentabelligi. Maydon yoki hajm tanlangan
  bo‘lsa, 1 gektar va 1 birlik hisobiga ko‘rsatkichlar ham.
- **Mahsulotlar bo‘yicha** (eng foydalisidan boshlab), **davrlar bo‘yicha** (foyda o‘zgarishi, daromad va
  xarajat o‘sishi, %) va **mahsulot × davr**. Birinchi davrdan oxirgisigacha daromad va xarajat o‘zgarishi
  solishtiriladi va qaysi biri tezroq o‘sgani yoziladi.
- **Xarajatlar tarkibi:** har bir modda va uning jami xarajatdagi ulushi, jami va har bir mahsulot bo‘yicha.
- **Zararsizlik nuqtasi:**
  - qatorlar: doimiy xarajat, birlik o‘zgaruvchan xarajati, narx, marjinal daromad, zararsizlik hajmi, haqiqiy
    hajm, moliyaviy mustahkamlik zaxirasi;
  - yil ustuni bo‘lsa, faqat oxirgi yil bo‘yicha hisoblanadi.
- **Izohlar:**
  - zarar ko‘rgan mahsulotlar va yillar, jumladan umuman foydali, lekin biror yili zarar ko‘rgan mahsulot;
  - eng katta xarajat moddasi;
  - hisobga olinmagan qatorlar.
- **Grafik:** foyda (zarar) mahsulotlar yoki davrlar bo‘yicha (zarar qizil), yoki xarajatlar tarkibi.

## Formulalar
- foyda = daromad − jami xarajat;
- xarajat rentabelligi, % = foyda / jami xarajat × 100;
- sotish rentabelligi, % = foyda / daromad × 100;
- tannarx = jami xarajat / hajm; o‘rtacha narx = daromad / hajm;
- zararsizlik hajmi = doimiy xarajat / (narx − birlik o‘zgaruvchan xarajati);
- moliyaviy mustahkamlik zaxirasi, % = (hajm − zararsizlik hajmi) / hajm × 100.

Har bir mahsulot va davr uchun *yig‘indilar nisbati* olinadi (masalan, ikki yillik foyda / ikki yillik
xarajat), qatorlar foizlarining o‘rtachasi emas.

Yil ustuni bilan birga maydon ham tanlansa, mahsulot va jami qatorlarida maydon yillar bo‘yicha qo‘shiladi
(gektar × yil). Shuning uchun 1 gektar hisobiga ko‘rsatkich bir yilga o‘rtacha bo‘ladi.

## AI sharhi tekshiruvi
Sharhdagi har bir raqam natija bilan solishtiriladi. Quyidagi holatlarni dastur belgilaydi va AI matnni bir
marta qayta yozadi:
- bitta mahsulot, yil yoki butun xo‘jalik foyda ishorasiga zid ravishda «zarar ko‘rgan» yoki «foyda keltirgan»
  deb yozilsa;
- raqam boshqa ko‘rsatkich nomi bilan yozilsa (narx «xarajat» deb, 1 tonna hisobidagi qiymat «1 gektar» deb);
- matnda statistik test («H0», «p-qiymat», «rad etildi») bo‘lsa — rentabellik hisobida test yo‘q.

Quyidagi gaplar tekshirilmaydi, noto‘g‘ri belgi chiqmasin deb:
- inkor gaplar («zarar ko‘rmagan»);
- shart yoki tavsiya gaplari («zararni kamaytirish kerak»);
- ikki mahsulot bir gapda bo‘lsa;
- ikkala xulosa bir gapda bo‘lsa.

Ularni jadvaldan o‘zingiz solishtiring.

## Cheklovlar
- Dastur buxgalteriya hisobini tekshirmaydi: daromad va xarajatlar to‘g‘ri yozilgan deb olinadi. Soliq,
  subsidiya va kredit foizi ham, alohida xarajat yoki daromad ustuni sifatida berilmasa, hisobga olinmaydi.
- Doimiy va o‘zgaruvchan xarajatni dastur o‘zi ajratmaydi. Zararsizlik nuqtasi o‘zgaruvchan xarajat hajmga
  mutanosib degan taxminga tayanadi.
- Hosildorlik yoki narx me’yorlari bilan solishtirish yo‘q: dasturda me’yor ma’lumotlari yo‘q. AI ularni o‘ylab
  topmasligi kerak (sharh qoidasi). Bunday solishtirish uchun manbani kutubxonaga qo‘shing va **Tavsiyalar**
  bo‘limidan foydalaning.
