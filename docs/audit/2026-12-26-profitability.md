# Foyda va rentabellik vositasi: haqiqiy model sinovi (2026-12-26)

Vosita va qarorlar: [ADR-025](../decisions/ADR-025-profitability.md). Foydalanuvchi qo‘llanmasi:
[foyda-rentabellik.md](../user-guide/foyda-rentabellik.md).

## Qanday sinaldi
- **Skript:** [`probes/profitability_probe.py`](probes/profitability_probe.py) — AI yordamchisining to‘liq
  yo‘li: reja, vosita, sharh, raqam va xulosa tekshiruvi, bitta avtomatik qayta yozish.
- **Model va muhit:** `gemma4:e4b`, Ollama, CPU (bulut konteyneri). GPU noutbukda sinalmagan.
- **Ma’lumot:** deterministik **TEST** xo‘jaligi, haqiqiy emas:
  - 4 ekin (bug‘doy, paxta, sabzavot, bog‘), 2021–2024 yillar, ming so‘m;
  - ijara — gektariga 1200, doimiy xarajat;
  - paxta 2023–2024 yillari zarar ko‘radi.

  Sarlavha: «Sinov: xo‘jalik daromad va xarajatlari, ming so‘m (namuna, faqat test)».
- **Savollar:**
  - p1 — foyda va rentabellik, qaysi ekin zarar ko‘ryapti;
  - p2 — 1 gektar hisobiga foyda va xarajatlar tarkibi, rivojlantirish;
  - p3 — zararsizlik nuqtasi, ijara doimiy xarajat;
  - p4 — yillar bo‘yicha foyda, xarajatlar daromaddan tezroq o‘syaptimi.
- **To‘liq natijalar:** [`logs/2026-12-26-profitability/`](logs/2026-12-26-profitability/). `probe-*.log`
  fayllarida qisqa qator, `*-p*.json` fayllarida reja, to‘liq natija, sharh matni va tekshiruvlar.

## Natijalar raundlar bo‘yicha

| Raund | Kod holati | p1 | p2 | p3 | p4 |
|---|---|---|---|---|---|
| a | birinchi versiya | vosita tanlandi, lekin **daromad = «hosil_t» (tonna)** | reja rad etildi: `fixed_costs` ro‘yxat emas | reja rad etildi: «ijara» `costs` da yo‘q | daromad = «hosil_t» (tonna) |
| b | D6 + `fixed_costs` tuzatishlari | to‘g‘ri reja; matnda **o‘ylab topilgan «H0 rad etildi»** | to‘g‘ri reja; o‘ylab topilgan H0 va `p = 1.18e-16`; **narx «xarajat» deb**, 1 birlik qiymati «1 gektar» deb | to‘g‘ri reja (ijara `costs` ga qo‘shildi); o‘ylab topilgan H0 | to‘g‘ri reja; 2023 **daromad o‘sishi xarajat o‘sishi deb** yozildi |
| c | statistik qoidalarsiz sharh, ko‘rsatkich va test tekshiruvi | toza | 4 ta ko‘rsatkich almashuvi topildi → qayta yozildi, yakunda 0 | toza | toza, lekin «xarajat tezroq o‘syaptimi» savoliga «xulosa qilib bo‘lmaydi» deb javob |
| d | birinchi → oxirgi davr solishtiruvi | toza | — | — | «daromad +20.26%, xarajat +17.89%… xarajatlar sekinroq o‘sgan» — to‘g‘ri |

Barcha raundlarda yakuniy matnda tasdiqlanmagan raqam qolmadi (`unverified=[]`). Bundan bitta istisno — b-p2:
o‘ylab topilgan `1.18e-16`. Bu tuzatishdan oldingi holat.

### a raundida topilgan reja xatolari
1. **Tonna daromad deb olindi (p1, p4).** Model «tushum» o‘rniga «hosil_t» ni daromad deb tanladi. Hisob
   to‘g‘ri bajarilgan bo‘lardi, lekin ma’nosiz: «foyda» = tonna − so‘m. Tekshiruvlar buni ushlamaydi, chunki
   raqamlar natijaga mos.
   - **Tuzatish — D6 (`assistant.adjust_plan`):** daromad hajm nomli ustun bo‘lsa va jadvalda bitta pul daromadi
     ustuni bo‘lsa, daromad shu ustunga almashtiriladi; hajm ustuni `output` bo‘ladi. Foydalanuvchiga
     ko‘rsatiladi.
   - Vosita tavsifida ham aytildi: «revenue — pul ko‘rinishidagi daromad, hosil yoki hajm EMAS».
2. **`fixed_costs` bitta nom bo‘lib keldi (p2).** Endi ro‘yxatga aylantiriladi, `null` bo‘sh ro‘yxat bo‘ladi.
3. **Doimiy xarajat `costs` da yo‘q (p3).** Endi `costs` ga qo‘shiladi va ko‘rsatiladi.

