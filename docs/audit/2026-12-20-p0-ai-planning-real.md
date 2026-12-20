# P0-2: tahlilda AI vosita tanlashining real model bilan sinovi

**Sana:** 2026-12-20 · **Kod:** `develop` `dea0fc1` (stek image’lari `b3f4c45` dan, ilova kodi bir xil)
**Model:** `.env` dagi `gemma4:e4b` (Ollama, faqat CPU, `LLM_OLLAMA_THINK=off`, `LLM_OLLAMA_MAX_CONTEXT=8192`)
**Manba:** konsepsiyaga muvofiqlik auditi, §15 P0-2: «Tahlilda AI vosita tanlashini (vositasiz savol) real model
bilan sinash. O‘tmasa, namoyishda vositani aniq tanlash.»
**To‘liq log:** [`logs/2026-12-20-p0-ai-planning-real-dea0fc1.log`](logs/2026-12-20-p0-ai-planning-real-dea0fc1.log)
**Skriptlar:** [`probes/`](probes/) (`p0_ai_planning.py`, `p0_interpret.py`; stek ishlab turganda takrorlanadi)

Kod o‘zgartirilmagan. Har bir sinov ishlab turgan `docker compose` stekiga HTTP orqali (veb UI bilan bir xil
endpointlar), vaqtinchalik foydalanuvchi bilan bajarildi; foydalanuvchi oxirida o‘chirildi. Ma’lumotlar:
`demo/data/` (SIAT, CC BY 4.0).

## 1. Nima sinaldi

| # | Yo‘l | Endpoint | UI dagi joyi |
|---|---|---|---|
| A | Vositasiz savol: AI vositani tanlaydi, dastur hisoblaydi, AI sharhlaydi | `POST /api/analysis/ask` (`tool` yo‘q) | «AI tahlil yordamchisi» (`AnalysisApp.tsx` `askAi()` — doim vositasiz yuboradi) |
| B | Vosita qo‘lda hisoblangan, so‘ng AI sharhi | `POST /api/analysis/runs/{id}/interpret` | natija kartasidagi «AI sharhi» tugmasi (body `{}`) |

Qabul mezonlari sinovdan **oldin** skriptda belgilangan:
- **PASS** — kutilgan vosita tanlandi, natija hisoblandi, sharhdagi barcha raqamlar tekshiruvdan o‘tdi;
- **WARN** — ruxsat etilgan muqobil vosita (panel savolida `ols`) yoki tekshirilmagan raqam bor;
- **FAIL** — noto‘g‘ri vosita, natija yo‘q yoki xato.
- Ob-havo savoli uchun PASS — `tool: null` va `not_applicable` xatosi.

## 2. Natijalar

### 2.1. A yo‘li — AI vosita tanlashi (RUN 2, 6 savol × 3 takror)

**Jami: PASS 13 · WARN 5 · FAIL 0** (`EXIT=0`). Bir chaqiriq ≈ 82–134 s (Q6 ≈ 15 s).

| Savol | Kutilgan | Tanlangan (3 takror) | Baho | Izoh |
|---|---|---|---|---|
| Q1 panel: «Hududlarda aholi jon boshiga investitsiyalar YHMga qanday ta’sir qiladi?» | `panel` | `ols` ×3 | WARN ×3 | Panel tuzilma (hudud × yil) e’tiborga olinmagan. Bundan tashqari `y=ln_YHM` bilan `log_y: true` — **ikki marta logarifm**. Raqamlar tekshiruvi toza, lekin model iqtisodiy jihatdan noto‘g‘ri. |
| Q2 prognoz | `forecast` | `forecast` ×3 | PASS ×3 | Mezon bo‘yicha o‘tdi, lekin `time: null` — davrlar yil emas, qator tartibi: sharhda «17-yil, 18-yil» (2026–2028 o‘rniga). |
| Q3 korrelyatsiya | `correlation` | `correlation` ×3 | PASS ×3 | r = 0.9904, p = 1.93e-13. |
| Q4 tavsifiy statistika | `describe` | `describe` ×3 | PASS ×1, WARN ×2 | Tekshirilmagan `179144.0`: Investitsiya o‘rtachasi 179144.25 ni yaxlitlab yozgan. O‘ylab topilgan raqam emas; tekshiruvchi to‘g‘ri belgiladi. |
| Q5 OLS | `ols` | `ols` ×3 | PASS ×3 | `log_y: false`, to‘g‘ri. |
| Q6 ob-havo (doiradan tashqari) | yo‘q | `null` ×3 | PASS ×3 | `not_applicable`, sabab ko‘rsatilgan. |

