# ADR-012: Ma’lumot tahlili va ekonometrika dvigateli (3-bosqich)

**Holat:** Qabul qilingan (3-bosqich).

**Kontekst:**
- B yo‘nalishiga quyidagilar kerak: tavsifiy statistika, korrelyatsiya, OLS, panel FE/RE va prognoz.
- Qoida 10: raqamlar faqat haqiqiy hisobdan olinadi.
- Spike 3: statsmodels + linearmodels NIST Longley va Grunfeld (Baltagi/Stata) etalonlariga mos chiqdi.

## Qaror

1. **Kutubxonalar** (asosiy dependency, api va worker image’da). Versiyalar qat’iy belgilanadi, chunki statsmodels 0.16 da API o‘zgaradi (Spike 3).

   | Paket | Versiya | Litsenziya |
   |---|---|---|
   | pandas | 3.1 | BSD-3 |
   | numpy | 2.4 | BSD |
   | scipy | 1.17 | BSD |
   | statsmodels | 0.15 | BSD-3 |
   | linearmodels | 7.1 | NCSA |
   | openpyxl | 3.1 | MIT; XLSX o‘qish |
   | matplotlib | 3.11 | PSF uslubidagi, BSD-mos; grafiklar |

   Qo‘shimcha (tranzitiv) paketlar: formulaic, pyhdfe (MIT), patsy (BSD).

2. **Vositalar** (`app/analysis/`): `describe`, `correlation`, `ols`, `panel`, `forecast`.
   - Har birining parametrlari Pydantic modeli bilan tekshiriladi. Xuddi shu modellar API’da va LLM rejasini tekshirishda ishlatiladi.
   - Natija: `AnalysisResult` (summary, jadvallar, grafik qatorlari, o‘zbekcha izohlar).
   - Foydalanuvchi xatosi `AnalysisError` sifatida qaytariladi (o‘zbekcha xabar). Ma’lumot hech qachon jim holda o‘zgartirilmaydi.
3. **Panel:** linearmodels (Pooled, FE, RE). Default — obyekt bo‘yicha klasterlangan standart xatolar.
   - Hausman testi klassik formula bilan, oddiy kovariatsiyalarda hisoblanadi.
   - Hausman uchun nashr qilingan etalon bilan solishtirish hali qilinmagan.
4. **Prognoz:** ARIMA (kichik AIC to‘ri, p+q ≤ 3, d ∈ {0,1}) va ETS (damped trend).
   - d AIC bilan emas, ADF va KPSS testlari bilan tanlanadi (B-04, 2026-12-22): d = 0 faqat ikkala test ham
     statsionarlikni ko‘rsatsa, aks holda d = 1; AIC faqat shu d dagi (p, q) orasida solishtiriladi
     (turli d dagi AIC solishtirib bo‘lmaydi — boshqa qatorning likelihood’i).
   - Oxirgi kuzatuvlarda (holdout) naive bazaviy model bilan solishtiriladi; natija har doim ko‘rsatiladi (Spike 3 topilmasi).
   - Ishonch oralig‘i statsmodels’dan olinadi.
5. **Golden testlar** endi bevosita EconoAI vositalari orqali ishlaydi va CI backend job’ida:
   - NIST Longley (koeffitsient va standart xato, nisbiy xato 1e-7);
   - Grunfeld Pooled/FE/RE (Baltagi jadval 2.1).

## Oqibatlar
- api image ~150 MB kattalashadi.
- Hisob sinxron bajariladi (MVP hajmida millisekundlar, ARIMA to‘ri bir necha soniya).
- Grafiklar, ma’lumot saqlash va AI yordamchi qarorlari ADR-013 da.
