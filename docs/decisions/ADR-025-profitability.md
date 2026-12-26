# ADR-025: Foyda va rentabellik tahlili — `profitability` vositasi (B modul, mikro tahlil)

**Holat:** Qabul qilingan (backend `app/analysis/profitability.py`; web — `ToolForm`, `uz.ts` `analysisProfit`
bloki).

**Sana:** 2026-12-26

## Kontekst
- Foydalanuvchi so‘rovi: bitta xo‘jalik yoki korxona ma’lumotini kiritib, foyda, zarar va rentabellikni
  hisoblash, so‘ng rivojlantirish uchun maslahat olish. Bu B modul doirasida: mikro tahlil va dalilga asoslangan
  tavsiyalar. Uchinchi modul emas.
- Shu kungacha ko‘rsatkichlar dinamikasi, regressiya va prognoz bor edi, lekin foyda va rentabellik hisobi yo‘q
  edi.
- 10-qoida: raqamni LLM hisoblamaydi. Shuning uchun foyda va rentabellik deterministik vosita bo‘lishi kerak:
  LLM faqat vositani va ustunlarni tanlaydi, natijani sharhlaydi.
- Yangi dependency yo‘q: faqat pandas.

## Qaror
1. **Alohida `profitability` vositasi** registrda (`tools.py`). AI rejalashtiruvchisi uni savoldagi «foyda»,
   «zarar», «rentabellik», «tannarx», «xarajat tarkibi» so‘zlari bo‘yicha tanlaydi.

   Haqiqiy model sinovida (2026-12-26, birinchi raund) reja xatolari topildi. Ular uchun deterministik
   tuzatishlar qo‘shildi, har biri foydalanuvchiga ko‘rsatiladi:
   - **D6:** hajm ustuni («hosil_t») daromad deb tanlansa va jadvalda bitta pul daromadi ustuni («tushum»,
     «daromad», «sotuv») bo‘lsa, daromad shu ustunga almashtiriladi; hajm ustuni `output` bo‘ladi. Pul daromadi
     ustuni ikkita yoki undan ko‘p bo‘lsa, noaniq — tuzatilmaydi.
   - `fixed_costs` bitta nom yoki `null` bo‘lib kelsa, ro‘yxatga aylantiriladi.
   - `costs` da yo‘q doimiy xarajat `costs` ga qo‘shiladi.

2. **Parametrlar:**
   - `revenue` — daromad (sotishdan tushum) ustuni;
   - `costs` — 1–20 ta xarajat ustuni, jami xarajat ularning yig‘indisi;
   - ixtiyoriy: `group` (mahsulot, ekin yoki bo‘lim), `time` (yil yoki davr), `area` (gektar), `output` (tonna,
     dona);
   - `fixed_costs` — `costs` ichidan doimiy xarajatlar; zararsizlik nuqtasi uchun kerak va `output` talab
     qiladi.

3. **Formulalar.** Har bir darajada (jami, mahsulot, davr, mahsulot × davr) *yig‘indilar nisbati* olinadi,
   qatorlar bo‘yicha nisbatlarning o‘rtachasi emas:
   - foyda = daromad − jami xarajat; manfiy foyda — zarar;
   - xarajat rentabelligi = foyda / jami xarajat × 100;
   - sotish rentabelligi (rentabellik normasi) = foyda / daromad × 100;
   - 1 gektar hisobiga: daromad, xarajat va foyda;
   - 1 birlik hisobiga: tannarx = xarajat / hajm, o‘rtacha narx = daromad / hajm, foyda / hajm;
   - xarajatlar tarkibi: har bir modda summasi va jami xarajatdagi ulushi (%), jami va mahsulot bo‘yicha;
   - davrlar: yillik o‘sish va birinchi davrdan oxirgisigacha daromad va xarajat o‘zgarishi, qaysi biri tezroq
     o‘sgani izohda yoziladi;
   - zararsizlik nuqtasi:
     - zararsizlik hajmi = doimiy xarajat / (narx − birlik o‘zgaruvchan xarajati);
     - moliyaviy mustahkamlik zaxirasi = (hajm − zararsizlik hajmi) / hajm × 100;
     - `time` berilsa, faqat oxirgi davr bo‘yicha hisoblanadi (yillar yig‘indisi joriy holatni ko‘rsatmaydi);
     - narx birlik o‘zgaruvchan xarajatidan yuqori bo‘lmasa, zararsizlik nuqtasi yo‘q deb yoziladi.

   Foizlar foizda saqlanadi (23.5 — 23.5%), kasrda emas. Shuning uchun kasrni foiz deb yozish tekshiruvi
   (`2026-12-26-fraction-percent.md`) bu ustunlarga tegmaydi.

