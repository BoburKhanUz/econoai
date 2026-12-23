# AI sharhini avtomatik qayta yozish (N-3 tahlil sharhiga) — 2026-12-23

## Muammo
RTX 3060 noutbukdagi `--repeat 3` sinovining 1-takrorida (`logs/2026-12-23-rtx3060/6-demo-x3-31b79e6.log`) model
panel sharhida shunday yozdi: «Mehnat ulushi … koeffitsienti 0.034 bo‘lib, bu ham ijobiy ta’sirni ko‘rsatadi».
Lekin hisoblangan p = 0.4204, ya’ni ta’sir 5% darajada ahamiyatsiz. Tekshiruvchi (`claims.py`) bu ziddiyatni
to‘g‘ri topdi. Ammo tahlil sharhi uchun avtomatik qayta yozish yo‘q edi, shuning uchun xato jumla
foydalanuvchiga ogohlantirish bilan ko‘rsatildi. Mavzular va tavsiyalarda esa qayta yozish N-3 dan beri bor.

## O‘zgarish
- `services/api/app/analysis/assistant.py` (`interpret`):
  - Sharh avval odatdagidek yoziladi, keyin tekshiriladi: natijada yo‘q raqam va hisobga zid gap qidiriladi.
  - Kamchilik topilsa, modelga uning aniq ro‘yxati **bir marta** qaytariladi. Mijozga `rewrite` hodisasi
    boradi, keyin yangi matn `delta` sifatida keladi.
  - Ro‘yxat va so‘rov tavsiyalardagi qayta yozish bilan bir xil funksiyalar orqali tuziladi:
    `app/research/rewrite.py` dagi `problems`, `rewrite_messages`, `strip_preamble` va `problem_count`.
  - Qayta yozilgan matn faqat kamchiligi birinchi matndan ko‘p bo‘lmasa olinadi. Aks holda, yoki so‘rov
    uzilsa, birinchi matn qoladi va xato hodisasi yuborilmaydi.
  - `done` hodisasi va saqlangan `interpretation_meta` quyidagilarni o‘z ichiga oladi: yakuniy `text`,
    uning `check` natijasi, `first_check`, `rewrites`, `rewrite_kept` va `rewrite_error`.
  - Tekshiruv mezoni o‘zgarmadi: kamchilik qolsa, u ko‘rsatiladi.
- Veb (`RunCard`, `AnalysisApp`):
  - `rewrite` hodisasida birinchi matn tozalanadi va «AI matnni bir marta qayta yozmoqda…» ko‘rsatiladi.
  - Yakuniy matn `done.text` dan olinadi.
  - Sharh ostida qayta yozish belgisi chiqadi. U saqlangan sharhlarda ham ko‘rinadi.
- `demo_scenarios.py` sharhdagi qayta yozishni chiqaradi. `smoke_test.py` esa `done` da matn va qayta yozishlar
  soni borligini tekshiradi.

## Testlar (soxta LLM bilan, haqiqiy Postgres)
`tests/integration/test_analysis_assistant.py`:
- **Zid sharh bir marta qayta yoziladi.** Tuzatilgan matn ko‘rsatiladi va saqlanadi. Birinchi tekshiruv
  natijasi (`first_check`) ham saqlanadi.
- **Qayta yozishda kamchilik ko‘paysa, birinchi matn qoladi.**
- **Qayta yozish so‘rovi uzilsa, birinchi matn qoladi** va xato hodisasi yuborilmaydi.
- **Tekshiruvdan o‘tgan matn qayta yozilmaydi.**
- **Mavjud test moslandi:** invented raqam testida endi `rewrite` hodisasi ham kutiladi.

Natija: backend 955 passed, ruff toza; veb: lint, typecheck va build toza.

## Haqiqiy model bilan o‘lchov (CPU, `gemma4:e4b`, Ollama 0.40.24)
Stek shu branch kodidan (`9c7f096`) qayta qurildi. Barcha logdagi matnlar modelning haqiqiy javoblari.

### 1. Odatdagi holat: 10 marta
Demo panelining sharhi 10 marta so‘raldi (`logs/2026-12-23-interpret-rewrite/natural-cpu-x10.*`,
`probes/interpret_rewrite_natural.py`):
- 10 ta birinchi matnning **10 tasi** ham tekshiruvdan o‘tdi: 0 ta tasdiqlanmagan raqam, 0 ta ziddiyat.
- Shuning uchun qayta yozish **bir marta ham ishga tushmadi**.
- Har bir sharh 99–127 s oldi.

