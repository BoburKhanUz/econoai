# AI tahlil sharhi tekshiruvlari: VAR/IRF/Johansen — 2026-12-25

Asos: 2026-12-24 dagi haqiqiy model sinovi (`logs/2026-12-24-regress-911c445/`, 3a/3b probe va demo).
Branch: `feature/var-interpret-checks` (develop `8a3fc5c` dan). Xom natijalar:
`logs/2026-12-25-interpret-checks/`.

## Topilgan muammolar (2026-12-24 loglari)
1. **Bitta gapda ikki xulosa (VAR, 3b).** Bir gapda bitta H0 haqida ham «rad etilmadi», ham «rad etildi»
   deyilgan. Tekshiruv 0 ta ziddiyat ko‘rsatgan.
2. **Vaqt birligi (IRF, 3a/3b).** Ma’lumot yillik, lekin sharhda «oyda» va «chorakda» deb yozilgan.
3. **Johansen ogohlantirishi (3a/3b).** Qator darajada statsionar ko‘rinadi, ya’ni rang sun’iy oshishi mumkin.
   Shunga qaramay sharhda «uzoq muddatli muvozanat mavjud» deb qat’iy xulosa yozilgan.
4. **Demo panel.** Ushbu gap qayta yozishdan keyin ham qoldi: «Investitsiyalar YHMga ijobiy bog‘liqlikni
   ko‘rsatadi» (p = 0.07385).
   - **Sababi.** Birinchi matnda ham, qayta yozilganida ham 1 tadan kamchilik bor edi. Qoida bo‘yicha
     qayta yozilgan matn kamchiligi ko‘p bo‘lmasa olinadi, shuning uchun u to‘g‘ri olindi.
   - **Aslida nima yetishmadi.** Qayta yozish so‘rovi modelga faqat nima noto‘g‘ri ekanini aytgan,
     nima yozish kerakligini emas. Prompt qoidasi ham yakuniy xulosa gapini eslatmagan. Model xatoni
     xulosa gapida qayta yozgan.
5. **«2.80e-119 tasdiqlanmagan» (12-24 README dagi ochiq savol).** Natijadagi qiymat 2.805983720808937e-119.
   Model uni yaxlitlamagan, kesib yozgan: 2.81 o‘rniga 2.80. Demak tekshiruv to‘g‘ri ishlagan.
   - Eski qayta yozish so‘rovi buni tuzatmadi: «p < 2.80e-119» «p = 2.80e-119» ga aylandi (before-var-1).

## O‘zgarishlar (`services/api/app/analysis/`)
- **`claims.py`**
  - **Bitta gapda bitta H0 uchun ikki xulosa** → ziddiyat. Gapda bitta p-qiymat bo‘lsa, to‘g‘ri xulosa ham
    yoziladi.
    - Mavzu o‘zgarsa tekshirilmaydi: boshqa qator yoki test, «uchun», «esa», «lekin», raqam, «;».
    - Shart gaplari ham tekshirilmaydi («agar … bo‘lsa»).
  - **Bitta xatboshida ikki gapda bitta H0 uchun qarama-qarshi xulosa** (boshqa agentning DiD sharhidan).
    Ikki gap faqat quyidagi hollarda bog‘lanadi:
    - H0 matni bir xil va bir xil o‘zgaruvchilar tilga olingan;
    - yoki xatboshida bitta H0 matni bor, keyingi gap esa faqat «H0 rad etilmadi» deydi, boshqa test,
      o‘zgaruvchi, rang yoki yo‘nalishni tilga olmaydi.
  - **Johansen rang testlari.** Gapda bitta test (trace yoki max-eigenvalue) tilga olingan bo‘lsa, har bir
    rang uchun yozilgan xulosa jadval qatori bilan solishtiriladi.
  - **Johansen ogohlantirishi.** Natijada ogohlantirish bor-u, sharh uni eslatmasa yoki xulosani cheklamasa,
    lekin «kointegratsiya / muvozanat / uzoq muddatli munosabat bor» deb qat’iy yozsa → ziddiyat. Ikki holat
    da’vo hisoblanmaydi:
    - «kointegratsiya vektori …» (jadval bayoni);
    - «… statsionar …» eslatilgan va xulosa cheklangan sharh.
  - **Vaqt birligi.** Yillik ma’lumotda oy, chorak yoki hafta so‘zlari belgilanadi, choraklik ma’lumotda
    oy va hafta so‘zlari. So‘z savolda yoki ustun nomida bo‘lsa, belgilanmaydi.
  - **Natijada yo‘q test.** Breusch–Pagan, Jarque–Bera, Ljung–Box, Durbin–Watson, Hausman, KPSS, ADF yoki
    Granger xulosasi yozilgan, lekin test natijada yo‘q → ziddiyat. Tavsiya gaplari belgilanmaydi
    («… tekshirish kerak»).
  - «… ko‘rsatmasligi aniqlandi» kabi «-masligi/-maslik» inkor sifatida taniladi. Avval u «ahamiyatli»
    deb belgilanardi (panel qayta yozish sinovida topildi).
  - Har bir topilmada **`fix`** bor: modelga aniq nima yozish kerakligi aytiladi. Masalan: «ln_Investitsiya
    koeffitsiyenti musbat, lekin 5% darajada ahamiyatsiz (p = 0.07385): ta’sir statistik jihatdan
    tasdiqlanmadi».