### b raundida topilgan sharh xatolari
1. **O‘ylab topilgan statistik test (p1, p2, p3).** Umumiy sharh qoidalari (H0, p-qiymat, LaTeX misoli
   `p = 1.18e-16`) rentabellik natijasiga ham berilgan edi. Model ulardan nusxa oldi.
   - Tuzatish: profitability uchun alohida qoidalar to‘plami (`interpret_rules`). Statistik qoidalar yo‘q,
     «H0, p-qiymat, «rad etildi» deb yozmang» qoidasi bor.
   - Yangi tekshiruv `PROFIT_NO_TEST` (`claims.py`): rentabellik matnida H0, p-qiymat, «rad etildi» yoki
     «statistik ahamiyat» bo‘lsa, belgilanadi va qayta yoziladi.
2. **Raqam boshqa ko‘rsatkich nomi bilan (p2, p4).** Raqamlar natijada bor, shuning uchun raqam tekshiruvi
   o‘tkazib yubordi:
   - paxta narxi 7290.18 «xarajat» deb;
   - 1 tonna hisobiga 2630.54 va −84.8155 «1 gektar hisobiga» deb;
   - 2023 daromad o‘sishi −3.39% xarajat o‘sishi deb.

   Tuzatish:
   - `RULE_PROFIT_MEASURES` sharh qoidasi;
   - yangi tekshiruv `PROFIT_MEASURE`: gap bo‘lagidagi ko‘rsatkich so‘zi (xarajat, daromad, foyda, narx) va
     «gektar» yoki «tonna/birlik» so‘zi raqam olingan ustun bilan solishtiriladi. Boshqa ko‘rsatkichga tegishli
     raqam belgilanadi.

   Saqlangan b raundi matnlarida 5 ta holatning barchasi ushlandi. a raundidagi ikki toza matnda belgi chiqmadi.

### c va d raundlari
- c-p2: model sabzavotning 1 gektar xarajati va foydasini almashtirib yozdi (32325 ↔ 18725) va narxni yana
  xarajat dedi. `PROFIT_MEASURE` 4 ta belgi qo‘ydi, qayta yozilgan matnda 0 ta. Tekshiruv haqiqiy modelda
  ishladi.
- c-p4: yillik o‘sish ustunlari bilan model «xarajat tezroq o‘syaptimi» savoliga javob bermadi. Endi vosita
  birinchi va oxirgi davrni solishtiradi va xulosani izohga yozadi (masalan, «xarajat daromaddan sekinroq
  o‘sgan»). Summary ga `revenue_change_pct` va `costs_change_pct` qo‘shildi. d-p4 shu solishtiruvni to‘g‘ri
  keltirdi.

## Testlar (haqiqiy bajarilgan)
- `tests/unit/test_analysis_profitability.py`: hisob natijalari qo‘lda tekshirilgan; parametr qoidalari; reja
  tuzatishlari (D6, `fixed_costs`); foyda/zarar xulosasi, ko‘rsatkich almashuvi va test tili tekshiruvlari;
  grafik; yorliqlar.
- Registr, kontrakt, DOCX yorliqlari va integratsiya (`/analysis/tools`) testlari yangilandi.
- Web: `npm run lint`, `typecheck`, `test`, `build`.
- To‘liq backend test natijalari PR tavsifida.

## Cheklovlar (ochiq)
- **Kichik namuna:** 4 savol, 4 raund, bitta model, CPU. Har bir xato turi 1–3 marta kuzatildi.
- **Ko‘rsatkich tekshiruvi oddiy qoidaga tayanadi.** U gap bo‘lagidagi so‘zga qaraydi. Bir bo‘lakda bir nechta
  ko‘rsatkich nomi bo‘lsa yoki raqam ko‘rsatkich nomisiz yozilsa, tekshirilmaydi. Mahsulot almashuvi
  (bug‘doy raqami paxta deb) tekshirilmaydi.
- **Ba’zi matnlarda g‘alati so‘zlar qoldi:** c-p1 da «Narxlar bo‘yicha», d-p4 da «… bo‘lgan davr mavjud».
  Raqamlar to‘g‘ri, uslub tekshirilmaydi.
- **D6 faqat bitta pul daromadi ustuni bo‘lganda ishlaydi.** Ikkita bo‘lsa, noaniq — o‘zgartirilmaydi.
- **Usullar katalogiga yozuv qo‘shilmadi** (Crossref da tekshirilgan manba kerak).
- **Haqiqiy xo‘jalik ma’lumoti bilan sinalmagan.** Faqat TEST ma’lumotlari ishlatildi.
