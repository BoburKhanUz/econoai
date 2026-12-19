# ADR-004: MVP da Redis o‘rniga Postgres asosidagi job navbati

**Holat:** Qabul qilingan (foydalanuvchi qarori: "Redis faqat zarur bo‘lgan joyda"; 0-bosqichda amalga oshirildi va testlangan — `services/api/app/jobs/`)

**Kontekst:** Uzoq vazifalar bor (Docling parse, embedding, deep research, hisobot). Ular uchun navbat kerak.
10–30 foydalanuvchi va bitta worker uchun Redis zarur emas.

**Qaror:** `jobs` jadvali + `SELECT … FOR UPDATE SKIP LOCKED` bilan worker. Holat SSE orqali frontendga.

**Redis qo‘shish mezoni:** bir nechta worker va yuqori yuklama, rate-limiting, yoki kesh zarurati o‘lchov bilan tasdiqlansa — alohida ADR.

**Oqibatlar:** Bitta servis kam. Navbat kodi oddiy (~150 qator) va testlanadi.