- **`periods.py`** (yangi). Vaqt ustunidan birlikni aniqlaydi:
  - butun sonli yillar;
  - sana (`pd.infer_freq`);
  - «2020Q1», «2020-01» ko‘rinishidagi qiymatlar.
- **`numbers.py`.** `nearest()` natijadagi eng yaqin qiymatni topadi (5% ichida). Qayta yozish so‘rovida
  aytiladi: «… natijada yo‘q; eng yaqin qiymat 2.806e-119 — shu qiymatni yozing…».
- **`assistant.py`** (faqat sharh qismi):
  - Xabarga «Vaqt birligi: ma’lumot yillik (…)» qatori qo‘shiladi.
  - Natija ogohlantirishlari alohida «OGOHLANTIRISHLAR» bloki bo‘lib keladi.
  - **Tizim prompti natijaga qarab tuziladi.** Panel, diagnostika, koeffitsiyent, ADF, vaqt birligi, IRF
    va ogohlantirish qoidalari (misollari bilan) faqat natijada shu qism bo‘lsa yuboriladi.
    - Sababi: kichik model mos kelmaydigan qoidalardagi misollarni ko‘chirgan. IRF va VAR sharhida
      Breusch–Pagan/Jarque–Bera «natijasi» paydo bo‘lgan (after-v1-irf-1, after-v2-var-1).
  - LaTeX misoli: `$t-1$` → `x(t-1)`. Veb `plainMath.ts` `$t-1$` ni allaqachon `t-1` ga aylantiradi
    (tekshirildi). Veb o‘zgarmadi.
- **`app/research/rewrite.py`.** Kamchilik ro‘yxatiga `fix` qo‘shiladi va qo‘shimcha talab yoziladi:
  «… gapni tuzating yoki olib tashlang: uni aynan takrorlamang».

## Avtomatik testlar (soxta LLM / LLMsiz)
- `tests/unit/test_analysis_interpret_checks.py` — 53 ta test. Haqiqiy model gaplari (12-24 va 12-25
  loglaridan) ijobiy va salbiy holatlar sifatida olingan.
  - Ijobiy: VAR 3b, IRF 3a/3b, Johansen 3a/3b, demo panel, 12-25 coint #2.
  - Salbiy: boshqa test yoki qator, shart gap, cheklangan xulosa, tavsiya gapi.
- `tests/integration/test_analysis_assistant.py` — 1 ta yangi test. Yillik demo faylida IRF:
  - promptda «Vaqt birligi» bor;
  - «oyda» deb yozilgan matn qayta yozilib, «yilda» bo‘ladi.
