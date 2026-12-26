# AI sharhi tekshiruvlari: Engle–Granger, DiD, FEVD, VAR koeffitsiyenti, p-qiymat — 2026-12-26

Asos: 2026-12-25 dagi yangi vositalar (`fevd`, `engle_granger`, `did`, PR #76) bo‘yicha haqiqiy model sharhlari
va 2026-12-25 VAR probe’i (`logs/2026-12-25-interpret-checks/`). Branch: `feature/claims-new-tools`
(develop `34b12d1` dan). Xom natijalar: `logs/2026-12-26-claims-new-tools/`.

## Topilgan muammolar
Develop dagi tekshiruv (`claims.py`) bu vositalar uchun faqat umumiy qoidalarni bilardi: raqamlar, umumiy H0
xulosasi va natijada yo‘q testlar. Quyidagi gaplar ushlanmagan edi:

1. **DiD: parallel trendlar testining xulosasi.** 12-25 dagi DiD #5 sharhida «H0: oldingi davrlarda trendlar
   bir xil, rad etildi» deb yozilgan. Jadvalda esa p = 0.3256, ya’ni H0 rad etilmagan. Bu kunning
   before-run’ida (did1) model trend testi xulosasiga δ ning p-qiymatini (1.742e-07) yozgan: «Test p-qiymati
   1.742e-07 bo'lgani sababli, H0: … trendlar bir xil rad etildi». Develop ikki gapni juft deb belgiladi, lekin
   to‘g‘ri gapni («… rad etilmadi») ko‘rsatdi. Qayta yozishda to‘g‘ri gap o‘zgartirildi, noto‘g‘risi qoldi.
2. **DiD: guruh ustuni bilan δ chalkashligi (noto‘g‘ri belgi).** Before did2: «… siyosatdan keyin tajriba
   guruhidagi o‘sish nazorat guruhiga nisbatan 1.537 … 5% darajada ahamiyatlidir». Bu gap δ haqida va to‘g‘ri.
   Develop esa uni `tajriba` dummy koeffitsiyenti (p = 0.573) haqida deb o‘qidi. Qayta yozishda to‘g‘ri gap
   olib tashlandi.
3. **Engle–Granger: koeffitsiyent ahamiyati.** 12-25 EG #3: «Ushbu natijalarda statistik ahamiyatga ega
   bo‘lgan koeffitsientlar yo‘q». Kointegratsiya regressiyasida standart xato hisoblanmaydi, shuning uchun bu
   da’voni natija bilan asoslab bo‘lmaydi.
4. **FEVD: ulush noto‘g‘ri juftlik yoki davrga yozilgan.**
   - 12-25 FEVD #1: «Investitsiya zarbasi YaIM o'zgarishining taxminan 16.74 foizini tushuntiradi». 16.74%
     boshqa zarba/qator juftligiga tegishli. Develop faqat raqam natijada borligini tekshirgan.
   - Before fevd1: «Birinchi yilda (zarba davri) … 3.82% qismi investitsiya …». 3.82% 10-davr ulushi.
   - Before fevd2: «Investitsiya zarbalari YaIM o‘zgarishining faqat qisman ta’sirini tushuntiradi». Jadvalda
     bu ulush barcha davrlarda 0.77–0.85.
5. **p-qiymat minus bilan.** 12-25 VAR #1: «-0.00953993», «-0.019285». Raqam tekshiruvi belgini hisobga
   olmagan.
6. **Qayta yozish yangi FEVD xatosini kiritdi (after-run, fevd1).** Birinchi matndagi 10-davr ulushlari
   «1-yilda» deb yozilgan edi, tekshiruv buni topdi. `fix` faqat «1-davr uchun jadvaldagi ulushni oling» degan.
   Shundan keyin model boshqa juftlikning 1-davr ulushlarini yozdi: «Investitsiya zarbasi 1-yilda YaIM prognoz
   xatosini 0.8155 ni tashkil etadi». 0.8155 aslida YaIM zarbasining investitsiyadagi ulushi. Bu raqam ulush
   so‘zisiz yozilgani uchun o‘sha paytdagi kod uni ushlamadi va qayta yozilgan matn olindi.

## O‘zgarishlar (`services/api/app/analysis/`)
- **`claims.py`**
  - **Engle–Granger.** Kointegratsiya bor/yo‘q yoki «H0 rad etildi/etilmadi» yozilgan gap jadval qatori bilan
    solishtiriladi. Qator quyidagi tartibda tanlanadi:
    1. gapdagi p-qiymat yoki statistika;
    2. yo‘nalish yozuvi («ln_yaim ~ ln_istemol»);
    3. «teskari yo‘nalish»;
    4. ikki yo‘nalish xulosasi bir xil bo‘lsa, birinchi qator.
    Boshqa hollarda gap tekshirilmaydi. «Kointegratsiya mavjud emasligi aniqlandi» «yo‘q» deb o‘qiladi.
    Shart gaplari, «… bo‘lishi mumkin» kabi cheklangan gaplar va statsionarlik/ADF gaplari tekshirilmaydi.
  - **Kointegratsiya regressiyasi koeffitsiyenti.** Engle–Granger natijasida koeffitsiyentni «ahamiyatli» yoki
    «ahamiyatsiz» deyish belgilanadi. «Standart xato hisoblanmagan» degan gap belgilanmaydi.
  - **DiD**
    - Parallel trendlar testi (`pre_trend` jadvali) boshqa testlar kabi «test fakti» bo‘ldi. U «parallel
      trend» («paralel» ham), «trendlar bir xil», «farqli trend», «pre-trend» va «oldingi davr trend» so‘zlari
      bilan tanilib, H0 xulosasi tekshiriladi. Test H0 ni rad etgan bo‘lsa, «parallel trendlar sharti
      bajarilgan» yoki «farqli trend aniqlanmadi» deb cheklovsiz yozish ham belgilanadi. `fix` matni: H0 rad
      etilmagan bo‘lsa ham bu parallel trendlarni isbotlamaydi.
    - δ (`farqlar_farqi`) matnda «δ», «DiD», «ATT», «siyosat/islohot/dastur ta’siri» deb ham taniladi.
      Tekshiriladi:
      - yo‘nalish: «… nazorat guruhiga nisbatan oshgan/kamaygan», «δ musbat/manfiy»;
      - ahamiyatsiz δ uchun cheklovsiz «oshgan/ta’sir qilgan»;
      - ahamiyatli δ uchun «ta’sir yo‘q/aniqlanmadi». Sababiyat haqidagi izoh («sababiy ta’siri ekanligiga
        dalil yo‘q») bunga kirmaydi;
      - «ishonch oralig‘i nolni o‘z ichiga oladi/olmaydi».
    - Guruh yoki davr ustuni oddiy so‘z bo‘lsa (`tajriba`, `keyin`), uning koeffitsiyenti faqat «tajriba
      koeffitsiyenti» deb atalganda tekshiriladi. 2-muammo shu bilan tuzaldi.
  - **FEVD**
    - Ulush juftligi: gapda zarba («X zarbasi») va qator («Y o‘zgarishining», «Y prognoz xatosi») aniq
      bo‘lsa, yozilgan ulush (kamida 2 kasr xonali, «%», «foiz», «ulush», «qism» bilan) shu juftlikning
      biror davrida bormi, tekshiriladi. Yo‘q bo‘lsa, lekin boshqa juftlikda bo‘lsa → ziddiyat.
    - Ulush davri: gapda bitta davr (masalan «1-yilda», «birinchi yilda») bo‘lib, ulush shu davrda hech bir
      juftlikda bo‘lmasa, lekin boshqa davrda bo‘lsa → ziddiyat. «… dan keyin», «… gacha», «barcha» kabi
      oraliq so‘zlari bo‘lsa, tekshirilmaydi.
    - Ulush hajmi: «qisman», «kichik qism» (ulush > 0.5) yoki «aksariyat», «katta qism» (ulush < 0.5).
      Davr aytilmagan bo‘lsa, faqat barcha davrlar zid bo‘lganda belgilanadi. Inkor gaplar tekshirilmaydi.
    - «Eng katta / asosiy ulush»: gapda qator va davr bo‘lsa, eng katta ulushli zarba jadval bilan
      solishtiriladi. Davr aytilmagan gaplar tekshirilmaydi: noto‘g‘ri belgini kamaytirish uchun.
    - Gapda zarba ham, qator ham aniq bo‘lsa, ulush so‘zisiz yozilgan kasr (0 < x ≤ 1, kamida 2 kasr xonali)
      ham ulush deb olinadi (6-muammo). Davr topilmasining `fix` matnida endi shu juftlikning aytilgan davrdagi
      ulushi ham beriladi: «… 1-davrda esa ln_investitsiya zarbasi ln_yaim prognoz xatosi dispersiyasining 0
      qismini tushuntiradi».
  - **VAR koeffitsiyenti.** Tenglama («X uchun», «X tenglamasida»), regressor qator va lag («(t-1)», «1 yil
    oldingi», «o‘zining») aniq bo‘lsa, gapdagi 5% ahamiyat xulosasi `var_coefficients` jadvali bilan
    solishtiriladi.
  - **Ikki gapdagi H0 jufti.** Juftdagi biror gapni jadval tekshiruvi allaqachon belgilagan bo‘lsa, juft
    topilmasi tashlanadi. Jadval qaysi gap xato ekanini biladi, juft qoidasi esa keyingi gapni (balki
    to‘g‘risini) ko‘rsatadi (1-muammo).
  - **p-qiymat** (`numbers.impossible_probabilities`). Ikki holat belgilanadi:
    - «p = -0.0095» yoki «p > 1» kabi yozuv;
    - minus bilan yozilgan raqam: kamida 2 ta muhim raqamli, absolyut qiymati natijadagi p-qiymatga mos va
      natijada bunday manfiy qiymat yo‘q.
    Tire, oraliq («2015–2020») va kam raqamli qiymatlar (−0.1) belgilanmaydi.
- **`assistant.py`** (faqat sharh qismi). Tizim promptiga uchta qisqa qoida qo‘shildi, har biri faqat o‘z
  vositasi natijasi bilan yuboriladi:
  - FEVD: javob qatori, zarba va davr;
  - Engle–Granger: koeffitsiyentlarda standart xato yo‘qligi;
  - DiD: `pre_trend` xulosasi va `did_coef`/`did_p_value`.
- Planner va vositalar ro‘yxati o‘zgarmadi.

## Avtomatik testlar (LLMsiz)
- `tests/unit/test_analysis_claims_new_tools.py` — 83 ta test. Natijalar haqiqiy vositalar bilan
  hisoblanadi: statsmodels macrodata, ma’lum effektli DiD simulyatsiyasi. VAR uchun 12-25 dagi p-qiymatlar
  atrofida tuzilgan jadval ishlatiladi.
  - Haqiqiy model gaplari:
    - 12-25 tools-agent: EG #2, EG #3, DiD #4, DiD #5, FEVD #0, FEVD #1;
    - 12-25 VAR #1 (minus) va VAR v2;
    - bu ishning before/after run’lari: before fevd1, fevd2, eg1, did1, did2; after fevd1, did1.
  - Har bir qoida uchun salbiy testlar bor: to‘g‘ri, cheklangan, shart, inkor va tekshirilmaydigan gaplar.
- Backend to‘liq (`TEST_DATABASE_URL` bilan): **1249 passed**, 36 deselected. ruff check va format toza.

## Haqiqiy model (CPU, `gemma4:e4b`, Ollama, think=off)
`docs/audit/probes/claims_new_tools_probe.py` jarayon ichida ishlaydi: planner → hisob → sharh → tekshiruv →
(bir marta) qayta yozish. Ma’lumot: FEVD va Engle–Granger uchun statsmodels macrodata (yillik o‘rtacha,
logarifm), DiD uchun simulyatsiya qilingan panel (20 hudud, 2006–2017, islohot 2015, δ = 2). `did_pre` da
oldingi davrlarda qo‘shimcha trend bor. Har bir vosita 2 marta ishga tushirildi, `did_pre` 1 marta.
- «before»: develop `34b12d1` kodi.
- «after»: shu branch kodi, `e75ba53`.
- «after2»: `8bd405d` (6-muammo tuzatilgandan keyin), faqat FEVD.

Ollama boshqa agentlar bilan bo‘lishilgan edi (before vaqtida CPU yuklamasi 5–7). Vaqtlar shu sababli katta
va kodlar orasida solishtirib bo‘lmaydi.

«Yakuniy» ustuni foydalanuvchi ko‘radigan tekshiruv: ziddiyatlar / tasdiqlanmagan raqamlar.
«Yangi kod bilan» ustuni saqlangan matnni shu branch kodi bilan qayta tekshirish natijasi.

| Kod | Holat | Vaqt | Qayta yozish | Yakuniy | Yangi kod bilan (`8bd405d`) | Kuzatuv |
|---|---|---|---|---|---|---|
| before | fevd1 | 612.5 s | 0 | 0 / 0 | 1: davr («3.82») | «Birinchi yilda … 3.82% qismi investitsiya va 23.93% qismi iste’mol»: 10-davr ulushlari, 1-davrda ikkalasi 0 |
| before | fevd2 | 740.8 s | 0 | 0 / 0 | 1: hajm («qisman») | «Investitsiya zarbalari YaIM o‘zgarishining faqat qisman ta’sirini tushuntiradi»: aslida 0.77–0.85. «1-yilda … 14.81% … o‘z zarbasiga» to‘g‘ri, belgilanmadi |
| before | eg1 | 216.0 s | 0 | 0 / 0 | 0 | To‘g‘ri. Branchning oldingi varianti «kointegratsiya mavjud emasligi aniqlandi» ni «bor» deb belgilagan edi: `05ada63` da tuzatildi |
| before | eg2 | 288.5 s | 0 | 0 / 0 | 0 | To‘g‘ri, ikki yo‘nalish p-qiymatlari bilan |
| before | did1 | 426.0 s | 1, olindi | 1 ziddiyat | 1: parallel trend «H0 rad etildi» | 1-muammo: develop juft topilmasida to‘g‘ri gapni ko‘rsatdi, qayta yozishda noto‘g‘ri gap (δ ning p = 1.742e-07 bilan) qoldi. Yangi kod noto‘g‘ri gapni ko‘rsatadi, juft topilmasi tashlanadi |
| before | did2 | 1145.9 s | 1, olindi | 0 / 0 | 0 | 2-muammo: develop δ haqidagi to‘g‘ri gapni `tajriba` dummy deb belgiladi, qayta yozishda u olib tashlandi. Yangi kod birinchi matnni ham belgilamaydi |
| before | did_pre | 141.0 s | 0 | 0 / 0 | 0 | To‘g‘ri: oldingi trend testi H0 rad etilgan (p = 2.994e-05), «ehtiyotkorlik bilan talqin qilish kerak» |
| after | fevd1 | 172.4 s | 1, olindi | 0 / 0 | 2: juftlik («0.8155», «0.7745») | Birinchi matn: 2 ta davr topilmasi (5.51%, 20.06% — 10-davr ulushlari «1-yilda»). 6-muammo: qayta yozilgani boshqa juftlik ulushlarini yozdi; `5f2fbd6` dan keyin ushlanadi |
| after | fevd2 | 249.2 s | 1 (0.835000), olindi | 0 / 0 | 0 | 0.834999 deb tuzatildi. Qolgan xato: «10-yilda … 0.006917% ulushi» (kasr foiz deb yozilgan) — tekshirilmaydi |
| after | eg1 | 110.9 s | 0 | 0 / 0 | 0 | To‘g‘ri. «… uzoq muddatli bog‘liqlikni ko‘rsatishi mumkin» (cheklangan gap, tekshirilmaydi) |
| after | eg2 | 98.0 s | 0 | 0 / 0 | 0 | To‘g‘ri. Yangi prompt qoidasi: «koeffitsientlari uchun standart xatolik va t-testlari ko‘rsatilmagan». Qatorning ADF testini «qoldiqlar ADF testi» deb atagan — tekshirilmaydi |
| after | did1 | 133.0 s | 0 | 0 / 0 | 0 | To‘g‘ri: δ = 1.537, p = 1.742e-07; «paralel trendlar testi … H0 rad etilmadi» |
| after | did2 | 111.3 s | 0 | 0 / 0 | 0 | To‘g‘ri: «H0 rad etilmadi, bu parallel trendlar farazining to‘liq tasdiqlanmaganligini anglatadi» |
| after | did_pre | 120.1 s | 0 | 0 / 0 | 0 | To‘g‘ri: δ = 3.851 ahamiyatli, oldingi trendlar bir xil emas (H0 rad etildi), ehtiyotkorlik |
| after2 | fevd1 | 317.2 s | 0 | 0 / 0 | 0 | To‘g‘ri: 10-davr ulushlari (0.0551, 0.2006) «10 yillik prognozda» deb |
| after2 | fevd2 | 147.5 s | 0 | 0 / 0 | 0 | 1- va 10-davr ulushlari to‘g‘ri. «Barcha davrlar uchun … 0.00691662 atrofida» (1-davrda 0) va qaysi qator ekani aytilmagan ADF gapi tekshirilmaydi |

Saqlangan barcha matnlar (first va final) oxirgi kod bilan qayta tekshirildi: `recheck-8bd405d.txt`. 12-25
tools-agent matnlari: `recheck-2026-12-25-tools-texts-8bd405d.txt`.
- **12-25 matnlari.** Yangi topilmalar:
  - FEVD #1: 2 ta juftlik xatosi («16.74», «14.81»);
  - EG #3: koeffitsiyent ahamiyati haqidagi gap;
  - DiD #5: parallel trend «H0 rad etildi».
  BP/JB «natijalari» (FEVD #1, EG #2) avvaldan ham ushlanardi (#77). FEVD #0, DiD #4: topilma yo‘q.
- **Bu kungi matnlar.** Yangi topilmalar: 4 ta before + 1 ta after matnida (yuqoridagi jadval). Ular qo‘lda
  tekshirildi: hammasi haqiqiy xato. To‘g‘ri gaplarda noto‘g‘ri belgi topilmadi.
- **Yaxshilanish natijasi.** 7 ta before matnining 4 tasida xato qolgan edi, develop ulardan faqat 1 tasini
  belgilagan va qayta yozish uni tuzatmagan. 7 ta after matnining 2 tasi birinchi variantda xato edi.
  Tekshiruv ikkalasini qayta yozdirdi; fevd1 da qayta yozilgan matn yangi xato kiritdi, u `5f2fbd6` dan beri
  ushlanadi. Yakuniy after matnlarida tekshiriladigan xato qolmadi. Lekin tanlanma kichik va model har gal
  boshqacha yozadi: bu farqni faqat kod bilan izohlab bo‘lmaydi.

## Tekshirilmagan / ochiq
- **Engle–Granger statsionarlik ogohlantirishi.** Ogohlantirish Johansen’dagi kabi «xulosani cheklamasdan
  kointegratsiya bor» qoidasiga ulanmagan. Hozir faqat jadval xulosasi tekshiriladi.
- **FEVD qator/zarbani aniqlash ehtiyotkor.** Gapda zarba va qator aniq aytilmasa (masalan faqat «investitsiya
  va iste’mol»), gap tekshirilmaydi. Noto‘g‘ri belgidan qochish uchun shunday qilingan. Bir gapda bitta qator
  va ikki zarba bo‘lsa, gap endi bo‘laklab tekshiriladi:
  [`2026-12-26-fevd-two-shocks.md`](2026-12-26-fevd-two-shocks.md).
- **VAR koeffitsiyenti** faqat tenglama, qator va lag aniq bo‘lgan gaplarda tekshiriladi. «Barcha lag
  koeffitsiyentlari ahamiyatsiz» kabi umumiy gaplar tekshirilmaydi.
- **IRF qiymati va ortiqcha da’volar** («10 yilgacha ta’sir qiladi», «barcha davrlarda … atrofida»)
  tekshirilmaydi.
- ~~**Kasr ulushni foiz deb yozish** («0.006917% ulushi», after fevd2) tekshirilmaydi: raqam natijada bor.~~
  Tuzatildi: `docs/audit/2026-12-26-fraction-percent.md`.
- **Qayta yozish yangi xato kiritishi mumkin.** Qayta yozilgan matn kamchiligi ko‘p bo‘lmasa olinadi.
  Tekshiruv yangi xatoni tanimasa, u foydalanuvchiga yetadi (after fevd1). `fix` matnlari aniq qiymat beradigan
  qilib yozilgan, lekin bu after2 da qayta yozish bo‘lmagani uchun sinalmadi.
- Yangi tekshiruvlar `checked` hisobini oshirmaydi: u faqat test va koeffitsiyent faktlari sonini bildiradi.
- **Har bir vosita 2 marta** — kichik tanlanma. Natijalar sharh sifatini o‘lchash uchun emas, tekshiruv
  haqiqiy matnlarda noto‘g‘ri belgi bermasligini va xatolarni topishini ko‘rsatish uchun.
- **GPU, veb va to‘liq stek** (`docker compose`) bu ishda sinalmadi.
