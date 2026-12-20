# P1-2: Birlik ildiz (ADF) va Granger testlari — natija va sinovlar (2026-12-20)

Manba vazifa: `docs/audit/2026-12-20-concept-compliance-audit.md` §15, P1-4. Branch `feature/adf-granger`.

## 1. Nima qo‘shildi

| Vosita | Nima hisoblaydi | Kutubxona |
|---|---|---|
| `unit_root` | Augmented Dickey–Fuller testi darajada va birinchi farqda. Natijada statistika, p-qiymat, lag soni, kuzatuvlar, MacKinnon kritik qiymatlari (1/5/10%), xulosa va integratsiya tartibi (I(0), I(1) yoki «aniqlanmadi») chiqadi | statsmodels `adfuller` |
| `granger` | Juft Granger F testi har bir lag uchun (1..max_lag), ikkala yo‘nalishda (x → y va y → x). Har bir qator statsionarligi ADF bilan tekshiriladi; birinchi farqlar ixtiyoriy | statsmodels `grangercausalitytests` (`ssr_ftest`) |

Ikkala vosita uchun quyidagilar amal qiladi:
- Qatorlar vaqt ustuni bo‘yicha tartiblanadi. Takroriy vaqt (panel) xato beradi.
- Qator boshidagi va oxiridagi bo‘sh qiymatlar tashlanadi, o‘rtadagi bo‘shliq esa xato beradi.
- Qisqa, o‘zgarmas va `x == y` qatorlar uchun o‘zbekcha xato chiqadi.
- AI rejalashtiruvchi va raqam tekshiruvi vositalarni registrdan (`tools.py`) avtomatik oladi.
- Metodlar katalogida `unit_root` hisoblanadigan bo‘ldi. `granger_var` `granger` ga bog‘landi; matnda faqat juft F testi hisoblanishi aytilgan.
- `adjust_plan` D2 qoidasi kengaytirildi. Endi `unit_root` va `granger` ga ham vaqt ustuni qo‘yiladi. Vaqt ustuni test qilinadigan qatorlardan olib tashlanadi.

Hisoblanmaydi: to‘liq VAR modeli, impuls-javob (IRF), kointegratsiya (Engle–Granger/Johansen), KPSS.

## 2. Haqiqiy ma’lumotda topilgan xato va tuzatish

Demo ma’lumotda (SIAT respublika, 16 yil) birinchi sinov xato natija berdi. AIC lag sonini statsmodels sukutidagi
Schwert chegarasi (12·(n/100)^¼ ≈ 7) ichidan tanladi. Natijada `ln_YHM` darajasida 6 lag tanlandi va
9 kuzatuv qoldi. ADF statistikasi −32 chiqdi va qator «statsionar» deb topildi, bu esa noto‘g‘ri.

Tuzatish: AIC qidiruvining yuqori chegarasi `min(12·(n/100)^¼, (n−1)/4)` qilindi (`aic_max_lag`). Shundan so‘ng
quyidagi natijalar olindi (dastur hisobi):

| Qator | Ko‘rinish | ADF | p | lag | kuzatuv | Xulosa |
|---|---|---|---|---|---|---|
| ln_YHM | daraja | −0.965 | 0.7659 | 0 | 15 | birlik ildiz rad etilmadi |
| ln_YHM | 1-farq | −3.149 | 0.0231 | 0 | 14 | statsionar |
| ln_Investitsiya | daraja | −0.306 | 0.9246 | 2 | 13 | birlik ildiz rad etilmadi |
| ln_Investitsiya | 1-farq | −3.392 | 0.0112 | 1 | 13 | statsionar |

Integratsiya tartibi: ikkala qator I(1). Yangi test `test_aic_lag_search_is_capped_for_short_annual_series`.

Granger (birinchi farqlar, lag 1):
- ln_Investitsiya → ln_YHM: F = 0.697, p = 0.422;
- teskari yo‘nalish: F = 5.46, p = 0.039.

Qator qisqa (15 kuzatuv), shuning uchun dastur ishonchlilik past ekanini yozadi.

## 3. Real bajarilgan testlar