- Backend to‘liq: **1082 passed** (`91ffaec` da; keyingi ikki commitdan keyin tegishli 162 test o‘tdi).
- ruff toza.

## Haqiqiy model (CPU, `gemma4:e4b`, Ollama, 8192 kontekst, think=off)
`scripts/interpret_probe.py` jarayon ichida ishlaydi: planner → hisob → sharh → tekshiruv → (bir marta)
qayta yozish. Ma’lumot — IMF WEO, O‘zbekiston, YaIM real o‘sishi va inflyatsiya, 1992–2025.
Ollama boshqa agentlar bilan bo‘lishilgan edi, CPU yuklamasi 7–22. Vaqtlar shu sababli katta.

| Kod | Holat | Vaqt | Qayta yozish | Yakuniy tekshiruv | Kuzatuv |
|---|---|---|---|---|---|
| develop `8a3fc5c` | var #1 | 2364 s | 1 (2.80e-119), olindi | 1 tasdiqlanmagan raqam | «p < 2.80e-119» → «p = 2.80e-119»: tuzalmadi |
| `17117b4` | irf #1 | 571 s | 0 | 0 / 0 | Birlik «yil», ogohlantirish bor. Lekin prompt misollaridan Breusch–Pagan/Jarque–Bera va ADF gapi ko‘chirilgan, 0-qadam «ahamiyatli» deyilgan (noto‘g‘ri) |
| `7b87f6d` | irf #1 | 838 s | 0 | 0 / 0 | «0-yilda -0.2058», «hech bir yil uchun … ahamiyatli emas», ADF p = 0.666 ogohlantirishi |
| `7b87f6d` | coint #1 | 394 s | 1, olindi | 0 / 0 | Qayta yozishni «kointegratsiya vektori mavjud» gapi qo‘zg‘atgan — noto‘g‘ri belgi, `81991bc` da tuzatildi |
| `7b87f6d` | var #1 | 430 s | 1 (BP/JB yo‘q test), olindi | 1 ziddiyat | Qayta yozishda BP/JB o‘rniga Ljung–Box «natijasi» paydo bo‘ldi. Shundan keyin prompt natijaga qarab tuziladigan bo‘ldi (`91ffaec`) |
| `91ffaec` | irf #1 | 742 s | 0 | 0 / 0 | Birlik «yil», `significant_steps` bo‘yicha «hech qanday bosqich ahamiyatli emas», ogohlantirish bor |
| `91ffaec` | coint #1 | 549 s | 1 (ogohlantirish), olindi | 0 / 0 | Birinchi matn: «1 ta uzoq muddatli munosabat mavjudligi aniqlandi». Qayta yozilgani: «… borligi ko‘rinishi mumkin», «darajada statsionar ko‘rinadi … rangni sun’iy oshirishi mumkin», «xulosa … ishonchli hisoblanmasligi mumkin» |
| `91ffaec` | var #1 | 338 s | 0 | 0 / 0 | p-qiymatlar to‘g‘ri, lekin ikkitasi minus bilan yozilgan («-0.00953993», «-0.019285»). Tekshiruv buni ushlamaydi (pastga qarang) |
| `91ffaec` | irf #2 | 326 s | 0 | 0 / 0 | Birlik «yil», ahamiyatli qadam yo‘q deyilgan. Lekin 1-gap: «10 yilgacha ta’sir qiladi» (ortiqcha da’vo, tekshirilmaydi). `$p = 0.666$` LaTeX (vebda tozalanadi) |
| `91ffaec` | coint #2 | 138 s | 0 | 0 / 0 | **Tekshiruv o‘tkazib yubordi:** «max-eigenvalue … H0: r = 0 … rad etilmadi» (jadvalda rad etilgan). `9eb30d0` dagi yangi tekshiruv buni topadi (saqlangan matn qayta tekshirildi) |
| `91ffaec` | var #2 | 246 s | 0 | 0 / 0 | Barcha p-qiymatlar to‘g‘ri, 2.81e-119 to‘g‘ri yaxlitlangan, birlik «yil» |

