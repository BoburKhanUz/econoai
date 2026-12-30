# ADR-042: O‘zbekcha matn sifati va hujjatdan halol «topilmadi» javobi

**Holat:** Qabul qilingan
**Sana:** 2026-12-30

## Muammo
1. Foydalanuvchi: javoblarda imlo xatosi va o‘zbek tiliga mos kelmaydigan gap ko‘p. Tekshiruvda lokal model matnni
   `temperature` ko‘rsatilmagani uchun o‘z default qiymati **1** bilan yozayotgani topildi. Model esa ADR-010 da **0,2**
   bilan sinab tanlangan edi: sinovdagi sozlama dasturga ko‘chmagan.
2. Jurnal maqolasiga «Qaysi ekonometrik usullar qo‘llangan?» deb so‘ralganda «javob topilmadi» chiqqan. Topilgan 6
   joydan 4 tasi mundarija jadvali bo‘lgan (nashrning boshqa maqolalari sarlavhalari), chunki mundarijaning keyingi
   betlarida «Mundarija» sarlavhasi yo‘q, jurnal nomi turadi.
3. Halol «topilmadi» javobi ostida «manba raqami ko‘rsatilmagan» degan o‘rinsiz ogohlantirish chiqqan.

## Qaror
1. `LLM_OLLAMA_TEMPERATURE` (default 0.2) — faqat lokal model uchun. Bulutli modellarga yuborilmaydi (ba’zilari bu
   sozlamani rad etadi). So‘rovning o‘zida qiymat bo‘lsa (reja, yo‘nalish: 0), o‘shanisi ishlaydi.
2. Umumiy uslub qoidasi (`app/chat/prompts.py` `STYLE`): qisqa gap, bitta fikr, so‘zma-so‘z tarjima va ko‘chirish yo‘q.
   Suhbat, hujjat va qidiruv javoblariga qo‘shiladi.
3. `o'`, `g'`, `ta'sir` ekranda, nusxada va Word da `o‘`, `g‘`, `ta’sir` qilib ko‘rsatiladi. Tekshiruvlar asl matnni o‘qiydi.
4. Mundarija nuqtali qatorlaridan ham taniladi (`is_contents`) va u so‘ralmaguncha qidiruvda qatnashmaydi.
   «Annotatsiya: …» bilan boshlangan parcha hujjatning qisqa mazmuni hisoblanadi.
5. `answer_check.not_found`: javob faqat «yo‘q» desa, iqtibos talab qilinmaydi. Boshqa biror da’vo bo‘lsa, talab qoladi.

## Boshqa model kerakmi
Bir xil savollarda `gemma4:12b` (8 GB) `gemma4:e4b` dan aniq yaxshi chiqmadi, unda ham imlo xatosi bor («xo‘jalligi»,
«holiylik»); 6 GB videoxotiraga ham sig‘maydi. O‘zbek tili bo‘yicha ochiq reyting (UzLiB, 2026-12-30 da o‘qilgan):
Gemini 4 0,82–0,85; Claude Sonnet 5.5 0,78; Gemma 4 31B 0,55; Gemma 4 26B 0,55; Qwen3.5 9B 0,43. `gemma4:e4b` va
`gemma4:12b` bu reytingda yo‘q. Demak, tilda katta sakrash faqat bulutli model bilan bo‘ladi va maxfiy hujjatlar u
yerga yuborilmaydi (ADR-009).

## O‘lchov (CPU, `gemma4:e4b`, 2026-12-30)
- Bir xil savol va qoida, har qiymatda 4 tadan javob. `1` da buzilgan so‘zlar bor («inovatsiya», «Kyberhujum», «Cyber
  hujumlar»; dasturning o‘zida «Maaxvallik»), `0.2` da topilmadi. Namuna kichik, matnlarni o‘qib sanalgan.
- 13 betli jurnal fayli: ekonometrik usullar haqidagi savolga topilgan mundarija jadvallari 4 tadan 0 taga, modelga
  berilgan matn 53 ming belgidan 8 mingga tushdi.

## Cheklov
- Kichik modelning uslubi baribir sodda va ba’zan quruq; imlo xatosi butunlay yo‘qoladi deb kafolat berilmaydi.
- Kolontitul (jurnal nomi) manba kartasida bo‘lim nomi bo‘lib qoladi.
- Yangi qiymat bilan chuqur tadqiqot va mavzu yordamchilari haqiqiy modelda qayta o‘lchanmagan.
- OpenRouter uchun `health()` tuzatildi (model sahifasi 404 bo‘lsa, ro‘yxatdan qaraladi), haqiqiy kalit bilan sinalmagan.
