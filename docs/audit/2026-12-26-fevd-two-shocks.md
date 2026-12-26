# FEVD: bir gapda ikki zarba — juftlik tekshiruvi (2026-12-26)

Oldingi holat: [`2026-12-26-fraction-percent.md`](2026-12-26-fraction-percent.md), «Topilgan, lekin bu PR da
tuzatilmagan».

## Muammo
Haqiqiy model (frac-b fevd2) yozgan gap:

> «2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 7.38% ulushini tashkil etadi, YaIM
> zarbasi esa 20.89% ulushini tashkil etadi.»

- Jadvalda 7.38% — YaIM zarbasining *investitsiya*dagi ulushi. Investitsiya zarbasining YaIM dagi ulushi esa
  79.1%. 5- va 10-yil gaplarida ham xuddi shunday xato bor (16.59%, 16.74%).
- `_fevd_findings` gapni faqat bitta zarba va bitta qator bo‘lsa tekshirardi. Bir gapda ikki zarba bo‘lgani uchun
  bu gaplar tekshiruvdan chetda qolardi.

## Tuzatish (`app/analysis/claims.py`)
- Gapda bitta qator va kamida ikkita zarba bo‘lsa, gap «, » va «;» bo‘yicha bo‘laklarga ajratiladi.
- Bo‘lak faqat quyidagi holatda tekshiriladi:
  - unda roppa-rosa bitta zarba bor;
  - zarba bo‘lakdagi ulushlardan oldin yozilgan.

  Shuning uchun ulush hech qachon o‘zidan keyin yozilgan zarbaga berilmaydi. «7.38% qismini investitsiya
  zarbasi, 20.89% qismini YaIM zarbasi tushuntiradi» kabi gap tekshirilmaydi.
- Ulush tekshiruvi bitta zarbali gaplardagi tekshiruv bilan bir xil (`_wrong_pair` — umumiy funksiya).
- **Qo‘shimcha (live sinovda topilgan, oldindan bor soxta belgi):** «investitsiya va iste’mol zarbalarining
  ulushlari 0.05% va 0.19%» gapida faqat «iste’mol» zarba deb o‘qilardi va 0.05 unga berilardi. Aslida 0.05 —
  investitsiya zarbasining to‘g‘ri ulushi. Endi «X va Y zarbalari» (va, hamda, vergul) ikkala qatorni zarba deb
  oladi. Bunday gap tekshirilmaydi.

## Tekshiruv (haqiqiy bajarilgan)
**Saqlangan haqiqiy matnlar** (`2026-12-26-claims-new-tools`, `2026-12-26-fraction-percent`; 10 ta yakuniy matn
va 3 ta birinchi matn):
- frac-b fevd2 yakuniy matni: 3 ta yangi belgi (7.38, 16.59, 16.74) — kutilganidek;
- boshqa matnlardagi juftlik belgilari o‘zgarmadi;
- yangi soxta belgi chiqmadi.

**Live sinov:** `gemma4:e4b`, CPU, [`probes/claims_new_tools_probe.py`](probes/claims_new_tools_probe.py),
fevd2 va fevd1 × 2 marta. Natijalar: [`logs/2026-12-26-fevd-two-shocks/`](logs/2026-12-26-fevd-two-shocks/).

| Run | Birinchi matn | Qayta yozish | Yakuniy matn |
|---|---|---|---|
| t1 fevd2 | toza | yo‘q | toza |
| t1 fevd1 | toza | yo‘q | toza |
| t2 fevd2 | 3 ta «kasr foiz belgisi bilan» | 1, olindi | toza |
| t2 fevd1 | 7 ta belgi: 5 ta «kasr foiz belgisi bilan», 1 ta boshqa davr, 1 ta juftlik | 1, olindi | toza |

- t2 fevd1 dagi juftlik belgisi («0.05») yuqoridagi soxta belgi edi. U tuzatildi; qolgan 6 ta belgi haqiqiy
  xato.
- 4 ta live run da model ikki zarbali gapda ulushni noto‘g‘ri juftlikka yozmadi. Shuning uchun yangi tekshiruv
  faqat saqlangan matnlarda va unit testlarda ishlagani ko‘rindi, live run da emas.

Unit testlar: `tests/unit/test_analysis_claims_new_tools.py` — haqiqiy matn (3 ta belgi), to‘g‘ri ulushlar,
zarbadan oldin yozilgan ulushlar, ikkinchi bo‘lakdagi xato, «X va Y zarbalari».

## Cheklovlar
- Bo‘laklarga faqat «, » va «;» bo‘yicha ajratiladi. «… 7.38%, YaIM esa 20.89%» kabi zarba so‘zisiz yozilgan
  ikkinchi bo‘lak tekshirilmaydi.
- Bir bo‘lakda ikkita zarba bo‘lsa, bo‘lak tekshirilmaydi.
