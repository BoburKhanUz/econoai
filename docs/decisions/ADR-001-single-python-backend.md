# ADR-001: MVP da yagona Python backend (Go yo‘q)

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Kontekst:** Namoyishgacha 29 kun. AI, hujjat, statistika va ekonometrika mantiqi Python ekotizimida (statsmodels, linearmodels, docling).
Go + Python ikki backend — ikki autentifikatsiya, ikki deploy, ikki test to‘plami degani.

**Qaror:** Frontend — Next.js + TypeScript. Backend — Python 3.11 + FastAPI, yagona servis (+ shu koddan worker jarayoni).

**Oqibatlar:** Tezroq MVP. Go keyinchalik alohida qaror bilan qaytishi mumkin (masalan, yuklama oshganda yoki alohida biznes-mantiq uchun);
FastAPI API si OpenAPI orqali hujjatlangani sababli bu o‘tish mumkin bo‘lib qoladi.
