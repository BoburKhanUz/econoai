# Chuqur tadqiqot: faqat iqtibos belgilaridan iborat qatorlar (2026-12-23)

## Muammo (haqiqiy model, `gemma4:e4b`, CPU)
2026-12-22 dagi chuqur tadqiqotda (run `f6ee588d`) 2-qism «[1]\n[2]\n[3]\n[4]\n[5]» qatorlari bilan tugadi
(`0-part2-tail-run-f6ee588d.txt`). Prompt adabiyotlar ro‘yxatini yozishni taqiqlaydi (qoida 6), lekin model buni
baribir yozdi. `check_review` bu belgilarni iqtibos deb hisobladi: matnda bir marta ham ishlatilmagan [5] manbasi
«keltirilgan» bo‘lib chiqdi, `uncited_sources = []`. Hisobot DOCX’ida ham bu qatorlar qolgan edi.

## Tuzatish (ikki alohida commit)
- `fix(references)`: faqat iqtibos belgisidan iborat qator hech narsani iqtibos qilmaydi. Belgilar baribir to‘g‘ri
  bo‘lishi shart (noto‘g‘ri raqam — `invalid_markers`), lekin `cited` faqat matndagi belgilardan olinadi;
  bunday qatorlar `citation_only_lines` maydonida ko‘rsatiladi. Tavsiyalar tekshiruvida ham shunday ([n] va [R]).
- `fix(deep-research)`: `clean_text` bunday qatorlarni olib tashlaydi (LangGraph qismi, alohida commit).

## Natijalar
| Tekshiruv | Natija |
|---|---|
| `1-replay-run-f6ee588d.log` — saqlangan haqiqiy natija yangi kod bilan (`replay.py`) | 2-qism: avval `cited=[1..5] uncited=[]`; endi `cited=[1,2,3,4] uncited=[5]`, 5 ta yalang‘och qator topildi va `clean_text` ularni olib tashladi. Qolgan 5 qism o‘zgarmadi. |
| `2-demo-deep-fde5572.log` — `demo_scenarios.py --expect-llm --deep --render`, yangi api+worker | 66 PASS, 0 FAIL, 0 WARN (1-ssenariy 15, 2-ssenariy 8, 3-ssenariy 18, 4-ssenariy 24, tozalash 1), 2283 s. Chuqur tadqiqot `ok=True`, `failed_parts=[]`. |

Cheklov: yangi haqiqiy yurishda model yalang‘och qator **yozmadi** (DOCX’da 0 ta), ya’ni bu yurish tuzatish yo‘lini
ishga tushirmadi. Tuzatish haqiqiy model natijasida replay orqali va unit/integratsiya testlari bilan tekshirildi.
Model bu xatoni har safar emas, tasodifan qiladi; qanchalik tez-tez uchrashi o‘lchanmagan.

Replay: `cd services/api && PYTHONPATH=. uv run python ../../docs/audit/logs/2026-12-23-deep-citation-only-lines/replay.py <run.json>` (`research_runs.result`).
