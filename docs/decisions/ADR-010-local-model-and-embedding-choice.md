# ADR-010: Lokal LLM va embedding modeli tanlovi (Spike 5 natijasi)

**Holat:** Taklif. Tasdiqlash uchun ikki shart bor:
- foydalanuvchi RTX 3060 da GPU tezligini tekshiradi — *bajarildi 2026-12-23:* `100% GPU`, 79–95 tok/s (`docs/audit/logs/2026-12-23-rtx3060/README.md`);
- ekspert ballarni tasdiqlaydi.

**Kontekst:** ADR-002 va ADR-009 model nomini kodga emas, `.env` ga qo‘ydi va tanlovni Spike 5 ga qoldirdi.
Spike 5 bulutdagi konteynerda CPU da bajarildi. To‘liq natijalar: `docs/audit/2026-12-19-spike-results.md`, «2-tur».

Sinov to‘plamlari:
- LLM: 30 ta o‘zbekcha savol, 6 GB VRAM ga mo‘ljallangan uchta nomzod.
- Embedding: 12 ta o‘zbekcha so‘rov → uz/ru/en matnlar, uchta nomzod.

| | gemma4:e4b | qwen3.5:9b | qwen3.5:4b |
|---|---|---|---|
| To‘g‘rilik (dastlabki AI ball, 1–5) | **4.17** | 3.43 | 3.13 |
| O‘zbek tili (1–5) | **3.93** | 3.59 | 3.07 |
| Jiddiy xatoli javoblar | **0** | 5 | 7 |
| Uydirma DOI | 0 | 0 | 0 |
| Litsenziya | Apache-2.0 | Apache-2.0 | Apache-2.0 |
| Ollama hajmi | 6.58 GB | 6.55 GB | 3.32 GB |

Embedding: `bge-m3` (MIT) recall@1 = 1.00. `qwen3-embedding:0.6b` 0.67, `embeddinggemma` 0.42.

## Qaror (taklif)

1. **Lokal chat modeli:** `LLM_OLLAMA_MODEL=gemma4:e4b`, `LLM_OLLAMA_THINK=off`.
   - Zaxira: `qwen3.5:9b`.
   - Kam resursli kompyuter uchun: `qwen3.5:4b`.
   - Model nomi kodda va defaultda **yozilmaydi** (ADR-002/009). Bu qiymat `.env.example` izohida tavsiya sifatida beriladi.
2. **Thinking:** `LLM_OLLAMA_THINK=off` default.
   Spike da `qwen3.5:4b` standart rejimda token chegarasini fikrlashga sarfladi va bo‘sh javob qaytardi.
3. **Embedding:** `bge-m3` tanlanadi (Ollama orqali, 1024 o‘lcham).
   - pgvector ustuni `vector(1024)`.
   - Har chunk bilan `embedding_model` saqlanadi (arx. 4.5).
   - Embedding migratsiyasi 2-bosqichda, hujjatlar moduli bilan qo‘shiladi.
4. **Faktlar va raqamlar LLM bilimidan olinmaydi.**
   - Uchala model ham yondosh fakt xatolari qildi.
   - Ikkitasi natija sharhida raqamni buzdi.
   - Shu sababli faktlar connectorlardan keladi (ADR-006).
   - Ekonometrika natijasi LLM ga tuzilgan JSON bilan beriladi. Javobdagi raqamlar kirish raqamlari bilan avtomatik solishtiriladi (3-bosqich).

## Oqibatlar

- Yangi dependency yo‘q. Kodda o‘zgarish faqat `LLM_OLLAMA_THINK` sozlamasi (testlangan).
- **Ochiq xavflar (sinalmagan):**
  - `gemma4:e4b` 6 GB VRAM ga to‘liq sig‘masligi mumkin. Tekshirish: `ollama ps` → `PROCESSOR` ustuni.
    *2026-12-23:* RTX 3060 Laptop da `num_ctx` 8192 bilan `100% GPU` — sig‘di (embedding modeli yoqilmagan holda).
    Sig‘masa, quyidagilardan biri: `LLM_OLLAMA_MAX_CONTEXT` ni kamaytirish, `qwen3.5:4b` ga o‘tish yoki bulutli modeldan foydalanish (maxfiy bo‘lmagan so‘rovlar uchun).
  - CPU da birinchi tokengacha vaqt uzun tarixda `LLM_READ_TIMEOUT_SECONDS=120` dan oshishi mumkin. GPU da o‘lchanadi.
    *2026-12-23:* GPU da sovuq start 6.45 s, 700 tokenli javob 8.12 s; default muddatlar bilan ssenariylar o‘tdi.
- Bulutli API bilan sifat solishtiruvi qilinmagan. U to‘lovli kalit talab qiladi va foydalanuvchi qaroriga bog‘liq.
  Shu sababli ADR-009 dagi `LLM_CLOUD_ENABLED=false` default o‘zgarmaydi.
