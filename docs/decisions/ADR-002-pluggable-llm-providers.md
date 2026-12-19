# ADR-002: Almashtiriladigan LLM provayderlari

**Holat:** Qabul qilingan (foydalanuvchi qarori, 2026-12-19)

**Kontekst:** Bitta provayderga bog‘lanib qolmaslik kerak. Lokal Ollama (RTX 3060, 6 GB) va tashqi API lar bitta arxitekturadan boshqarilishi kerak.
Maxfiy hujjatlar (chop etilmagan dissertatsiyalar) tashqi API ga yuborilmasligi mumkin.

**Qaror:**
- `services/api/app/llm/` da `LLMProvider` va `EmbeddingProvider` interfeyslari.
- Adapterlar: `openai_compat` (Ollama, OpenAI, vLLM, OpenRouter va boshqa OpenAI-mos endpointlar) va `anthropic`.
- Vazifa → profil xaritasi konfiguratsiyada (`chat`, `extraction`, `query_gen`, `embeddings`); kodda provayder nomi yozilmaydi.
- `privacy.confidential_documents: local` — maxfiy belgili hujjatlar faqat lokal profilga.
- Ishga tushishda imkoniyatlar (tool-calling, streaming) tekshiriladi; mos kelmasa — aniq xato.

**Muqobil:** LiteLLM — spike da baholanadi. Default — o‘z yupqa qatlamimiz (kamroq dependency).

**Oqibatlar:** Provayder almashtirish — faqat konfiguratsiya. Embedding modeli almashsa — qayta indekslash kerak (har chunk bilan model nomi saqlanadi).
