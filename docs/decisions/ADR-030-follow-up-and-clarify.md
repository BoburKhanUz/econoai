# ADR-030: Tahlil yordamchisi — keyingi savollar va aniqlashtiruvchi savol

**Holat:** Qabul qilingan (`app/analysis/followup.py`, `app/analysis/assistant.py`). `/analysis` sahifasi avvalgidek
ishlaydi; suhbatda (`app/chat`) ulash alohida ish.

**Sana:** 2026-12-27

## Kontekst
- Rejalashtiruvchi faqat joriy savol va ustunlarni ko‘rardi. «Endi buni 5 yilga prognoz qil», «xuddi shuni eksport
  uchun ham» kabi savollarda u taxmin qilardi yoki reja tuza olmasdi.
- Savolda ko‘rsatkich aytilmasa ham lokal model ustunni o‘zi tanlab qo‘yardi: foydalanuvchi so‘ramagan tahlilni olardi.
- Vosita mos kelmaganda xabar 14 ta vositani sanardi, lekin shu ma’lumotda nima mumkinligini aytmasdi.

## Qaror
1. **Oldingi qadamlar.** `Prepared.context` — oxirgi 3 ta tahlil qadami (`PriorTurn`: savol, vosita, parametrlar;
   `prior_turns` ularni `messages` va `analysis_runs` dan yig‘adi). Reja so‘roviga ixcham blok bo‘lib, yangi savoldan
   oldin qo‘shiladi: standart qiymatlar va joriy faylda yo‘q ustunlar tushirib qoldiriladi.
   - Natija raqamlari blokka kirmaydi, sharhlash bosqichi esa kontekstni umuman ko‘rmaydi: eski raqam yangi
     natijaniki bo‘lib ko‘rinmasin (CLAUDE.md 10-qoida).
   - Yangi savolda ochiq aytilgani ustun; o‘zi to‘liq savolda oldingilar hisobga olinmaydi.
   - Oldingi savolda shaxsiy ma’lumot bo‘lsa, so‘rov faqat lokal modelga boradi.
2. **Aniqlashtiruvchi savol.** `Prepared.allow_clarify=True` bo‘lsa, model vosita o‘rniga
   `{"clarify": {"question", "options"}}` qaytarishi mumkin. Dastur tekshiradi: 2–4 xil variant, har birida mavjud ustun
   yoki vosita nomi, variantlar bir xil tahlilni bildirmaydi, matn qisqa va lotin yozuvida, savolda berilmagan raqam yo‘q.
   Aks holda bu noto‘g‘ri reja: odatdagi bitta tuzatish urinishi.
   - Hodisalar: `meta`, `clarify {question, options}`, `done {text, clarify: true, check: null, latency_ms}`. Run
     saqlanmaydi.
   - Javobda faqat ustun nomi bo‘lsa («Aholi»), dastur uni aniqlashtirilgan savolga qo‘shib rejalaydi («5 yilga prognoz
     qiling: Aholi»). Sabab: haqiqiy model yolg‘iz «Aholi» ga «mos vosita yo‘q» dedi. Saqlanadigan savol o‘zgarmaydi.
   - Ketma-ket ikki marta so‘ralmaydi: oxirgi qadam aniqlashtirish bo‘lsa, `allow_clarify` hisobga olinmaydi.
3. **Prognozda qoida modeldan ustun** (`forecast_choice`). Haqiqiy model «5 yilga prognoz qiling» savoliga, so‘rovda
   buni taqiqlovchi qoida turganida ham, `ln_YHM` ni tanladi. Shuning uchun prognoz rejalansa-yu, savoldagi hamma so‘z
   umumiy yoki ustun nomining qismi bo‘lsa va kamida ikki ustun teng mos kelsa, savolni dastur o‘zi beradi.
   Bitta notanish so‘z ham bo‘lsa (masalan «iqtisodiy o‘sish») yoki ustun nomi to‘liq aytilsa — model tanlovi qoladi.
   Suhbatda oldingi tahlil bo‘lsa, qoida ishlamaydi: savol o‘shanga ishora qiladi.