Demak bu holat CPU’da kam uchraydi: CPU’dagi oldingi `--repeat 3` sinovida ham ogohlantirish chiqmagan edi.
Qayta yozish yo‘lini haqiqiy model bilan tekshirish uchun 2-o‘lchov qilindi.

### 2. Qayta yozish yo‘li: tuzilgan matn bilan 5 marta
Kirish matni tayyor sharhdan tuzildi (`probes/interpret_rewrite_forced.py`, `MODE=replace`):
- Asos sifatida 1-o‘lchovdagi haqiqiy sharh olindi.
- Undagi to‘g‘ri jumla («…0.034 bo‘lib, u ham 5% darajada ahamiyatli emas») noutbukdagi zid jumla bilan
  aynan almashtirildi.
- Qayta yozish so‘rovi koddagi funksiyalar bilan tuzildi va haqiqiy modelga 5 marta yuborildi.

| Urinish | Kamchilik: avval → keyin | Qayta yozish olindimi | Mehnat ulushi haqidagi yangi jumla |
|---|---|---|---|
| 1 | 1 → 0 | ha | «…0.034 bo‘lib, u ijobiy ta’sirni ko‘rsatadi, ammo 5% darajada ahamiyatsiz.» |
| 2 | 1 → 0 | ha | «…bu ijobiy ta’sirni ko‘rsatadi, ammo p-qiymati 0.4204 bo‘lib, shuning uchun bu ta’sir 5% darajada ahamiyatsiz.» |
| 3 | 1 → 0 | ha | «…u ijobiy ta’sirni ko‘rsatadi, ammo 5% darajada ahamiyatli emas.» |
| 4 | 1 → 0 | ha | «…u ijobiy ta’sirni ko‘rsatsa-da, 5% darajada ahamiyatsiz hisoblanadi (p = 0.4204).» |
| 5 | 1 → 0 | ha | «…bu ijobiy ta’sirni ko‘rsatadi, lekin 5% darajada ahamiyatsiz hisoblanadi.» |

Bir urinish 45–54 s oldi.

Qo‘shimcha `MODE=append` sinovi ham bajarildi: zid jumla almashtirilmay, to‘g‘ri jumla yoniga qo‘shildi.
Natija 5/5 olindi, 5/5 holatda kamchilik 0 ga tushdi. Bu sinov kuchsizroq, chunki model zid jumlani shunchaki
olib tashlashi ham kifoya.

## Regressiya (shu stek, haqiqiy model)
- `smoke_test.py --expect-llm`: ALL PASSED (82 PASS, 0 FAIL). Bunga yangi tekshiruv ham kiradi: «done carries the
  checked text and the rewrite count (N-3)».
- `demo_scenarios.py --expect-llm --render`: 1/1 o‘tdi (1066 s, 61 PASS, ogohlantirishsiz); sharhda 3 ta jumla tekshirildi, ziddiyat 0, qayta yozish kerak bo‘lmadi. Loglar: `logs/2026-12-23-interpret-rewrite/smoke-9c7f096.log`, `demo-render-9c7f096.log`.

## Cheklovlar
- **Yangi qadam GPU’da sinalmagan.** Noutbukda shu kod bilan `--repeat 3` qayta bajarilishi kerak.
- **O‘zgarish faqat xato chiqqanda seziladi.** Qayta yozish faqat tekshiruv kamchilik topganda ishlaydi.
  O‘shanda sharh bir qo‘shimcha model chaqiruvi qadar uzayadi: CPU’da ~50 s, GPU’da qisqaroq.
- **Yangi jumla ham mukammal emas.** Unda «ijobiy ta’sirni ko‘rsatadi» degan ibora qoladi, lekin darhol
  «5% darajada ahamiyatsiz» deb aniqlashtiriladi. Tekshiruvchi buni ziddiyat deb hisoblamaydi. Qat’iyroq
  ifoda «ishorasi musbat, lekin ahamiyatsiz» bo‘lardi.
- **Tekshiruvchi kalit so‘zlarga tayanadi** (`claims.py`). U topmagan xato qayta yozishga ham sabab bo‘lmaydi.
