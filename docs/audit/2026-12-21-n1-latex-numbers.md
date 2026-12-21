# N-1: AI sharhidagi LaTeX formatidagi sonlar — tuzatish va haqiqiy model bilan tekshiruv

Sana: 2026-12-21. Asos: `develop` `02d4ba4`. Backlog bandi N-1 (`docs/audit/overnight-completion-report.md`, P0).
Barcha LLM sinovlari **CPU** da (4 vCPU, GPU yo‘q), Ollama `gemma4:e4b`.

## Muammo

Prompt «LaTeX ishlatmang» deydi, lekin lokal model baribir LaTeX yozadi. Raqam tekshiruvi (`app/analysis/numbers.py`)
bu yozuvni o‘qiy olmay, haqiqiy sonni «tekshirilmagan» deb ko‘rsatardi (qoida 10 bo‘yicha noto‘g‘ri ogohlantirish):

| Qayerda (haqiqiy chiqish, integratsiya `d93ae82`) | Matn | Natija |
|---|---|---|
| Namoyish, tavsiyalar (WARN) | `$p = 3.50124\mathrm{e}-24 < 0.05$` | `unverified=['3.50124']` |
| AI OLS sharhi | `$1.18\text{e-}16$`, `$1.25\text{e-}06$` | `unverified=['1.18', '1.25']` |

`3.50 \times 10^{-24}` ko‘rinishi avvaldan o‘qilardi; `\mathrm{e}` / `\text{e-}` ko‘rinishi o‘qilmasdi.

## Tuzatish

1. `normalize_latex()` (`numbers.py`): sonlar ajratib olinishidan oldin
   - `\text`, `\mathrm`, `\rm`, `\textrm`, `\mathit`, `\operatorname` ichidagi `e`/`E` daraja yozuvi → `1.18e-16`;
   - `3{,}5` (LaTeX o‘nli vergul) → `3,5`; `12\,345` (ingichka bo‘shliqli minglik) → `12 345`.
   Faqat raqam, ishora va ajratgichlar o‘zgaradi; `\text{ln\_Investitsiya}` kabi so‘zlarga tegilmaydi.
   Noto‘g‘ri qiymat avvalgidek ushlanadi (`4.2\mathrm{e}-24` ≠ `3.50e-24`).
2. Prompt: sharh (`assistant.py`, 7-qoida) va tavsiyalar (`recommendations.py`, 6-qoida) ga «Noto‘g‘ri / To‘g‘ri»
   misoli qo‘shildi.
3. Testlar: `tests/unit/test_analysis_numbers.py` ga yuqoridagi haqiqiy matnlar va noto‘g‘ri qiymat holatlari.
   `uv run pytest -q`: **694 passed**, 17 deselected; `ruff` toza.

Mezon (PASS/WARN chegarasi) o‘zgartirilmadi: tekshiruv faqat yozuvni o‘qiydigan bo‘ldi, yumshatilmadi.

## Haqiqiy model bilan tekshiruv

Log: `docs/audit/logs/2026-12-21-n1-probe-features.log` (`docs/audit/probes/probe_features.py 3`, api shu branchdan
qurilgan).

| Sharh | Natija |
|---|---|
| OLS #1 | 8 son, `unverified=[]` |
| OLS #2 | 11 son, `unverified=[]` (matnda `$R^2$` belgisi bor, son emas) |
| OLS #3 | 7 son, `unverified=['0.9915']` — **to‘g‘ri ushlangan**: haqiqiy R² = 0.991590…; 4 xonagacha yaxlitlansa 0.9916, model kesib yozgan. LaTeX bilan bog‘liq emas |
| Prognoz #1–#3 | 16 / 14 / 9 son, hammasi `unverified=[]` |

Tavsiyalar (prompt o‘zgargan ikkinchi joy), log `docs/audit/logs/2026-12-21-n1-recommendations.log`
(`docs/audit/probes/n1_recommendations.py 3`): namoyishdagi gipoteza run’i (panel, Hausman p = 3.50e-24 — avvalgi
WARN aynan shu son edi), faqat [R] bilan (saqlangan manbasiz: OpenAlex kunlik limiti tugagani uchun).

| Tavsiyalar | Natija |
|---|---|
| #1 (234 s) | `ok=True`, 13 son, `unverified=[]`, p-qiymat `3.50e-24` oddiy matnda, LaTeX yo‘q |
| #2 (230 s) | `ok=True`, 10 son, `unverified=[]`, `3.501e-24`, LaTeX yo‘q |
| #3 (153 s) | `ok=True`, 8 son, `unverified=[]`, `3.50124e-24`, LaTeX yo‘q |

- 9 ta chiqishning (6 sharh, 3 tavsiya) hech birida LaTeX tufayli noto‘g‘ri «tekshirilmagan» son bo‘lmadi. Ularda model
  LaTeX formatidagi son yozmadi (tavsiyalarda avval yozardi — prompt misoli ta’sir qilgan bo‘lishi mumkin, 3 ta urinish
  bilan isbotlanmaydi); shuning uchun yangi o‘quvchi haqiqiy chiqishda emas, haqiqiy matnlardan olingan unit
  testlarda sinalgan.
- Qabul mezoni «3 ta haqiqiy OLS sharhida `unverified=[]`» — **2/3**. Uchinchisidagi belgi haqiqiy xato (yaxlitlash
  o‘rniga kesish), tekshiruv to‘g‘ri ishladi; mezonni o‘tish uchun tekshiruv yumshatilmadi.

## Qolgan cheklovlar

- Veb UI LaTeX ni ko‘rsatmaydi (KaTeX/MathJax yo‘q): model `$R^2$` yozsa, foydalanuvchi xom belgini ko‘radi.
  Tuzatish — UI da yengil tozalash yoki prompt; alohida (UI) ish.
- Prompt misoli kamaytiradi, lekin LaTeX ni to‘liq yo‘qotishi kafolatlanmaydi.
- Tavsiyalar saqlangan manbalar ([n]) bilan bu safar sinalmadi (OpenAlex limiti); [n] tekshiruvi o‘zgarmagan.
- To‘liq namoyish (`demo_scenarios.py`) shu branch bilan ishga tushirilmadi: «Mavzu» qadami OpenAlex ga bog‘liq.
