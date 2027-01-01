# Ilmiy bazalardan ma’lumot yig‘ish rejasi

**Sana:** 2026-12-27. Shartlar shu kuni rasmiy sahifalardan o‘qilgan; o‘qib bo‘lmaganlari alohida aytilgan.
Qaror: [ADR-032](../decisions/ADR-032-open-sources-full-text.md).

## Tamoyil
Ma’lumot rasmiy API, OAI-PMH yoki ochiq PDF orqali olinadi. Sayt sahifalarini yig‘ish (scraping) yopiq yoki
taqiqlagan bazalarda ishlatilmaydi: IP bloklanadi, universitet obunasi xavf ostida qoladi, natija esa beqaror.
Quyidagi yo‘l ko‘proq ish beradi, chunki shu nashriyotlarning maqolalari haqidagi ma’lumot ochiq bazalarda ham bor.

## 1. Hozir ulangan (kalitsiz)
| Baza | Nima beradi | Shart va chegara |
|---|---|---|
| OpenAlex | Barcha nashriyotlar metama’lumoti, annotatsiya, ochiq PDF manzili | CC0; kunlik bepul budjet |
| Crossref | DOI metama’lumoti | Ba’zan 429 (limit) qaytaradi |
| DOAJ | Ochiq jurnallar, annotatsiya | CC0; sekundiga 2 so‘rov |
| OpenAIRE | Repozitoriy va nashriyotlar, annotatsiya | CC BY; ro‘yxatdan o‘tmasdan soatiga 60 so‘rov |
| HAL | Fransiya milliy ochiq arxivi, annotatsiya va PDF | Metama’lumot CC0 |
| World Bank OKR | Jahon banki hisobot va ishchi maqolalari, annotatsiya | Ishlarning ko‘pida CC litsenziyasi; robots.txt API ga ruxsat beradi |
| arXiv | Preprint va PDF | 3 soniyada 1 so‘rov |
| OpenAlex: O‘zbekiston | O‘zbek tilidagi yoki O‘zbekiston muassasalari ishlari | CC0 |
| ZiyoNET | Dissertatsiya, avtoreferat, monografiya, darslik | Ochiq qidiruv; ziyonet.uz havolasi ko‘rsatiladi |
| O‘zbekiston iqtisodiyot jurnallari (ikkita) | Maqola, annotatsiya, ochiq PDF | OAI-PMH; CC BY 4.0; ro‘yxat o‘z bazamizga yig‘iladi (ADR-039) |

O‘lchov (5 ta iqtisodiy mavzu, jonli so‘rov, 2026-12-27): yangi manbalar har mavzuda OpenAlex, Crossref va arXiv
qaytarmagan 38–58 ta ish qo‘shdi (xalqaro 18–40, mahalliy 12–20), deyarli hammasida annotatsiya bor. Bu — topilgan
ishlar soni; mavzuga mosligini dastur alohida tartiblaydi, ro‘yxatga 20 tasi chiqadi.

HAL: API domenining robots.txt i qidiruv robotlariga `/search/` ni yopgan, lekin `hal.science/robots.txt` ning o‘zi
metama’lumot uchun shu API dan foydalanishni so‘raydi (2026-12-27 da o‘qildi). Shuning uchun API ishlatiladi, HAL
sahifalari yig‘ilmaydi.

## 2. Sizning qaroringiz yoki bepul kalit kerak
| Baza | Foydasi | Nima qilish kerak |
|---|---|---|
| CGIAR/IFPRI (CGSpace) | Qishloq xo‘jaligi iqtisodiyoti, Markaziy Osiyo | API ochiq, 4 mavzuda 9–10 tadan yangi ish berdi. Shartlar sahifasi ochilmadi (429), ayrim yozuvlar «barcha huquqlar himoyalangan» — avval so‘rash |
| ESCAP (BMT) | Osiyo-Tinch okeani hisobotlari | API ochiq; ta’lim uchun ruxsat bor, AI haqida aytilmagan |
| Semantic Scholar | Annotatsiya, ochiq PDF | Bepul kalit: `SEMANTIC_SCHOLAR_API_KEY` |
| OpenAlex kaliti | Kattaroq kunlik limit | Bepul: `OPENALEX_API_KEY` |
| EconBiz (ZBW) | Iqtisodiyotga ixtisoslashgan qidiruv | Metama’lumot litsenziyasi yozilmagan — ZBW dan so‘rash; annotatsiya bermaydi |
| CORE | Ochiq maqolalarning to‘liq matni | Tashkilot xizmati uchun avval ular bilan litsenziya kelishiladi |
| Springer Nature | Nashriyot metama’lumoti | Bepul kalit; shartlar sahifasi ochilmadi — tekshirilmagan |

