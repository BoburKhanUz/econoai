# ADR-047: Yana 13 ta O‘zbekiston iqtisodiyot jurnali

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-01
- **Bog‘liq:** ADR-032, ADR-039 (OAI-PMH), ADR-043 (maqolalar xotirasi), ADR-046 (infocom.uz)

## Muammo
Foydalanuvchi shunga o‘xshash ilmiy jurnallarni topib ulashni so‘radi. Nomzodlar ikki ochiq ro‘yxatdan olindi: OpenAlex dagi
O‘zbekiston jurnallari (294 ta) va OAK jurnallari indeksi ilmiz.uz (467 ta, iqtisodiyotga oid 87 ta). Iqtisodiyotga oidlari
birma-bir tekshirildi: OAI-PMH bormi, `robots.txt` nima deydi, litsenziya qanday, mavzusi mosmi.

## Qaror
1. **Ulanadi** (`JOURNALS`, o‘sha `harvest-journals` buyrug‘i). Yozuvlar soni — saytning o‘zi aytgani, 2027-01-01:

| Kalit | Jurnal | Yozuv | Litsenziya | To‘liq matn |
|---|---|---|---|---|
| miq | Muhandislik va iqtisodiyot | 6160 | CC BY 4.0, saytida | o‘qiladi |
| itt | Iqtisodiy taraqqiyot va tahlil | 2131 | CC BY 4.0, yozuvida | o‘qiladi |
| nsh | Nashrlar (sci-p.uz) | 1489 | CC BY 4.0, yozuvida | o‘qiladi |
| amb | Aktuar moliya va buxgalteriya hisobi (TDIU) | 1424 | CC BY 4.0, yozuvida | o‘qiladi |
| ipt | Ilg‘or iqtisodiyot va pedagogik texnologiyalar | 1232 | CC BY 4.0, ko‘p yozuvida | 972 tasi o‘qiladi |
| esi | Econoscitech Integration | 1192 | CC BY 4.0, yozuvida | o‘qiladi |
| aft | Agrobiznes, fan va texnologiyalar | 755 | ko‘rsatilmagan | yo‘q |
| osb | O‘zbekiston sug‘urta bozori (TDIU) | 754 | CC BY 4.0, saytida | o‘qiladi |
| ini | Innovatsion iqtisodiyot (Qarshi) | 702 | ko‘rsatilmagan | yo‘q |
| yoi | Yangi O‘zbekiston iqtisodiyoti (O‘zMU) | 677 | CC BY-NC-SA 4.0, saytida | o‘qiladi |
| rax | Raqamli iqtisodiyot va axborot texnologiyalari (TDIU) | 667 | CC BY 4.0, saytida | o‘qiladi |
| itu | Iqtisodiyot va turizm | 470 | CC, ayrim yozuvida | 126 tasi o‘qiladi |
| mes | Management and Economics Scientific Research Journal | 422 | ko‘rsatilmagan | yo‘q |

2. **Litsenziya saytda yozilgan bo‘lsa.** To‘rt jurnalning yozuvida litsenziya yo‘q, ammo saytida barcha maqolalar uchun Creative
   Commons ko‘rsatilgan (har biridan 6 tadan maqola sahifasi yoki jurnal siyosati ko‘rildi). U `Journal.licence` ga yoziladi;
   yozuvning o‘zidagi litsenziya undan ustun. Saytda ikki xil litsenziya ko‘rsatilgan bo‘lsa (yoi), qattiqrog‘i olinadi.
3. **Litsenziyasi yo‘q yozuvdan** (`aft`, `ini`, `mes` — hammasi; `ipt`, `itu` — bir qismi) ADR-039 dagi kabi faqat tavsif
   va havola olinadi.
4. **Ulanmaydi, avval ruxsat so‘raladi:** `robots.txt` da sun’iy intellekt tizimlari qaytarilgan jurnallar — «Marketing»
   (2506), «Mehnat iqtisodiyoti va inson kapitali» (553), Bank-moliya akademiyasining «Finance and Banking» (601),
   «Journal of Economy, Tourism and Service» (1203). Bizning nomimiz ro‘yxatda yo‘q, lekin egasining niyati aniq.
5. **Hozircha ulanmaydi:** ko‘p sohali jurnallar (iqtisodiyot ulushi kam: «Jamiyat va innovatsiyalar», «Innovations in
   Science and Technologies», «Innovation Science and Technology»); OAI-PMH bermaydigan saytlar («Bozor, pul va kredit»,
   «Iqtisodiyot: tahlillar va prognozlar», «Moliyaviy texnologiyalar», «Agroiqtisodiyot»).

6. **O‘zbekiston haqidagi savolda mahalliy ishlar oldinda** (`best_local`, `app/chat/tool_turn.py`). Chat javobida ishlar mavzuga
   mosligi va iqtiboslar soni bo‘yicha saralanadi, mahalliy jurnallarda esa iqtibos soni yo‘q. Haqiqiy javobda (2027-01-01,
   «O‘zbekiston tijorat banklarida muammoli kreditlarni kamaytirish yo‘llari…») model Tanzaniya, Kosovo, Vyetnam ishlarini o‘qib,
   «O‘zbekiston haqida ma’lumot yo‘q» deb yozdi, bazada esa shu mavzuda kamida 10 ta mahalliy maqola bor edi. Endi savolda O‘zbekiston yoki
   uning hududi aytilsa, savol tushunchalarining kamida 75 foizini qamragan va annotatsiyasi bor 4 tagacha mahalliy ish birinchi
   turadi; model o‘qiydigan 6 o‘rinning kamida 2 tasi qolgan ishlarga qoladi. Avval o‘qilgan yoki tezroq yuklangan xorijiy
   matnlar ularning o‘rnini olmaydi, mahalliylarning PDF lari birinchi o‘qiladi. Boshqa savollarda tartib o‘zgarmaydi.

## Tekshiruv (haqiqiy saytlar, 2027-01-01)
- 16 jurnalning hammasi yig‘ildi: **34 651 maqola**, 29 883 tasining PDF si o‘qish uchun ochiq. Yangi 13 tasi — 17 749 maqola.
- 7 ta yangi jurnaldan 28 ta tasodifiy maqola (har biridan 4 ta) dasturning o‘z o‘quvchisi bilan to‘liq o‘qildi: 28/28.
- Eng uzun yig‘ish — `miq`, 8 daqiqa. `aft` sayti sekin, bir marta ulanish uzildi; takrorlanganda 740 maqola saqlandi.
- 249 sarlavha bir nechta jurnalda uchraydi. Sarlavha va yili bir xil ish natijada bitta bo‘lib chiqadi; yili farq
  qilsa, ikki marta ko‘rinishi mumkin.

## Oqibat
- Birinchi to‘liq yig‘ish uzoqroq davom etadi: jurnallar ketma-ket, so‘rovlar orasida kamida 2 soniya. Bitta sayt javob
  bermasa, qolganlari davom etadi; `--journal <kalit>` bilan o‘shanisi takrorlanadi.
- «Muhandislik va iqtisodiyot», «Econoscitech Integration» da boshqa soha maqolalari ham bor: qidiruv savol so‘zlari bo‘yicha
  saralaydi.
- Jurnal ro‘yxatda borligi maqola sifatining kafolati emas.
