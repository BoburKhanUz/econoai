# ADR-048: Yaxlit to‘plam maqolalarga ajratib o‘qiladi

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-01
- **Bog‘liq:** ADR-032 (ochiq to‘liq matn), ADR-036 (hujjatdan javob), ADR-043 (maqolalar xotirasi), ADR-046 (infocom.uz)

## Muammo
Jurnalning maxsus soni yoki konferensiya to‘plami ko‘pincha bitta PDF bo‘ladi: ichida yuzlab maqola, har birining o‘z
muallifi bor. Bunday fayl bitta hujjat deb o‘qilsa, javobda gapning egasi emas, to‘plam nomi ko‘rinadi. infocom.uz dagi
ikki maxsus son (ADR-046) shu sabab ulanmagan edi.

## Qaror
1. **Ajratish qoida bilan, AI siz** (`app/journals/collection.py`). Maqola boshi — bosh harfli sarlavha, undan keyin
   mualliflar, annotatsiya va kalit so‘zlar. Kamida 3 ta shunday maqola topilsa, fayl to‘plam hisoblanadi.
2. **Muallif noaniq bo‘lsa, taxmin qilinmaydi.** Bunday maqola nomlanmaydi, lekin oldingisini tugatadi. Maqolaning matni
   o‘z adabiyotlar ro‘yxatida tugaydi: boshi topilmagan qo‘shni maqola oldingi muallifga yozilib qolmaydi.
3. **Jurnal yig‘uvchisi.** Maqolalari alohida berilmagan sonning PDF i yig‘ish paytida yuklanadi va ajratiladi. Har bir
   maqolaning havolasi — `<fayl>.pdf#page=N`. Matni, ADR-046 dagi kabi, faqat 72 soatlik keshda turadi; litsenziya
   ko‘rsatilmagani uchun doimiy saqlanmaydi. Kesh eskirsa, birinchi savol butun sonni fonda qayta o‘qitadi; odam odatdagi
   12 soniyadan ortiq kutmaydi, shu savolga annotatsiya yoki eski nusxa ishlatiladi.
4. **Foydalanuvchi yuklagan PDF** ham tekshiriladi. To‘plam bo‘lsa, har bir parcha o‘z maqolasini biladi
   (`document_chunks.article`, migratsiya `0018`): manba va hisobotda avval muallif va maqola nomi, keyin to‘plam nomi
   ko‘rinadi. Mualliflar bo‘yicha qidirish ham ishlaydi.
5. PDF matni alohida jarayonda o‘qiladi. Butun son uchun chegara: 60 MB, 4000 bet, 90 soniya, 1 GB xotira.
6. **Jurnallar qidiruvida tartib.** Bali va yili teng maqolalar jurnal kalitining alifbo tartibida turardi, shu sabab
   ayrim jurnallar (`rit` ham) deyarli chiqmasdi. Endi ular savolga yaqinligi bo‘yicha turadi. 18 ta savolning birinchi
   8 tadan natijasi olindi (144 ta): eng ko‘p chiqqan jurnal 43 o‘rniga 30 marta, `rit` 5 o‘rniga 10 marta chiqdi.

## O‘lchov (2027-01-01, haqiqiy fayllar)
| | 2024-yil dekabr | 2026-yil may |
|---|---|---|
| Hajmi | 24 MB, 2375 bet | 18,5 MB, 1733 bet |
| O‘qish va ajratish | 9,2 s | 4,9 s |
| Topilgan maqola boshlari | 425 | 267 |
| Muallifi aniq | 416 | 266 |
| Qidiruvga qo‘shilgani (bir maqola ikki marta bosilgani chiqarib tashlandi) | 407 | 253 |
| Saytda yozilgan soni | 439 | 277 |

- Birinchi sonning bosma mundarijasi bilan solishtirildi (426 yozuv): 403 tasi sarlavhasi bo‘yicha mos keldi, 401 tasida
  mualliflar ham mos. Qolgan ikkitasi: nomi bir xil boshqa maqola va mundarijada yozilmagan hammuallif.
- Topilmagan maqolalarning sarlavhasi boshqa birorta maqolaning matni ichida uchramadi.
- 68 ta oddiy kitob va maqola tekshirildi: birortasi ham to‘plam deb olinmadi.

## Cheklovlar
- Skaner qilingan va Word (.docx) to‘plamlar ajratilmaydi: ular avvalgidek bitta hujjat bo‘lib o‘qiladi.
- Sarlavhasi bosh harflar bilan yozilmagan yoki annotatsiyasi yo‘q maqolalar topilmaydi; yuqoridagi ikki sonda 7–9%
  maqola qidiruvga tushmadi.
- Ikki maqola uchrashgan betda sarlavha ko‘rinmasa, o‘sha betdagi parchaga muallif yozilmaydi.
- Ilgari yuklangan to‘plamlar o‘zgarmaydi: muallif nomlari chiqishi uchun faylni qayta yuklash kerak.