## 3. Obuna yoki yozma ruxsat bilan
| Baza | Yo‘l |
|---|---|
| Scopus, ScienceDirect | Rasmiy Elsevier API, universitet IP si yoki InstToken (kutubxona orqali). Scopus connectori kodda tayyor, haqiqiy obuna bilan sinalmagan |
| Web of Science, Dimensions, Lens.org | Muassasa obunasi yoki ariza |
| Unilibrary | API ruxsatsiz so‘rovni rad etadi — vazirlikka xat (press@edu.uz) |
| slib.uz (374 jurnal, 50 793 maqola) | robots.txt AI javob tizimlarini nomma-nom taqiqlaydi (sabab: serverga yuk) — egasidan API yoki ruxsat so‘rash. Eng foydali mahalliy nomzod |
| Navoiy nomidagi Milliy kutubxona | natlib.uz robots.txt avtomatik kirishni taqiqlaydi — kutubxonaga xat |
| BASE, CyberLeninka, eLIBRARY.ru, NBER, IMF eLibrary, AgEcon Search, OAPEN/DOAB, OSF, FAO, AfDB, IDB | Dasturga ruxsat bermadi yoki rasmiy sahifasi ochilmadi — avval yozma so‘rash |
| BMT raqamli kutubxonasi | robots.txt qidiruv sahifasini taqiqlaydi |

## 4. Qilinmaydi
Scopus, ScienceDirect, Web of Science, JSTOR, SSRN, Google Scholar sahifalarini yig‘ish; login, CAPTCHA yoki 403 ni
aylanib o‘tish; Sci-Hub kabi noqonuniy nusxalar.

## Bosqichlar
1. **1-yanvargacha:** 1-jadval va ochiq PDF ni o‘qish; haqiqiy modelda tekshirish.
2. **Namoyishdan keyin:** bepul kalitlar, ZBW va CORE javobi; chuqur tadqiqotni ham yangi manbalarga ulash.
3. **Ruxsat kelgach:** Scopus/ScienceDirect, Unilibrary, Milliy kutubxona.
4. **Lokal indeks:** quyidagi o‘zbek bazalari OAI-PMH orqali (yig‘ish uchun mo‘ljallangan protokol). Xalqaro
   nomzodlar — MPRA, SSOAR, DergiPark (javob berdi, shartlari hali o‘qilmagan).
5. **NotebookLM (Gemini Notebook) ga eksport** — namoyishdan keyin, pastga qarang.

## NotebookLM ga eksport (3-yanvardan keyin; hali boshlanmagan)
Maqsad: foydalanuvchi o‘zi tanlagan ochiq maqolalar va hisobotni NotebookLM daftariga bitta tugma bilan yuboradi
(audio suhbat, konspekt o‘sha yerda yaratiladi). Bu bir tomonlama eksport: qidiruv, javob va hisob EconoAI da qoladi.

