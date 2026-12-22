# ADR-019: SIAT connectori — rasmiy statistikani to‘g‘ridan-to‘g‘ri import qilish (backend)

**Holat:** Qabul qilingan (backend; web UI — `SiatImport` bloki, `apps/web/src/components/analysis/DataSources.tsx`).

**Kontekst:**
- ADR-015 SIAT ma’lumotlarini faqat namoyish skripti (`scripts/make_demo_data.py`) orqali ishlatdi va
  «to‘liq connector — alohida qaror bilan» deb yozdi. Foydalanuvchi connectorni tasdiqladi.
- Talab: World Bank importi kabi — ko‘rsatkichni qidirish, tanlash va ma’lumotlar to‘plami sifatida olish,
  kelib chiqishi (provenance) va CC BY 4.0 atributsiyasi bilan.
- Qoidalar:
  - scraping taqiqlanadi;
  - mock va haqiqiy natija aralashmaydi (qoida 6);
  - raqamlar faqat haqiqiy manbadan olinadi (qoida 10);
  - litsenziyasi noma’lum ma’lumot ishlatilmaydi.

## Qaror

1. **Faqat portal e’lon qilgan JSON endpointlar ishlatiladi** (2026-12-22 da jonli tekshirilgan,
   User-Agent `EconoAI/0.1 (research prototype)`, bir necha so‘rov):

   | Maqsad | Endpoint | Tekshiruv natijasi |
   |---|---|---|
   | Katalog | `GET https://api.siat.stat.uz/sdmx/json/` | 200, `application/json`, ~3,1 MB; daraxt, barglari — **3277 ko‘rsatkich** (yillik 2367, choraklik 449, oylik 339, yangilanmaydigan 122); nomlar uz / uzc / ru / en, `code`, `period`, `status`, `updated_xlsx` |
   | Ma’lumot | `GET https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_<id>.json` | 200; `[{"metadata": [...], "data": [...]}]` — ADR-015 va namoyish skripti ishlatgan fayl |

   - Ma’lumot fayli — portalning o‘z «JSON yuklab olish» havolasi ko‘rsatadigan fayl
     (`api.siat.stat.uz/sdmx/<id>/table/download/?download_format=json` javobidagi `file`). Ortiqcha so‘rov
     bo‘lmasligi uchun connector faylni to‘g‘ridan-to‘g‘ri oladi. O‘sha javobda portal xodimining e-pochtasi
     ham bor, shuning uchun u ishlatilmaydi.
   - HTML sahifalar tahlil qilinmaydi. Ko‘rsatkich sahifasi (`https://siat.stat.uz/data/<id>/`) faqat
     havola sifatida provenance’ga yoziladi.
   - Metama’lumotdagi mas’ul xodimning ismi, telefoni va e-pochtasi saqlanmaydi (shaxsiy ma’lumot).

2. **Litsenziya: CC BY 4.0 — portal bo‘yicha e’lon asosida.**
   - JSON API ning o‘zida (katalog, ma’lumot fayli, ko‘rsatkich kartasi `sdmx/<id>/`) litsenziya maydoni yo‘q.
   - Portal har bir ko‘rsatkich sahifasining schema.org `Dataset` metama’lumotida
     `"license": "https://creativecommons.org/licenses/by/4.0/"` va `"isAccessibleForFree": true` ni e’lon
     qiladi.
   - Bu qo‘lda tekshirildi:
     - ADR-015 da: 660, 1900, 246, 2835;
     - 2026-12-22 da: 246 (yillik), 1582 (choraklik), 2401 (oylik), 1189 (KQIT, hududsiz) — barchasida CC BY 4.0.
   - Connector litsenziyani har so‘rovda HTML dan o‘qimaydi. U portal bo‘yicha e’lonni qo‘llaydi
     (`license: "CC BY 4.0"`, `license_url`) va buni provenance’dagi `license_basis` maydonida ochiq yozadi.
   - Agar portal biror ko‘rsatkich uchun boshqa litsenziya e’lon qilsa, connector buni avtomatik bilmaydi.
     Bu ma’lum cheklov; litsenziya o‘zgarsa, ushbu ADR qayta ko‘riladi.