4. **«Mos vosita yo‘q» xabari** (kod o‘sha: `not_applicable`) raqamli ko‘rsatkichlarni, davr va obyektlar sonini hamda
   shu ma’lumotga mos 2–3 savol namunasini aytadi (prognoz — faqat kamida 8 davrli vaqt qatorida).

## Haqiqiy model bilan sinov (gemma4:e4b, CPU, 2026-12-27)
Faqat reja bosqichi, har savol bir marta (temperature 0). «Makro» — faqat ustun nomlari sinov uchun tuzilgan jadval.

| Savol | Natija |
|---|---|
| 8 ta oddiy savol (`demo/data`), o‘zgarishdan oldin va keyin | 8/8 da vosita bir xil, ortiqcha savol yo‘q. Ustunlar: korrelyatsiya savolida `Investitsiya_aholi_boshiga` o‘rniga `Investitsiya`; tavsifda `Yil` tushib qoldi |
| Tavsifdan keyin «Endi buni 5 yilga prognoz qil» | `forecast`, `YHM_aholi_boshiga`, 5 |
| Prognozdan keyin «Xuddi shuni Investitsiya uchun ham» | `forecast`, `Investitsiya`, 3 (oldingi davr saqlandi) |
| Paneldan keyin «Endi Mehnat_ulushi ni ham omil sifatida qo‘sh» | `panel`, x = `ln_Investitsiya`, `Mehnat_ulushi` |
| Aniqlashtirishdan keyin «Aholi» | avval «mos vosita yo‘q»; 2-banddagi qo‘shishdan keyin `forecast`, `Aholi`, 5 |
| Aniqlashtirishdan keyin «hosil_t va tushum» | `correlation`, ikkala ustun |
| Prognozdan keyin mustaqil korrelyatsiya savoli | `correlation` — oldingi qadamga bog‘lanib qolmadi |
| «5 yilga prognoz qiling» | qoida matnining dastlabki 2 variantida `ln_YHM` prognozi (xato); yakuniy matnda so‘radi |
| «Nima nimaga ta’sir qiladi?», «Bog‘liqlikni tekshiring», «Kelgusi yillar uchun bashorat bering» (Makro) | so‘radi |
| «YaIMni 3 yilga prognoz qiling» (Makro: jami va jon boshiga) | model `YaIM_jami` ni tanladi, savolni dastur qoidasi berdi |
| «Investitsiyalar qanday o‘zgaradi, prognoz qiling» | so‘ramadi: `Investitsiya` prognozi (ustun nomi to‘liq mos) |
| 5 ta aniq savol | 5/5 da ortiqcha savol yo‘q, 4 tasida reja to‘g‘ri |
| Shulardan «Qaysi ekin zarar ko‘rgan?» | **xato:** 5 ta xarajatdan faqat `ish_haqi` va `ijara` olindi. Eski kodda ham xato: mavjud bo‘lmagan `ugr` ustuni, `plan_failed` |

## Oqibatlar
- Standart qiymatlarda (`context=None`, `allow_clarify=False`) reja so‘rovi avvalgisi bilan aynan bir xil (test bor).
- Savol va variantlar javob xabarining `tool_data` sida saqlanadi (`kind: clarify`, `dataset_id`). Variant matni
  yoki ustun nomi yozilsa, chat router modeli chaqirilmaydi: savol shu jadval bo‘yicha davom etadi. «Ikkinchisi»
  kabi javob tushunilmaydi; boshqa matn yangi savol sifatida routerga boradi.
- `/turn` da oldingi tahlillar faqat o‘sha jadval davom ettirilganda beriladi; yangi rasmiy ma’lumot so‘ralgan
  savol mustaqil rejalashtiriladi.
- Dastur qoidasi (3) faqat prognoz uchun; boshqa vositalarda noaniqlikni model aniqlaydi.
- Tushib qolgan xarajat ustunlari foydani oshirib ko‘rsatadi va hozir ogohlantirilmaydi. Bu shu ADR dan oldingi
  kamchilik, alohida tuzatish kerak.
- Sinov kichik (har savol bir marta) va sharhlash bosqichini qamramaydi.
