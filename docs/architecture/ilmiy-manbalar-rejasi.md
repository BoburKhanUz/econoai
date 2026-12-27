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
| arXiv | Preprint va PDF | 3 soniyada 1 so‘rov |
| OpenAlex: O‘zbekiston | O‘zbek tilidagi yoki O‘zbekiston muassasalari ishlari | CC0 |
| ZiyoNET | Dissertatsiya, avtoreferat, monografiya, darslik | Ochiq qidiruv; ziyonet.uz havolasi ko‘rsatiladi |

O‘lchov (5 ta iqtisodiy mavzu, jonli so‘rov): DOAJ, OpenAIRE va World Bank hujjatlari birgalikda har mavzuda
OpenAlex, Crossref va arXiv qaytarmagan 18–30 ta ish qo‘shdi, deyarli hammasida annotatsiya bor. World Bank hujjatlari
sukut bo‘yicha o‘chiq, ya’ni odatdagi sozlamada qo‘shimcha ishlar kamroq bo‘ladi.

## 2. Sizning qaroringiz yoki bepul kalit kerak
| Baza | Foydasi | Nima qilish kerak |
|---|---|---|
| World Bank hujjatlari | Hisobot va ishchi maqolalar, PDF | Kod tayyor, o‘chiq. Umumiy API shartlari foydalanuvchilar bilan kelishuvni talab qiladi, AI xulosasi masalasi noaniq. Qabul qilinsa: `SEARCH_EXTRA_SOURCES=doaj,openaire,worldbank_docs` |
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
| Navoiy nomidagi Milliy kutubxona | natlib.uz robots.txt avtomatik kirishni taqiqlaydi — kutubxonaga xat |
| BASE, CyberLeninka, eLIBRARY.ru | Rasmiy sahifalari ochilmadi — avval yozma so‘rash |

## 4. Qilinmaydi
Scopus, ScienceDirect, Web of Science, JSTOR, SSRN, Google Scholar sahifalarini yig‘ish; login, CAPTCHA yoki 403 ni
aylanib o‘tish; Sci-Hub kabi noqonuniy nusxalar.

## Bosqichlar
1. **1-yanvargacha:** 1-jadval va ochiq PDF ni o‘qish; haqiqiy modelda tekshirish.
2. **Namoyishdan keyin:** bepul kalitlar, ZBW va CORE javobi; chuqur tadqiqotni ham yangi manbalarga ulash.
3. **Ruxsat kelgach:** Scopus/ScienceDirect, Unilibrary, Milliy kutubxona.
4. **Lokal indeks (ehtiyoj bo‘lsa):** OAI-PMH orqali o‘zbek jurnallari — inlibrary.uz (133 158 yozuv),
   GED (13 489), uzresearchers.com (8 171). OAI-PMH aynan shunday yig‘ish uchun mo‘ljallangan protokol.