2026-12-27 dagi holat ([hujjat](https://developers.google.com/notebook/docs),
[reja](https://developers.google.com/notebook/docs/roadmap)):
- rasmiy API sinov bosqichida (Public Preview), bepul; faqat shaxsiy Google akkauntlari, Workspace hali yo‘q;
- daftar ochadi va manba qo‘shadi (veb-sahifa, matn, fayl); daftardan ma’lumot olish hali rejada;
- kirish faqat OAuth 2.0 orqali, API kaliti yo‘q.

Qaror (2026-12-27): daftarlar bitta umumiy — admin ulagan — Google akkauntida turadi. Admin bir marta ulaydi,
foydalanuvchidan Google akkaunti so‘ralmaydi. Bundan kelib chiqadi:
- tugmada «Daftar admin akkauntida ochiladi, admin uni ko‘radi» deb yoziladi;
- daftar nomida kim yuborgani va mavzusi bo‘ladi; daftarni foydalanuvchiga admin qo‘lda ulashadi (API da ulashish
  hujjatda topilmadi);
- akkaunt limiti hammaga umumiy: har foydalanuvchiga kunlik chegara va admin panelda hisob kerak;
- Google tokeni faqat serverda, shifrlangan holda saqlanadi; admin istalgan payt uzadi;
- boshlashdan oldin Google shartlari bitta akkauntdan ko‘pchilik foydalanishiga ruxsat berishi tekshiriladi; ruxsat
  bermasa, har kim o‘z akkaunti bilan kiradigan yo‘lga o‘tiladi.

Shartlar:
- norasmiy kutubxonalar (ichki interfeys, brauzer cookie si) ishlatilmaydi;
- maxfiy to‘plam va hujjatlar yuborilmaydi; har yuborishdan oldin nima ketishi ko‘rsatiladi va tasdiq so‘raladi;
- maqolaning faqat ochiq litsenziyali matni yoki havolasi yuboriladi;
- default o‘chiq; boshlashdan oldin ADR, API shartlari va narxi qayta o‘qiladi.

Admindan kerak: Google Cloud loyihasi va OAuth mijoz identifikatori.
Hozirgi yo‘l: Word hisobotni yuklab olib, NotebookLM ga qo‘lda qo‘shish.

## O‘zbek ilmiy bazalari (2026-12-27 da tekshirilgan)
| Baza | Nima | Holat |
|---|---|---|
| OpenAlex: O‘zbekiston, ZiyoNET | O‘zbekcha maqolalar; dissertatsiya va darsliklar | Ulangan |
| «Yashil iqtisodiyot va taraqqiyot», «Iqtisodiyot va innovatsion texnologiyalar» (TDIU) | Iqtisodiyot jurnallari maqolalari | Ulangan: OAI-PMH orqali yig‘iladi (ADR-039) |
| Yana 13 ta iqtisodiyot jurnali | 18 mingga yaqin yozuv | Ulangan: OAI-PMH; ro‘yxat va litsenziyalar ADR-047 da |
| «Marketing», «Mehnat iqtisodiyoti va inson kapitali», «Finance and Banking», «Journal of Economy, Tourism and Service» | 4 863 yozuv | robots.txt AI tizimlarini qaytaradi — ruxsat so‘raladi |
| infocom.uz, «Raqamli iqtisodiyot» | 3387 maqola, 2022–2026 | Ulangan: sonlar sahifasidan yig‘iladi, ikki yaxlit son maqolalarga ajratiladi (ADR-048); litsenziyasi ko‘rsatilmagan, matni doimiy saqlanmaydi (ADR-046) |
| inlibrary.uz | Ilmiy elektron kutubxona, 133 158 yozuv | OAI-PMH ochiq |
| in-academy.uz | Innovative Academy jurnallari, 70 641 yozuv | OAI-PMH ochiq |
| tadqiqot.uz | Jurnallar, 14 715 yozuv | OAI-PMH ochiq |
| yashil-iqtisodiyot-taraqqiyot.uz | «Yashil iqtisodiyot va taraqqiyot», 13 489 yozuv | OAI-PMH ochiq, sof iqtisodiyot |
| iqtisodiyot.tsue.uz | TDIU «Iqtisodiyot va innovatsion texnologiyalar», 828 yozuv | OAI-PMH ochiq, sof iqtisodiyot |
| econferences.ru | Konferensiya materiallari, 23 009 yozuv | OAI-PMH ochiq; sifati past bo‘lishi mumkin |
| slib.uz, uzresearchers.com, imfaktor.uz | Jurnallar | robots.txt AI tizimlarini taqiqlaydi — ruxsat so‘raladi |
| Unilibrary, Milliy kutubxona | Kitob, dissertatsiya | Yozma ruxsat kerak |
| scienceweb.uz, nsp.gov.uz, oak.uz, imrs.uz, cer.uz, review.uz | Milliy tadqiqotlar bazasi, OAK, institut nashrlari | Ochiq API topilmadi yoki sayt bizga ochilmadi |

OAI-PMH ochiqligi — texnik holat; har birining litsenziyasi yig‘ishdan oldin o‘qiladi.

## Hujjat bo‘yicha savol-javob ko‘rinishi (qilindi)

Foydalanuvchi eskizni 2026-12-29 da ko‘rdi va ishni kutmasdan boshlashni so‘radi. Qilingan (ADR-036):

- hujjat tayyor bo‘lgach, bosib yuboriladigan savol namunalari;
- javob ichida `[1]` o‘rniga bet raqami («48-bet»);
- bet raqami bosilganda o‘ng tomonda hujjatning o‘sha bo‘lagi asl matni bilan. Aniq gap ishonchli topilmasa, bo‘yalmaydi;
- «qisqacha mazmun» va «muhim raqamlar» savollari kitobning o‘z xulosa bo‘limlaridan javob oladi.

Farqi: «Hujjatlar» sahifasidagi savol-javob saqlanmaydi, shuning uchun Word hisobot suhbatda («Suhbatda davom etish»).
