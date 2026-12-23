# SIAT ustun ma’nolari — haqiqiy model o‘lchovi (2026-12-22)

Stek: `docker compose`, CPU (4 yadro), Ollama `gemma4:e4b`. Ma’lumot: SIAT importi
«SIAT: 1299, 1326 (14 hudud, 2015–2024)» — `siat_1299` = yalpi hududiy mahsulot (YaIM), `siat_1326` = asosiy
kapitalga investitsiyalar. Skript: `plan_probe.py` (har bir chaqiruv — haqiqiy `/api/analysis/ask`).

Savollar:
- `inv->grp` — «Asosiy kapitalga investitsiyalar … yalpi hududiy mahsulotga qanday ta’sir qiladi?» (kutilgan: y = siat_1299, x = siat_1326)
- `grp->inv` — «Yalpi hududiy mahsulot hajmi … investitsiyalar hajmiga qanday ta’sir qiladi?» (kutilgan: y = siat_1326, x = siat_1299)

| Fayl | API versiyasi | Natija |
|---|---|---|
| `1-before-2c2650d.log` | develop 2c2650d | reja 0/6 to‘g‘ri: 5 tasida y/x teskari, 1 tasida reja yo‘q (xato kodi yozilmagan — skriptning birinchi versiyasi) |
| `2a-…-aborted.log`, `2-after-9e4eb4a.log` | + ustun ma’nolari | `inv->grp` 2/2 to‘g‘ri, `grp->inv` 0/2 (ikkalasida ham y = YaIM); 2 ta `providers_failed` (model vaqtida javob bermadi — parallel chuqur tadqiqot CPU ni band qilgan) |
| `3-after-a9a4f44.log` | + «y — natija, x — omil» qoidasi | `inv->grp` 3/3, `grp->inv` 0/3 — qoida teskari savolga ta’sir qilmadi |
| `4-full-a9a4f44.log` | a9a4f44, sharh bilan | `inv->grp` sharhi to‘g‘ri; `grp->inv`: reja y = YaIM, sharh esa «YaIM investitsiyaga ta’sir qiladi» — hisoblangan yo‘nalishga zid |
| `5-full-f846d52.log` | + sharhga y/x yo‘nalishi | 4/4 sharh hisoblangan yo‘nalishni yozadi (investitsiya → YaIM), raqam tekshiruvi: tasdiqlanmagan raqam yo‘q; `grp->inv` rejasi hali ham 0/2 |

Xulosa: ustun ma’nolari tufayli odatiy savol («investitsiya → YaIM») to‘g‘ri rejalashtiriladi (oldin javob kelgan 2 ta rejadan 0 tasi; keyin 8/8)
va sharh hisoblangan regressiyaga mos yoziladi. Teskari yo‘nalishdagi savolni bu model baribir «YaIM = y» deb
rejalashtiradi (0/8) — bu modelning cheklovi; sharh endi buni yashirmaydi, lekin savoldagi yo‘nalish baholanmagan.
Foydalanuvchi rejadagi y/x ni tekshirishi yoki vositani qo‘lda tanlashi kerak.