| Test | Natija |
|---|---|
| `tests/unit/test_analysis_timeseries.py` (15 ta) | o‘tdi |
| ADF statistikasi qo‘lda hisoblangan OLS (numpy `lstsq`) t-statistikasi bilan, c/ct × lag 0/2 | `rel=1e-8` aniqlikda teng |
| Granger F qo‘lda hisoblangan cheklangan/cheklanmagan RSS F bilan, lag 1–3, ikkala yo‘nalish | `rel=1e-8` aniqlikda teng |
| Kritik qiymatlar (n = 5000) MacKinnon asimptotik qiymatlariga | ±0.01 |
| Qarorlar: tasodifiy yurish → I(1), AR(0.3) → I(0), x → y sababiyat topiladi | o‘tdi |
| `tests/unit/test_analysis_structure.py` (D2 kengaytmasi) | o‘tdi |
| Backend to‘liq to‘plami (`uv run pytest -q`, Postgres+pgvector bilan) | quyidagi PR tavsifida |
| `ruff check` + `ruff format --check` | toza |
| Frontend `lint`, `typecheck`, `build` | o‘tdi |
| Playwright e2e `03-analysis.spec.ts` (ishlab turgan stek, haqiqiy brauzer): ADF formasi (yil vaqt sifatida tanlangan, test qatorlari ro‘yxatida yo‘q), `ln_YHM` → I(1), Granger 3 jadvali va F soni | 2/2 o‘tdi |

## 4. Haqiqiy model bilan AI rejalashtirish va sharh

Sinov sharoiti:
- skript: `docs/audit/probes/p1_timeseries_ai.py`;
- log: `docs/audit/logs/2026-12-20-p1-timeseries-ai-e32bbeb.log`;
- model: lokal `gemma4:e4b`, CPU;
- stek: `docker compose`, commit `e32bbeb`;
- mezonlar `p0_ai_planning.py` dagi bilan bir xil va sinovdan oldin belgilangan: kutilgan vosita va tasdiqlanmagan raqamsiz sharh = PASS.

| Savol | Kutilgan | 3 takror |
|---|---|---|
| Q1 «ln_YHM va ln_Investitsiya qatorlari statsionarmi? Birlik ildiz testini o‘tkazing.» | `unit_root` | PASS, PASS, PASS |
| Q2 «ln_Investitsiya ln_YHM ning Granger sababi bo‘ladimi?» | `granger` | PASS, PASS, PASS |
| Q3 OLS savoli (yangi vositalar oddiy regressiya savolini egallab olmasligi uchun) | `ols` | PASS, PASS, PASS |

**Jami: PASS 9 · WARN 0 · FAIL 0.**
- Barcha sharhlarda raqam tekshiruvi `unverified: []` berdi.
- Javob vaqti 77–360 s (CPU).
- Model vaqt ustunini (`Yil`) o‘zi qo‘ydi, reja tuzatishlari kerak bo‘lmadi.

Mezonlar sezmaydigan sifat kuzatuvlari (ochiq yozildi):
- 3-takror Q2: sharh H0 ni teskari ifodalagan («Granger sababi ekanligi haqidagi gipoteza rad etilmadi»).
  Keyingi gap esa to‘g‘ri: «o‘tgan investitsiya qiymatlari … bashorat qilishga yordam bermaydi».
- 1-takror Q1: «statsionar ekanligini isbotlaydi» — ortiqcha kuchli ibora; test faqat H0 ni rad etadi.
- Q2 da model Granger ni darajada (`differences: false`) tanladi. ADF qatorlarni nostatsionar deb topgan, shuning
  uchun bu metodik jihatdan zaif tanlov. Natijadagi ogohlantirish bu haqda yozadi va birinchi farqlarni taklif
  qiladi, lekin reja avtomatik tuzatilmaydi.

### 4.1. Tuzatishdan keyingi qayta sinov (D4 va H0 qoidasi, 2026-12-20)