Saqlangan barcha matnlar oxirgi kod (`9eb30d0`) bilan qayta tekshirildi. Natijalar bir xil ma’lumot va har
bir yugurishning plan parametrlari bilan qayta hisoblandi.
- Yangi noto‘g‘ri belgi yo‘q.
- Topilganlar: coint #2 dagi max-eigenvalue xulosasi; after-v1/after-v2 dagi yo‘q testlar; before dagi
  2.80e-119.

### Demo panel gapi: majburiy qayta yozish (before va after)
`scripts/rewrite_probe_panel.py` quyidagicha ishlaydi:
1. Haqiqiy CPU panel sharhi olinadi (12-23, natural-cpu-x10, 1-yugurish).
2. Uning xulosa gapi 12-24 demo gapi bilan almashtiriladi.
3. Qayta yozish so‘rovi 3 marta yuboriladi: eski kod bilan (`8a3fc5c`, faqat nima noto‘g‘ri) va yangi kod
   bilan (`fix` bilan).

Ollama bu vaqtda bo‘sh edi: har bir qayta yozish 37–79 s.

| Kod | Kamchilik: avval → keyin (3 urinish) | Demo gapi qoldimi | Yangi xulosa gapi (misol) |
|---|---|---|---|
| eski (`8a3fc5c`) | 1→0, 1→1, 1→0 | yo‘q (3/3) | «… Investitsiyalar va Mehnat ulushi YHMga ahamiyatli ta’sir ko‘rsatmasligi aniqlandi.» |
| yangi | 1→0, 1→0, 1→0 | yo‘q (3/3) | «… Investitsiyalar YHMga ta’sir qilishi bo‘yicha statistik jihatdan tasdiqlangan natija yo‘q.» |

- Yangi so‘rov bilan model 3 marta ham koeffitsiyent gapiga p-qiymat qo‘shdi («5% darajada ahamiyatsiz
  (p = 0.07385)»). Eski so‘rovda bunday bo‘lmadi.
- Eski kod 2-urinishda «1→1» ko‘rsatdi. Bu model xatosi emas, tekshiruvning **noto‘g‘ri belgisi** edi:
  «… ahamiyatli ta’sir ko‘rsatmasligi aniqlandi» inkor gap, lekin «-masligi» qo‘shimchasi inkor deb
  tanilmagan. Bu tuzatildi (`claims.py` `_NEGATED_AFTER`), test qo‘shildi.
- 3 ta urinish kichik tanlanma. 12-24 demosidagi kabi gap tabiiy holatda qaytadan chiqishi bu bilan
  o‘lchanmagan. 12-23 dagi 10 ta tabiiy yugurishda bu xato umuman chiqmagan edi.

## Tekshirilmagan / ochiq
- **VAR koeffitsiyenti va IRF qadami ahamiyati deterministik tekshirilmaydi.** `var_coefficients` va
  `irf_summary.significant_steps` hali claim tekshiruvida yo‘q, faqat prompt qoidasi bor.
- **Musbat qiymat minus bilan yozilsa ushlanmaydi.** `numbers.py` belgini hisobga olmaydi, shu sababli
  p-qiymatning minus bilan yozilishi (var #1) o‘tib ketadi.
- **Ortiqcha da’volar tekshirilmaydi.** Masalan «10 yilgacha ta’sir qiladi» yoki 0-qadamni «birinchi yil»
  deb atash.
- **Bitta H0 uchun ikki xil xulosa faqat bitta xatboshi ichida qidiriladi.** coint #2 dagi xato boshqa
  xatboshida edi. Uni Johansen jadval tekshiruvi topdi, umumiy tekshiruv emas.
- **GPU sinalmadi.** To‘liq panel probe’i (planner bilan) ishga tushirilmadi.
- **Before yugurishidan faqat var #1 bor.** 12-24 dagi 3a/3b loglari develop `911c445` da olingan, sharh
  kodi o‘sha.
- **Veb va to‘liq stek** (`docker compose`) bu ishda qayta qurilmadi va sinalmadi.