Birinchi urinish (logda «ABORTED») Docker daemon qayta ishga tushirilgandan keyin Ollama ulanmagani uchun
to‘xtatildi (infratuzilma, model javobi emas). Model isitildi va RUN 2 to‘liq qayta bajarildi. Ikkalasi ham logda.

### 2.2. B yo‘li — panel qo‘lda + «AI sharhi» (RUN 3 va RUN 4)

Panel namoyish sozlamalari bilan hisoblandi (`ln_YHM` ~ `ln_Investitsiya` + `Mehnat_ulushi`, Hudud × Yil,
«Taqqoslash», vaqt effektlari): HTTP 201, Hausman p = 3.50e-24, afzal model FE.

| Run | Savol | Takror | Natija | Tekshiruv |
|---|---|---|---|---|
| RUN 3 | «Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang.» | 2 | PASS ×2 (99 s, 82 s) | 6/6 va 6/6 raqam tasdiqlandi |
| RUN 4 | bo‘sh (veb tugma kabi, body `{}`) | 2 | PASS ×2 (87 s, 91 s) | 7/7 va 6/6 raqam tasdiqlandi |

Sharhlar FE modeliga tayanadi (Hausman p < 0.05). Ular `ln_Investitsiya` koeffitsiyentini 0.116 (p = 0.074,
5% darajada ahamiyatsiz) deb to‘g‘ri yozadi. Logda har bir sharhning faqat boshlanishi saqlangan (300–400 belgi),
shuning uchun matnning qolgan qismi bu yerda baholanmaydi.

## 3. Xulosa va namoyish qarori

1. **A yo‘li namoyish uchun to‘liq o‘tmadi.** Oddiy savollarda (prognoz, korrelyatsiya, tavsif, OLS, doiradan
   tashqari) vosita to‘g‘ri tanlanadi. Lekin namoyishning asosiy savoli — panel — 3/3 holatda `ols` bilan va ikki
   marta logarifm bilan hisoblanadi. Prognozda davrlar yil o‘rniga tartib raqami bo‘ladi.
2. **Audit qoidasi qo‘llanadi:** «O‘tmasa, namoyishda vositani aniq tanlash». Namoyishning 2-senariysi endi
   B yo‘li bilan: panel qo‘lda hisoblanadi, so‘ng «AI sharhi» bosiladi. B yo‘li real model bilan 4/4 PASS.
   Yo‘riqnoma yangilandi: `docs/user-guide/namoyish-senariylari.md` (2-senariy, 3-qadam).
