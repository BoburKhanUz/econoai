# ADR-007: Avval lokal namoyish, keyin server

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Qaror:**
- Namoyish foydalanuvchi kompyuterida (Zorin OS, Docker Compose): `docker compose up` → `http://localhost:3000`.
- Ollama hostda native yoki `--profile ollama` bilan.
- Server uchun: xuddi shu compose + `--profile server` (Caddy, HTTPS); farq faqat `.env` da.
- Fayllar `Storage` interfeysi orqali (MVP: lokal volume); S3-mos ombor keyin, kodni o‘zgartirmasdan.

**Oqibatlar:** Kodda `localhost` yoki lokal yo‘llar qattiq yozilmaydi; hammasi konfiguratsiyadan.
