# Chuqur tadqiqot: «Kirish»dagi tuzilish gapi — prompt qoidasi va haqiqiy model bilan o‘lchov

Sana: 2026-12-22. Branch: `feature/deep-intro-citation` (develop `29e7287` dan).
Model: lokal Ollama `gemma4:e4b` (CPU, kontekst 8192). Bulut provayderlari o‘chiq.

## Muammo

Kirish prompti (`app/research/deep/prompts.py`, `INTRO_SYSTEM`) ikkinchi xatboshini so‘rardi:
«hisobot qaysi kichik savollarni qaysi tartibda ko‘rib chiqishi (bir gap bilan)». Bu xatboshida manba
raqami bo‘lmaydi. Shuning uchun iqtibos tekshiruvi (har bir xatboshida kamida bitta `[n]`) uni ushlaydi.

- R-2 o‘lchovida (`docs/audit/2026-12-21-r2-citation-checks.md`) 1-chuqur tadqiqotning `Kirish` qismi
  2 marta avtomatik qayta yozishdan keyin ham shu sabab bilan yiqilgan edi.
- Tekshiruv **o‘zgartirilmadi**: tuzilishni tavsiflovchi gap ham tekshiriladi (N-3 dagi qoida bilan bir xil).

## O‘lchov usuli

To‘liq chuqur tadqiqot CPU da taxminan 20 daqiqa oladi va OpenAlex 429 cheklovlariga uchraydi. Shuning uchun
`docs/audit/probes/deep_intro_probe.py` faqat grafning kirish bosqichini qayta ishga tushiradi:

- yozish (`synthesis_messages("intro", …)`, 900 token);
- `clean_text` va `check_part`;
- muvaffaqiyatsiz bo‘lsa, ko‘pi bilan 2 marta qayta yozish (`revise_messages`, `problem_count` bo‘yicha qabul).

Kirish ikkita saqlangan haqiqiy chuqur tadqiqot natijasi ustida yoziladi:
`docs/audit/logs/2026-12-20-stage6-deep-rep{2,3}-0a9deec.json`. Ulardan haqiqiy bo‘limlar, 19 va 17 manba
olinadi. Har bir prompt holati uchun 5 takror × 2 natija = **10 ta yozish**.

Grafdan farqlari:

- Probe kirishni bo‘limlarning **yakuniy** (qayta yozilgan bo‘lishi mumkin) matni ustida yozadi. Grafda kirish
  bo‘limlar tekshirilishidan oldin yoziladi.
- Probe `local_only=True` bilan chaqiradi, graf esa `False` bilan. Bulut o‘chiq bo‘lgani uchun ikkalasida bir xil
  lokal model ishlaydi.

## Natijalar (haqiqiy model, `docs/audit/logs/2026-12-22-deep-intro-*`)

| Prompt | Birinchi qoralama `ok` | Yakuniy `ok` | Qayta yozishlar | Tuzilish gapi bor | Tuzilish gapining o‘zida `[n]` |
|---|---|---|---|---|---|
| Baseline (develop) | 6/10 | 8/10 | 7 | 10/10 | 4/10 gap |
| 1-qoida: gap iqtibosli xatboshining oxirida (`3370f9c`) | 9/10 | **10/10** | 1 | 10/10 | **9/11 gap** |
| 1-qoida + «bu gapga manba raqami qo‘ymang» (`ff044a0`) | 9/10 | **10/10** | 1 | 10/10 | **0/11 gap** |

Batafsil: `docs/audit/logs/2026-12-22-deep-intro-analysis.txt` (`deep_intro_analyse.py` chiqishi).

- **Baseline yiqilishlari.** Birinchi qoralamadagi 4 ta yiqilishning hammasida iqtibossiz «Ushbu hisobot/tadqiqot
  … ko‘rib chiqadi» xatboshisi bor. 2 tasi 2 marta qayta yozishdan keyin ham tuzalmadi. Boshqa turdagi xato
  (noto‘g‘ri `[n]`, tekshirilmagan son) birorta ham bo‘lmadi.
- **1-qoida.** Model gapni iqtibosli xatboshiga qo‘shdi va iqtibos tekshiruvi o‘tdi. Lekin 11 ta tuzilish gapining
  9 tasiga o‘zining manba raqamini qo‘shdi, masalan: «Ushbu tadqiqot … o‘rganadi [1, 9]». Bu — da’vo bo‘lmagan,
  hisobot rejasini aytayotgan gapga qo‘yilgan bezak iqtibos. Tekshiruv buni ushlamaydi, lekin o‘quvchini
  chalg‘itadi. Shuning uchun 2-qoida qo‘shildi.
- **2-qoida bilan.** 10/10 kirish tekshiruvdan o‘tdi. Tuzilish gapi 10 ta matnning hammasida saqlandi va birortasida
  ham manba raqami yo‘q. Yagona birinchi qoralama yiqilishi (yana alohida xatboshi) birinchi qayta yozishda
  tuzaldi.
- **Uzunlik.** Prompt 150 so‘zgacha so‘raydi; yakuniy matnlar 59–132 so‘z. 2-qoida bilan 9 tasi bitta xatboshi,
  1 tasi ikkita.

## Testlar

- `tests/unit/test_deep_research_graph.py`: promptda joylashuv qoidasi, Noto‘g‘ri/To‘g‘ri misol va «manba raqami
  qo‘ymang» qoidasi borligi, eski «ikkinchisi —» xatboshi talabi yo‘qligi tekshiriladi.
- `uv run pytest -q tests/unit/test_deep_research_graph.py` — 42 passed; `ruff check`, `ruff format --check` — toza.
- To‘liq backend to‘plami va CI — PR da.

## Cheklovlar

- Bitta model, 2 ta savol konteksti (ikkalasi ham investitsiya–o‘sish mavzusida), har holatda 10 ta yozish.
  Natija shu sharoit uchun; boshqa mavzu va modelda takrorlanishi kafolatlanmaydi.
- To‘liq chuqur tadqiqot (`demo_scenarios.py --expect-llm --deep`) yangi prompt bilan ishga tushirilmadi.
  Kirish bosqichi alohida o‘lchandi.
- Vaqt taqqoslanmaydi. Baseline paytida Ollama ga parallel Playwright LLM testlari ham so‘rov yuborgan
  (baseline 2077 s, keyingilari 1148 s va 961 s).
- Tuzilish gapi `(Ushbu|Mazkur|Bu) (hisobot|tadqiqot)` naqshi bilan sanaldi. Boshqacha ifodalangan gap
  sanalmagan bo‘lishi mumkin.
- 1-qoida holatidagi bir matnda gap oxirida `¹` izoh belgisi qoldi (`clean_text` faqat izoh qatorlarini tozalaydi).
  2-qoida holatida bunday holat uchramadi.
