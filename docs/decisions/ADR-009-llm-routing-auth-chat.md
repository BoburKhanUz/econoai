# ADR-009: LLM adapterlari, maxfiylikka asoslangan marshrutlash, autentifikatsiya va SSE chat (1-bosqich)

**Holat:** Qabul qilingan (foydalanuvchi talabi, 2026-12-20; 1-bosqichda amalga oshirildi va testlangan)

**Kontekst:** 1-bosqichda quyidagilar talab qilindi:
- Ollama, OpenAI va Anthropic adapterlari;
- local-first marshrutlash;
- maxfiy ma’lumotni ruxsatsiz bulutli API ga yubormaslik;
- email/parol bilan kirish va httpOnly cookie;
- o‘zbekcha SSE chat, tarix PostgreSQL da.

Spike 5 (model sifati) natijalari **hali olinmagan**, shuning uchun model nomi kodda yoki defaultda bo‘lmasligi kerak.

## Qaror

### 1. LLM qatlami (`services/api/app/llm/`)
- O‘zimizning yupqa `httpx` adapterlarimiz ishlatiladi. Rasmiy SDK lar ham, LiteLLM ham qo‘shilmadi:
  ikkalasi ham ortiqcha dependency, bizga esa faqat streaming chat va health kerak.
- Uchta adapter bor:

  | Adapter | API | Joylashuv (locality) |
  |---|---|---|
  | `ollama` | native `/api/chat` (NDJSON), `/api/tags` | `local` |
  | `openai` | Chat Completions (SSE). `LLM_OPENAI_BASE_URL` orqali OpenAI-mos endpointlar bilan ham ishlaydi | `cloud` |
  | `anthropic` | Messages API (SSE) | `cloud` |

- ADR-002 dan farqi: Ollama uchun alohida native adapter yozildi. Sababi:
  - model yuklanganligini (`/api/tags`) tekshirish mumkin;
  - `num_ctx` ni boshqarish mumkin, aks holda Ollama uzun so‘rovni jimgina qisqartiradi.

  OpenAI adapteri OpenAI-mos serverlar uchun qoldi. Lekin u har doim `cloud` hisoblanadi, chunki maxfiylik qoidasi xato sozlash bilan buzilmasligi kerak.
- Model nomlari faqat env orqali beriladi (`LLM_*_MODEL`). Bo‘sh bo‘lsa — `not_configured`, va bu provayder chaqirilmaydi.
- Bulutli adapterlar `LLM_CLOUD_ENABLED=true` bo‘lmaguncha umuman yaratilmaydi. Default: `false`.

### 2. Marshrutlash (`app/llm/router.py`)
1. **Faqat lokal (`local_only`).** Quyidagi holatlarning birortasida faqat lokal provayderlar ishlatiladi:
   - suhbat maxfiy deb belgilangan;
   - xabarda maxfiy ma’lumot aniqlangan;
   - `LLM_ROUTING=local_only`.

   Lokal model ishlamasa, so‘rov xato bilan tugaydi va **bulutga yuborilmaydi**. Bu kodda alohida invariant tekshiruvi bilan himoyalangan.
2. **Navbat.** Default `local_first`: avval lokal, keyin `LLM_CLOUD_ORDER` bo‘yicha bulut. `cloud_first` — teskari tartib.
3. **Kutish muddati (circuit breaker).** Yaqinda xato bergan provayder `LLM_FAILURE_COOLDOWN_SECONDS` davomida navbat oxiriga suriladi.
4. **Fallback.** Boshqa provayderga faqat birinchi token kelguncha o‘tiladi. Javob o‘rtasida uzilsa, foydalanuvchiga aytiladi va qisman javob saqlanadi. Model jimgina almashtirilmaydi.
5. **Tarix.** Har bir provayderning kontekst oynasiga sig‘ishi uchun eng eski xabarlar qisqartiriladi.

### 3. Maxfiylik (`app/llm/privacy.py`)
- Evristik detektor quyidagilarni qidiradi:
  - JSHSHIR;
  - pasport;
  - bank karta (Luhn tekshiruvi bilan);
  - bank hisob raqami;
  - telefon;
  - email;
  - «maxfiy» belgilari.

  Bu kafolat emas, qo‘shimcha himoya qatlami. Xato topishi faqat suhbatni lokal qiladi.