3. `scripts/demo_scenarios.py` 2-senariysi allaqachon vositani aniq beradi (`tool: "panel"` + parametrlar).
   Avtomatik qabul natijalari (PR #11, 3/3) shu yo‘lga tegishli; ularga ta’sir yo‘q.
4. Namoyishda «AI tahlil yordamchisi»ga erkin savol **ko‘rsatilmaydi**. Ko‘rsatilsa, faqat oddiy savol bilan
   (masalan, korrelyatsiya) va natija oldindan tekshirilgan bo‘lishi kerak.

## 4. Topilgan nuqsonlar (tuzatildi — §6 ga qarang)

| # | Nuqson | Joy | Taklif (deterministik, LLM ga bog‘liq emas) |
|---|---|---|---|
| D1 | `log_y: true` allaqachon logarifm bo‘lgan ustunga (`ln_` prefiksi) qo‘llanadi | `analysis/regression.py:48`; `validate_plan` buni ushlamaydi | `validate_plan` da `ln_`/`log_` ustun uchun `log_y` ni olib tashlash va `corrections` ga yozish |
| D2 | Prognozda `time` bo‘sh qolsa, davr — qator tartibi | `analysis/forecast.py:41` | Rejada `time` bo‘sh va ma’lumotda yil ustuni (`Yil`/`year`, butun sonli, monoton) bo‘lsa, uni avtomatik qo‘yish |
| D3 | Panel tuzilmali ma’lumotda AI `ols` tanlaydi | `analysis/assistant.py` `_plan` (rejalovchi prompti) | Rejalovchiga ma’lumot tuzilmasi haqida ishora berish (obyekt × vaqt takrorlanadi); D1–D2 bilan birga real model bilan qayta sinash |

Har biri uchun birlik testi va shu skriptlar bilan real model qayta sinovi kerak. GPU noutbukda (P0-1) natija
boshqacha bo‘lishi mumkin — u yerda ham `probes/p0_ai_planning.py` ni ishlatish tavsiya etiladi.

## 5. Sinalmagan

- GPU (RTX 3060) dagi xatti-harakat — noutbuk ulanmagan.
- Boshqa modellar (`qwen2.5:0.5b` faqat CI da, bu sinovda emas).
- Sharh matnining to‘liq sifati (logda qisqartirilgan).
- Veb brauzer orqali qo‘lda bosish: B yo‘li veb tugma yuboradigan aynan shu so‘rov bilan sinaldi (body `{}`),
  lekin brauzerda emas. Brauzer e2e (Playwright) natija kartasini tekshiradi, «AI sharhi» tugmasini esa bosmaydi.

## 6. Tuzatishdan keyin (2026-12-20, `feature/plan-validation`)

Foydalanuvchi tasdig‘i bilan D1–D3 tuzatildi. Hammasi deterministik, LLM ga bog‘liq emas:
- `app/analysis/structure.py` — vaqt ustunini va panel ma’lumotida obyekt ustunini aniqlaydi, faqat nomzod
  bitta va bir ma’noli bo‘lsa;
- `assistant.adjust_plan` — tasdiqlangan rejani tuzatadi; har bir tuzatish `plan` hodisasida `adjustments`
  maydoni bilan qaytadi va UI da «reja tuzatildi» belgisi bilan ko‘rsatiladi;
- rejalovchi promptiga ma’lumot tuzilmasi va logarifm ustunlari haqida ishora qo‘shildi.

| Nuqson | Tuzatish |
|---|---|
| D1 | `ln_`/`log_` ustunga `log_y` qo‘llanmaydi |
| D2 | `time` bo‘sh va ma’lumot vaqt qatori bo‘lsa, yagona vaqt ustuni qo‘yiladi |
| D3 | Panel ma’lumotida `ols` → `panel` (`model: compare`, ya’ni pooled OLS ham FE/RE yonida chiqadi). Almashtirish qilinmaydigan holatlar: `log_y` daraja o‘zgaruvchisiga so‘ralgan bo‘lsa (panel vositasida `log_y` yo‘q) yoki obyekt/vaqt ustuni regressor bo‘lsa |

**Testlar (real bajarilgan):**
- `tests/unit/test_analysis_structure.py` — 16 ta test;
- integratsiya testi `test_real_model_mistakes_are_corrected_and_reported` — real model P0-2 da bergan aynan
  o‘sha rejalarni demo fayllarda qayta o‘ynaydi;
- backend jami: 440 passed;
- mutatsiya tekshiruvi: `adjust_plan` o‘chirilsa, 4 ta test yiqiladi.

**Real model bilan qayta sinov** — o‘sha skript va o‘sha mezonlar, 6 savol × 3, log
[`logs/2026-12-20-p0-ai-planning-real-fix-b46c40b.log`](logs/2026-12-20-p0-ai-planning-real-fix-b46c40b.log).
Natija: **PASS 15 · WARN 3 · FAIL 0** (oldin 13 · 5 · 0).

| Savol | Oldin | Keyin | Nima o‘zgardi |
|---|---|---|---|
| Q1 panel | WARN ×3 (`ols`, log(log)) | PASS ×3 (`panel`) | AI hali ham `ols` tanlaydi (bir marta `log_y: true` bilan). D3 (va bir marta D1) uni tuzatdi; tuzatish rejada ko‘rsatilgan |
| Q2 prognoz | PASS ×3, lekin «17-yil» | PASS ×3, 2026–2028 | AI `time: "Yil"` ni o‘zi yozdi (prompt ishorasi). D2 ishga tushmadi |
| Q3 korrelyatsiya | PASS ×3 | PASS ×3 | — |
| Q4 tavsif | PASS ×1, WARN ×2 | WARN ×3 | O‘sha `179144.0` (o‘rtacha 179144.25 ni noto‘g‘ri aniqlikda yozish). D1–D3 ga aloqasi yo‘q, tekshiruvchi to‘g‘ri belgilaydi. **Tuzatilmagan** |
| Q5 OLS | PASS ×3 | PASS ×3 | Bu safar AI `ln_YHM` ga `log_y: true` qo‘ydi (oldin qo‘ymagan edi) — D1 uni 3/3 tuzatdi |
| Q6 ob-havo | PASS ×3 | PASS ×3 | — |

**Cheklovlar:**
- AI panel savoliga o‘zi `panel` ni tanlamaydi; to‘g‘ri natija dastur tuzatishi hisobiga.
- Avtomatik panel vaqt effektlarisiz va AI tanlagan o‘zgaruvchilar bilan hisoblanadi. Namoyishda 2-senariy
  qo‘lda sozlangan panel bilan qoladi.
- GPU va boshqa modellar bilan sinalmagan.

## 7. Yaxlitlash tuzatishidan keyin (Q4, `feature/describe-rounding`)

**Sabab.** §6 dagi qolgan WARN (Q4, `179144.0`) model xatosi emas edi. Biz uni modelga o‘zimiz shunday
yuborganmiz. `result_for_prompt` raqamlarni `float(f"{v:.6g}")` bilan yaxlitlardi: Investitsiya o‘rtachasi
179144.25 → `179144.0`. Model shu qiymatni aynan ko‘chirgan. Tekshiruvchi esa uni to‘g‘ri rad etgan, chunki
bir o‘nlik xonada 0.25 farq bor.

**Tuzatish** (`c7d94d0`, `assistant._round`):
- butun songa yaxlitlanadigan qiymat butun son sifatida yuboriladi;
- 1e5 va undan katta qiymatlarda butun qismning barcha raqamlari saqlanadi (oldin 1234567.8 → 1234570.0);
- shu funksiya tavsiyalar promptida ham ishlatiladi.

**Prompt tekshiruvi** — [`probes/q4_prompt_check.py`](probes/q4_prompt_check.py), LLM siz, shu kod bilan:

```
computed mean of Investitsiya: 179144.25
value in the prompt now:       179144
old rounding would send:       179144.0
```

Natija deterministik: bir xil fayl va bir xil kod bir xil promptni beradi. Shuning uchun uchala takrorda ham
modelga `179144` uzatilgan.

**Real model bilan qayta sinov** — o‘sha skript, o‘sha PASS/WARN/FAIL mezonlari, 6 savol × 3. Log:
[`logs/2026-12-20-p0-ai-planning-real-rounding-c7d94d0.log`](logs/2026-12-20-p0-ai-planning-real-rounding-c7d94d0.log).

| Savol | P0-2 (`dea0fc1`) | D1–D3 dan keyin (`b46c40b`) | Yaxlitlashdan keyin (`c7d94d0`) |
|---|---|---|---|
| Q1 panel | WARN ×3 | PASS ×3 | PASS ×3 (`panel`: AI `ols` tanlagan, D3 almashtirgan 3/3; bir marta D1 ham) |
| Q2 prognoz | PASS ×3 («17-yil») | PASS ×3 | PASS ×3 (`time: "Yil"` ni AI o‘zi yozgan, 2026–2028) |
| Q3 korrelyatsiya | PASS ×3 | PASS ×3 | PASS ×3 |
| Q4 tavsif | PASS ×1, WARN ×2 | WARN ×3 | **PASS ×3** |
| Q5 OLS | PASS ×3 | PASS ×3 | PASS ×3 (AI `log_y: true` so‘ragan, D1 tuzatgan 3/3) |
| Q6 ob-havo | PASS ×3 | PASS ×3 | PASS ×3 (`not_applicable`) |
| **Jami** | **13 · 5 · 0** | **15 · 3 · 0** | **18 · 0 · 0** |

Q4 tafsiloti (raqamlar tekshiruvi, har bir takror):

| Takror | Tekshirilgan raqamlar | Model yozgani | Tekshirilmagan |
|---|---|---|---|
| 1 | 15 | `179144` | yo‘q |
| 2 | 21 | `179144` | yo‘q |
| 3 | 16 | `179144` | yo‘q |

Model javobi prompt aniqligini saqlagan: `179144.0` yoki o‘ylab topilgan o‘nlik yo‘q. Tekshiruvchi `179144`
ni 179144.25 bilan butun son aniqligida (±0.5) tasdiqlagan.

**Testlar (real bajarilgan):**
- `tests/unit/test_assistant_plan.py` ga 9 ta yangi test: yaxlitlash holatlari va Q4 regressiyasi;
  tuzatish olib tashlansa, 5 tasi yiqiladi;
- backend jami: 449 passed;
- frontend: lint, typecheck va build o‘tdi (bu branchda frontend o‘zgarmagan).

**Cheklovlar:** GPU va boshqa modellar bilan sinalmagan. Bitta CPU sinovi (18 chaqiriq) — model xatti-harakati
boshqa ishga tushirishda farq qilishi mumkin.
