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

## 4. Topilgan nuqsonlar (tuzatilmagan — alohida tasdiq bilan)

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
