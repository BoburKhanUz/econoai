# ADR-003: PostgreSQL + pgvector

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Kontekst:** 10–30 foydalanuvchi, hujjatlar soni minglab chunk darajasida. Alohida vektor DB (Qdrant) qo‘shimcha servis va zaxira nusxa talab qiladi.

**Qaror:** `pgvector/pgvector:pg16` image. Vektorlar `chunks` jadvalida; gibrid qidiruv uchun Postgres full-text search.

**Oqibatlar:** Bitta DB — oddiyroq deploy va zaxira. Hajm keskin oshsa, Qdrant ga ko‘chish `documents/` ichidagi retriever interfeysi orqali mumkin.
