# ADR-023: FEVD, Engle–Granger testi va farqlar farqi (DiD) — yangi tahlil vositalari

**Holat:** Qabul qilingan (backend `app/analysis/vector_ar.py` — `fevd`, `engle_granger`;
`app/analysis/did.py` — `did`; web — `ToolForm`, `uz.ts` `analysisMethods` bloki).

**Sana:** 2026-12-25

## Kontekst
- Usullar katalogida (`app/research/methods_kb.py`) faqat farqlar farqi (`difference_in_differences`) EconoAI da
  hisoblanmas edi (`tool=None`); kointegratsiya yozuvida «Engle–Granger hozircha yo‘q», VAR qo‘llanmasida «FEVD
  yo‘q» deyilgan edi.
- Qoidalar: yangi dependency yo‘q (statsmodels/linearmodels allaqachon bor, ADR-012); raqamlar faqat hisobdan;
  har bir vosita golden test bilan mustaqil manbaga solishtiriladi; UI matni o‘zbekcha.

## Qaror
1. **FEVD — alohida `fevd` vositasi** (IRF ning opsiyasi emas). Har bir natija turi registrda alohida vosita
   (`var`, `irf` ham shunday), AI rejalashtiruvchisi vositani nomidan tanlaydi, hisobot va grafik vosita nomi
   bo‘yicha ishlaydi. `fevd` IRF bilan bir xil `_fit` (lag tanlash, barqarorlik, D4 farqlash) va bir xil
   Cholesky tartibini ishlatadi; tartib natija izohida aniq yoziladi. Ulushlar 0–1 kasr sifatida saqlanadi
   (sharhdagi «45.3%» raqamlar tekshiruvida ×100 bilan tasdiqlanadi). Grafik — IRF panellari (ishonch oralig‘isiz).
2. **Engle–Granger — `engle_granger`, aynan 2 qator (`y`, `x`).** `statsmodels.tsa.stattools.coint` (Stata
   `egranger` bilan bir xil). Test normallashtirishga sezgir, shuning uchun **ikkala yo‘nalish** hisoblanadi;
   asosiy xulosa `y ~ x` bo‘yicha. Xulosa MacKinnon p-qiymati bo‘yicha (sharhlash promptidagi «p < 0.05 → H0 rad
   etildi» qoidasiga mos), chekli tanlanma kritik qiymatlari bilan zid bo‘lsa «chegaraviy» izohi. 1-bosqich
   koeffitsientlarining standart xatolari ko‘rsatilmaydi (noto‘g‘ri inferensiya). I(1) oldindan tekshiruvi
   Johansen bilan umumiy yordamchi funksiyada (`_integration_rows`). ECM baholanmaydi.
3. **DiD — `did`, statsmodels OLS.**
   - Klassik 2×2 regressiya yoki (`fixed_effects`) obyekt va davr **dummy o‘zgaruvchilari** bilan TWFE. Ikkala
     holat bitta kod yo‘li va bitta kovariatsiya formulasi bilan; linearmodels `PanelOLS` ishlatilmadi, chunki
     uning klasterlangan kovariatsiyasi singib ketgan effektlar uchun boshqa tuzatish beradi va natijani mustaqil
     formula bilan solishtirish qiyinlashadi.
   - Standart xatolar obyekt bo‘yicha klasterlangan **CR1**: G/(G−1)·(N−1)/(N−K), K — barcha regressorlar
     (dummy lar ham), t(G−1). Bu Stata `regress …, vce(cluster id)` konvensiyasi; `xtreg, fe` ga nisbatan biroz
     konservativ (katta). Obyekt berilmasa HC1 va ogohlantirish.
   - O‘zaro ta’sir koeffitsienti jadvalda `farqlar_farqi` nomi bilan (ta’rifi `did_term` va izohda). Sabab:
     sharhdagi da’volar tekshiruvi (`claims._coef_facts`) atama nomini matnda qidiradi; «tajriba × keyin» nomi
     guruh va davr atamalarini o‘z ichiga olib, gap segmentatsiyasini buzadi.
   - Dizayn xatolari (nazorat/tajriba guruhi, oldingi/keyingi davr yoki 2×2 katak yo‘q, 0/1 bo‘lmagan belgi,
     chiziqli bog‘liq nazorat o‘zgaruvchisi) — hisobsiz rad etiladi. Parametrlar orasidagi qoidalar
     (`did.param_problem`) AI rejasini tekshirishda ham qo‘llanadi (`assistant.tool_rule_problem`), shuning uchun
     model bitta tuzatish raundida xatoni tuzata oladi.
   - Parallel trendlar: davrlar bo‘yicha guruh o‘rtachalari (jadval + grafik) va kamida 2 ta oldingi davr bo‘lsa
     oldingi davrlardagi farqli chiziqli trend testi. Bosqichma-bosqich joriy etish faqat aniqlanadi va
     ogohlantiriladi (Goodman-Bacon 2021); Callaway–Sant’Anna, event-study qo‘shilmadi (doirani kengaytirish
     emas, MVP uchun yetarli).
4. **Rejalashtiruvchi.** Registr tavsiflari o‘zbekcha (asosiy atamalar inglizcha qavsda); `fevd` VAR oilasiga
   (D2 vaqt ustuni, D4 farqlash), `engle_granger` vaqt ustuni qoidasiga (D2, farqlanmaydi) qo‘shildi; yangi D5:
   panel ma’lumotda DiD rejasiga obyekt va vaqt ustuni qo‘yiladi.

## Oqibatlar
- Katalogdagi barcha 8 usul endi EconoAI vositasiga ega; «hozircha yo‘q» belgisi kod va testda saqlanadi.
- Golden testlar (`tests/unit/test_analysis_golden.py`): FEVD — R `vars` IRF laridan qayta qurilgan ulushlar va
  numpy MA ko‘rinishi; Engle–Granger — Stata `egranger` va qo‘lda ADF; DiD — shovqinsiz panel (aniq effekt) va
  numpy OLS + CR1 sendvich. Ochiq DiD ma’lumoti (Card–Krueger) litsenziyasi aniqlanmagani uchun ishlatilmadi.
- Ma’lum bo‘shliq: sharhdagi da’volar tekshiruvi (`claims.py`) Engle–Granger xulosasini («kointegratsiya bor»)
  va FEVD natijasidagi VAR barqarorligini hali o‘qimaydi (faqat raqamlar tekshiriladi); bu `claims.py` egasiga
  topshirildi.