4. **Ma’lumot tekshiruvi:**
   - daromad, xarajat, maydon yoki hajmda manfiy qiymat bo‘lsa — xato, jim tuzatish yo‘q;
   - bo‘sh qiymatli qator hisobga olinmaydi va izohda aytiladi;
   - xarajat ustunlaridan biri qolganlarining yig‘indisiga teng bo‘lsa (jami ustun tarkibiy ustunlar bilan
     birga tanlangan) — ikki marta hisoblanmasligi uchun xato;
   - bitta qator ham yetadi: bitta xo‘jalikning bir yillik hisoboti bo‘lishi mumkin.

5. **Pul birligi o‘zgartirilmaydi.** Dastur so‘m va ming so‘mni ajrata olmaydi; izohda aytiladi.

6. **Sharh qoidasi va tekshiruv:**
   - `RULE_PROFITABILITY` (faqat shu vosita natijasida) — raqamlarni jadvaldan olish, `*_pct` foizda ekanini
     bilish, manfiy foydani «zarar» deyish; tavsiyada natijada yo‘q narx, hosildorlik yoki me’yorni o‘ylab
     topmaslik.
   - `claims._profit_findings` — bitta mahsulot, davr yoki butun xo‘jalikni foyda ishorasiga zid ravishda
     «zarar ko‘rgan» yoki «foyda keltirgan» deyish belgilanadi.
   - Inkor, shart yoki tavsiya gaplari, ikki mahsulotli gaplar va ikkala xulosa bitta gapda bo‘lsa — gap
     tekshirilmaydi.
   - Raqamlar odatdagi raqam tekshiruvidan o‘tadi.
   - Rentabellik natijasida statistik test yo‘q: sharhda statistik qoidalar (H0, p-qiymat) berilmaydi, matndagi
     test tili (`PROFIT_NO_TEST`) belgilanadi.
   - `PROFIT_MEASURE` — raqam boshqa ko‘rsatkich nomi bilan yozilsa belgilanadi (narx «xarajat» deb, 1 tonna
     qiymati «1 gektar» deb).
   - Haqiqiy model sinovi: `docs/audit/2026-12-26-profitability.md`.

7. **Grafik:** foyda (zarar) mahsulotlar bo‘yicha; mahsulot ustuni bo‘lmasa davrlar bo‘yicha; ikkalasi ham
   bo‘lmasa xarajatlar tarkibi. Zarar qizil rangda, belgisi va qiymati bilan. Bitta xarajat ustuni bo‘lsa,
   grafik yo‘q.

## Rad etilgan variantlar
- **LLM foyda va rentabellikni o‘zi hisoblashi** — 10-qoidaga zid. Lokal model foizni 100 marta xato yozgan
  holat ham qayd etilgan.
- **Qatorlar bo‘yicha rentabellikning o‘rtachasi** — kichik va katta qatorlarni teng tortadi; buxgalteriya
  hisobida yig‘indilar nisbati olinadi.
- **Doimiy va o‘zgaruvchan xarajatni avtomatik ajratish** — ustun nomidan taxmin qilish xato beradi; foydalanuvchi
  (yoki AI rejasi) `fixed_costs` ni aniq tanlaydi, taxmin izohda aytiladi.

## Oqibatlar
- Yangi vosita barcha ro‘yxatlarga qo‘shildi: registr, kontrakt testi, DOCX yorliqlari, web `ToolName` va forma.
- Usullar katalogiga (`methods_kb.py`) yozuv qo‘shilmadi: u Crossref da tekshirilgan metodologik manba talab
  qiladi. Manba tanlanguncha metodologiya yordamchisi bu vositani taklif qilmaydi.
- Tavsiyalar (B10) mavjud mexanizm bilan ishlaydi: tavsiya faqat hisob natijasiga ([R]) va kutubxonadagi
  manbalarga ([n]) tayanadi.