3. **Jadval shakli — uzun (long) format, tahlil vositalari ishlaydigan ko‘rinishda.**
   - Hududiy ko‘rsatkich: `Hudud, Yil, siat_<id>, ...`. SOATO kodlari: `1700` — respublika, `17xx` —
     14 hudud. Sukut bo‘yicha 14 hudud olinadi, respublika olinmaydi (panelda yig‘indi qatori ikki marta
     hisoblanmasligi uchun). Tuman va shahar qatorlari (uzunroq kodlar) olinmaydi; soni hisobotda yoziladi.
   - Faqat respublika darajasidagi ko‘rsatkich yoki faqat `1700` tanlansa: `Yil, siat_<id>, ...`.
   - Boshqa tasniflagichli ko‘rsatkich (masalan, KQIT mahsulot guruhlari): `Kod, Toifa, Yil, siat_<id>`.
     Bunday ko‘rsatkich faqat bittadan import qilinadi.
   - `siat_<id>` nomi barqaror, lekin o‘quvchi va LLM uchun ma’nosiz. Shuning uchun AI rejalashtiruvchi,
     sharh, metodologiya va tavsiyalar promptida ustun nomi yonida provenance’dagi `indicator_meta`
     (agentlik metama’lumoti: ko‘rsatkich nomi va birligi) beriladi — `app/datasets/column_labels.py`.
     Sabab (haqiqiy model, 2026-12-22): «investitsiyalar YaIMga qanday ta’sir qiladi?» savolida reja
     y va x ni almashtirib qo‘ygan, sharh esa teskari regressiyani «investitsiya YaIMni oshiradi» deb yozgan.
     Metama’lumoti yo‘q ustunga yorliq o‘ylab topilmaydi.
     Sharh va tavsiyalarga hisoblangan regressiya yo‘nalishi ham beriladi (y — …, x — …): reja savoldagi
     yo‘nalishdan farq qilsa, matn hisobga zid yozilmasin. O‘lchov va cheklov (teskari savolni lokal model
     baribir «YaIM = y» deb rejalashtiradi): `docs/audit/logs/2026-12-22-siat-column-labels-probe/`.
   - Davr: yillik — butun son `Yil`. Choraklik va oylik — matn `Davr` (`2024-Q1`, `2024-01`).
     Bu ko‘rinish vaqt tartibida saralanadi. Turli davriylikdagi ko‘rsatkichlar birlashtirilmaydi (422).
   - Bir nechta ko‘rsatkich (ko‘pi bilan 5) SOATO kodi va davr bo‘yicha birlashtiriladi. Biri faqat
     respublika darajasida bo‘lsa, hammasi uchun respublika qatori olinadi va bu hisobotda yoziladi.
   - Qiymatlar o‘zgartirilmaydi. Bo‘sh joy to‘ldirilmaydi. Son bo‘lmagan katak (`-`, `…`) bo‘sh qoladi va
     hisobotda nomlanadi. Faylda davr bo‘lmagan ustun bo‘lsa (masalan, 1900 dagi `Unnamed: 26`), u olinmaydi
     va hisobotda yoziladi.
   - Agentlik izohi, o‘lchov birligi va oxirgi o‘zgartirilgan sana ustun izohida, tozalash hisobotida va
     provenance’da saqlanadi.

4. **Kesh va oflayn holat.**
   - Mavjud `connector_cache` (World Bank bilan bir xil mexanizm) ishlatiladi. Katalog va har bir ko‘rsatkich
     fayli tahlil qilingan ko‘rinishda saqlanadi.
   - TTL — **24 soat**, kodda doimiy qiymat. World Bank uchun 168 soat. SIAT oylik va choraklik
     ko‘rsatkichlarni jadval bo‘yicha yangilaydi, shuning uchun bir haftalik nusxa yangi e’lonni yashirishi
     mumkin. Yangi `.env` sozlamasi qo‘shilmadi: `docker-compose.yml` o‘zgaruvchilarni aniq ro‘yxat bilan
     uzatadi, `.env` dagi yangi sozlama esa konteynerga yetib bormay qolardi.
   - Katalog qisqa vaqt (10 daqiqa) jarayon xotirasida ham saqlanadi. Shunda qidiruv maydonida har bir
     harf uchun ~1 MB JSON Postgres’dan qayta o‘qilmaydi.
   - Portal javob bermasa (tarmoq, 5xx, vaqt tugashi), keshdagi oxirgi haqiqiy nusxa beriladi
     (stale-if-error, 30 kungacha). Javobda `stale: true` va asl `retrieved_at` bo‘ladi. Hisobotda quyidagi
     ogohlantirish yoziladi: «Diqqat: SIAT hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi».
     Kesh bo‘lmasa — 502 va o‘zbekcha sabab. Hech narsa o‘ylab topilmaydi.
   - Butun import uchun 90 soniya chegara qo‘yilgan. Qayta urinish faqat vaqtinchalik xatolarda (5xx, 429,
     tarmoq) bajariladi: 2 marta, eksponensial kutish bilan.