- Topilma bo‘lsa, suhbat **doimiy** ravishda `local_only` bo‘ladi. Aks holda keyingi so‘rovlarda tarix bulutga ketib qoladi.
- Foydalanuvchi suhbatni o‘zi maxfiy deb belgilashi mumkin. Bu belgini qaytarib olib bo‘lmaydi.

### 4. Autentifikatsiya (`app/auth/`)
- Parollar argon2id bilan xeshlanadi (`argon2-cffi`).
- Sessiyalar server tomonda saqlanadi (`user_sessions`). Bazada faqat tokenning SHA-256 xeshi turadi, shuning uchun chiqishda sessiya haqiqatan bekor qilinadi. JWT ishlatilmadi.
- Cookie: `HttpOnly`, `SameSite=Lax`. Serverda `Secure` (`AUTH_COOKIE_SECURE=true`).
- CSRF himoyasi: o‘zgartiruvchi so‘rovlarda `Origin` / `Sec-Fetch-Site` tekshiriladi. Web proxy `X-Forwarded-Host` ni uzatadi.
- Ro‘yxatdan o‘tish default holatda yopiq. Ikki yo‘l bor:
  - taklif kodi bilan (`AUTH_REGISTRATION_CODE`);
  - CLI orqali: `python -m app.cli create-user`.
- Bir necha marta noto‘g‘ri paroldan keyin hisob vaqtincha bloklanadi.
- Noma’lum email va noto‘g‘ri parolga bir xil javob qaytariladi.

### 5. Chat (`app/chat/`, `app/api/chat.py`)
- Jadvallar: `conversations` va `messages`. Har bir javob bilan provider, model, locality, marshrut sababi, tokenlar, kechikish va holat saqlanadi.
- SSE hodisalari: `meta`, `start`, `delta`, `done` yoki `error`. Har 15 soniyada `: ping` yuboriladi.
- `Cache-Control: no-transform` header i proxy oqimni siqmasligi va buferlamasligi uchun qo‘yiladi.
- Model chaqiruvi alohida producer task da bajariladi, natija navbat orqali uzatiladi. Shu tufayli httpx oqimi bitta task ichida qoladi va mijoz uzilsa qisman javob saqlanadi.
- O‘zbekcha tizim prompti: raqam va manbani o‘ylab topmaslik, faqat A va B yo‘nalishlar.

## Yangi dependency lar
| Paket | Litsenziya | Sabab |
|---|---|---|
| `argon2-cffi` 25.1 (+ `argon2-cffi-bindings`) | MIT | parol xeshlash (argon2id) |
| `httpx` 0.29 (dev → runtime) | BSD-3-Clause | LLM adapterlari |

Frontendga yangi paket qo‘shilmadi. Markdown renderlash keyinga qoldirildi: hozircha matn `pre-wrap` sifatida chiqadi.

## Testlar
- Unit: adapterlar (`httpx.MockTransport`), registry, privacy, router. Fake provayderlar faqat `tests/` ichida.
- Integratsiya (haqiqiy PostgreSQL): auth, CSRF, CLI, chat CRUD, egalik, SSE, tarix, maxfiylik, fallback, qisman javob.
- Compose e2e: `scripts/smoke_test.py --expect-llm`. CI da Ollama konteyneri kichik model bilan ishlaydi.
  Bu faqat texnik zanjirni tekshiradi, javob sifatini emas.

## Oqibatlar
- Provayder yoki modelni almashtirish uchun faqat `.env` ni o‘zgartirish kifoya. Spike 5 natijasi kelgach, model `.env` da tanlanadi.
- Bulutli API larni foydalanuvchi yoki administrator ongli ravishda yoqadi. Maxfiy suhbatlar baribir lokal qoladi.
- Sessiyalar Postgres da saqlanadi, shuning uchun har bir so‘rovda bitta indeksli SELECT bajariladi. 10–30 foydalanuvchi uchun bu yetarli.

## Sinalmagan
- Haqiqiy OpenAI va Anthropic API lariga so‘rov yuborilmagan, chunki kalit yo‘q. Adapterlar hujjatdagi protokol bo‘yicha yozilgan va soxta transport bilan testlangan.
- GPU dagi Ollama sinalmagan. Faqat CPU dagi kichik model bilan tekshirilgan.