Yuqoridagi kuzatuvlar asosida ikki tuzatish qilindi (commit `a3ad74e`):
- **D4 (reja tekshiruvi, `adjust_plan`).** Agar AI Granger ni darajada (`differences` berilmagan) rejalashtirsa,
  dastur avval ikkala qatorga ADF (darajada, konstanta bilan) hisoblaydi. Biror qator nostatsionar bo‘lsa
  (p ≥ 0.05), test birinchi farqlarda hisoblanadi va bu reja tuzatishlari ro‘yxatida ADF p-qiymati bilan
  ochiq yoziladi. Foydalanuvchi `differences=true` ni o‘zi bergan bo‘lsa yoki qator juda qisqa bo‘lsa, reja
  o‘zgarmaydi. Testlar: `test_d4_granger_on_non_stationary_levels_uses_differences` (unit),
  `test_granger_on_non_stationary_levels_is_run_on_differences` (integratsiya).
- **Sharh qoidasi 9 (`INTERPRET_PROMPT`).** Test xulosasi H0 orqali yoziladi: H0 matni natijadagi izohdan olinadi,
  p < 0.05 da «H0 rad etildi», aks holda «H0 rad etilmadi». «Isbotlaydi» so‘zi taqiqlangan.

Qayta sinov xuddi shu skript, savollar va mezonlar bilan (oldindan belgilangan, o‘zgartirilmagan):
- log: `docs/audit/logs/2026-12-20-p1-granger-d4-a3ad74e.log`;
- model: lokal `gemma4:e4b`, CPU; stek: `docker compose`, commit `a3ad74e`.

| Savol | Kutilgan | 3 takror | Izoh |
|---|---|---|---|
| Q1 birlik ildiz | `unit_root` | PASS, PASS, PASS | |
| Q2 Granger | `granger` | PASS, PASS, PASS | 3/3 da D4 ishladi: «ln_YHM» ADF p = 0.766, «ln_Investitsiya» ADF p = 0.925 → birinchi farqlar, n = 15 |
| Q3 OLS | `ols` | PASS, PASS, PASS | D1 (log_y) tuzatishi kutilganidek |

**Jami: PASS 9 · WARN 0 · FAIL 0.** Barcha sharhlarda `unverified: []`. Javob vaqti 86–265 s (CPU).

Avvalgi sinov bilan solishtirish:

| Kuzatuv | Oldin (`e32bbeb`) | Keyin (`a3ad74e`) |
|---|---|---|
| Granger darajada nostatsionar qatorlarda | 3/3 (`differences: false`) | 0/3: dastur 3/3 da farqlarga o‘tkazdi va buni yozdi |
| H0 teskari ifodalangan sharh | 1/9 | 0/9 (logdagi ko‘rinadigan qismda) |
| «isbotlaydi» | 1/9 | 0/9 |
| «H0 rad etildi / rad etilmadi» ibora | kam | 6 ta aniq ibora, hammasi p-qiymatiga mos |

Qolgan kuzatuv (ochiq yozildi): 1-takror Q2 sharhida «… Granger sababi emasligini ko‘rsatadi» degan gap bor.
H0 ni rad eta olmaslik bog‘liqlik yo‘qligini isbotlamaydi, shuning uchun bu ibora biroz kuchli. Log sharhning faqat
boshini saqlaydi, shuning uchun tekshiruv shu qism bo‘yicha qilindi.

## 5. Cheklovlar

- To‘liq VAR, IRF, kointegratsiya hisoblanmaydi; katalog buni ko‘rsatadi.
- Qisqa yillik qatorlarda (16 kuzatuv) ADF va Granger testlarining kuchi past; dastur bunga ogohlantiradi.
- AI sharhi faqat lokal `gemma4:e4b` bilan sinaldi. Bulut provayderlari bilan sinalmagan.
- Granger uchun «darajami yoki farqmi»: AI darajani tanlasa va ADF nostatsionarlikni ko‘rsatsa, dastur farqlarga
  o‘tkazadi (D4). Qo‘lda `/api/analysis/runs` orqali chaqirilganda tanlov foydalanuvchida qoladi (ogohlantirish bilan).
  Kointegratsiya tekshirilmaydi: kointegratsiyalangan qatorlarda farqlardagi Granger testi ma’lumotni yo‘qotishi mumkin.