5. **API** (`/api/datasets/...`, World Bank importi bilan bir xil auth, xato formati va `save_frame` yo‘li):
   - `GET /api/datasets/siat/indicators?q=&limit=` — katalog qidiruvi:
     - raqam — id bo‘yicha;
     - `1.01.03` — agentlik kodi prefiksi bo‘yicha;
     - so‘zlar — 4 tildagi nomlarda (o‘/g‘ apostrof variantlari tenglashtiriladi).
   - `GET /api/datasets/siat/indicators/{id}` — import oldidan ko‘rsatkich kartasi: birlik, davrlar, hududlar
     ro‘yxati, izoh.
   - `POST /api/datasets/siat` — `{indicators: [id], regions?: [SOATO], year_from?, year_to?, title?}`.
     Natija: `source = "siat"` bo‘lgan ma’lumotlar to‘plami.
   - Alembic 0009: `datasets_source_check` ga `siat` qo‘shildi. Downgrade SIAT to‘plamlarini `upload` ga
     o‘tkazadi; provenance saqlanadi.

6. **Provenance** — UI (`SiatProvenance`) va DOCX allaqachon ko‘rsatadigan kalitlar bilan:
   - `source: "siat"`, `publisher`, `title`, `url`, `license`, `license_url`, `retrieved_at`;
   - `indicators` (agentlik kodi → nom), `pages` (`https://siat.stat.uz/data/<id>/`);
   - qo‘shimcha: `via: "siat_api"`, `request_urls`, `indicator_meta` (birlik, izoh, oxirgi o‘zgarish, kesh
     holati), `data_version`, `level`, `items`, `regions`, `years`, `frequency`, `cached`, `stale`,
     `license_basis`, `is_sample: false`.
   - `declared_in` yo‘q. DOCX da `via: "siat_api"` bo‘lsa, «yuklangan fayldagi «Manba» varag‘i» qatori
     o‘rniga «Ma’lumot SIAT portali e’lon qilgan ochiq JSON fayllardan EconoAI orqali olingan» yoziladi va
     o‘zgartirishlar tavsifi mos keladi (`app/reports/docx_builder.py`, `labels.py` — kichik o‘zgarish).

7. **Bitta parser.** `scripts/make_demo_data.py` endi `app/datasources/siat.py` dagi `metadata` va
   `by_region` funksiyalarini, shuningdek URL shablonlarini ishlatadi. Eski va yangi skript bir xil saqlangan
   SIAT fayllarida ishga tushirildi: hosil bo‘lgan XLSX lar katakma-katak bir xil chiqdi, repozitoriydagi
   `demo/data/*.xlsx` bilan ham bir xil.

## Oqibatlar
- Foydalanuvchi O‘zbekiston rasmiy statistikasini (3277 ko‘rsatkich) to‘g‘ridan-to‘g‘ri tahlilga oladi.
  Har bir to‘plamda manba, sana, litsenziya va so‘rov manzillari saqlanadi.
- Web UI: «Ma’lumot tahlili» sahifasidagi **SIAT ko‘rsatkichlari (stat.uz)** bloki (qidiruv → belgilash →
  import; yillar va hududlar ixtiyoriy). Foydalanuvchi qo‘llanmasi §4.1, e2e `16-siat-import`.
  - Mavjud SIAT atributsiyasi (jadval ostidagi manba qatori) import qilingan to‘plamda ham ishlaydi.
  - Web `Dataset.source` turi `"siat"` bilan kengaytirildi.
- Ma’lum cheklovlar:
  - tuman darajasi olinmaydi;
  - turli davriylikdagi ko‘rsatkichlar birlashtirilmaydi;
  - litsenziya har ko‘rsatkich uchun avtomatik tekshirilmaydi (2-band);
  - portal JSON formatini o‘zgartirsa, connector 502 «kutilmagan format» qaytaradi va live testlar buni
    ko‘rsatadi.
