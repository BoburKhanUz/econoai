# Namoyish noutbukini tayyorlash (RTX 3060, lokal GPU)

Bu hujjat 2027-01-17 namoyishi uchun noutbukni tayyorlash tartibini beradi. Stek lokal ishga tushadi
(`docker compose up`); Ollama esa noutbukning o‘zida (konteynersiz) GPU bilan ishlaydi.

> **Holat:** quyidagi qadamlar va `scripts/bench_llm.py` faqat GPU siz muhitda (CPU) sinalgan.
> RTX 3060 dagi tezlik va GPU ulushi **sinalmagan** — ular siz skriptni noutbukda ishga tushirgandan
> keyin ma’lum bo‘ladi. Natijani `docs/audit/logs/` ga saqlang.

## 1. Talablar

- NVIDIA drayveri o‘rnatilgan: `nvidia-smi` GPU nomini va xotirasini ko‘rsatishi kerak.
  RTX 3060 Laptop da odatda 6 GB VRAM bo‘ladi.
- Docker (Linux da Docker Engine + Compose, Windows da Docker Desktop + WSL2).
- Ollama ning rasmiy o‘rnatuvchisi (<https://ollama.com/download>). Ollama `--profile ollama` konteyneri
  orqali emas, noutbukning o‘zida ishlaydi: shunda GPU ni qo‘shimcha sozlamasiz ishlatadi.
- Python 3 (skriptlar faqat standart kutubxonadan foydalanadi).

## 2. Model va `.env`

```bash
ollama pull gemma4:e4b
```

`.env` (repozitoriyga joylanmaydi):

```
LLM_OLLAMA_BASE_URL=http://host.docker.internal:11434
LLM_OLLAMA_MODEL=gemma4:e4b
LLM_OLLAMA_MAX_CONTEXT=8192
LLM_OLLAMA_THINK=off
```

Linux da Ollama faqat `127.0.0.1` ni tinglaydi, konteynerlar esa unga `host.docker.internal` orqali
murojaat qiladi. Shuning uchun Ollama xizmatiga `OLLAMA_HOST=0.0.0.0:11434` beriladi
(`sudo systemctl edit ollama` → `[Service]` ostida `Environment="OLLAMA_HOST=0.0.0.0:11434"`), so‘ng
`sudo systemctl restart ollama`. Windows/macOS dagi Docker Desktop da bu kerak emas.

Model nomi faqat `.env` da turadi (ADR-002, ADR-009) — boshqa modelga o‘tish uchun kodni o‘zgartirish
shart emas.

## 3. GPU va tezlikni o‘lchash

```bash
python3 scripts/bench_llm.py --out bench-rtx3060.json
```

Skript ilova bilan bir xil so‘rov yuboradi (`/api/chat`, xuddi shu `num_ctx` va `think`), shuning uchun
o‘lchangan xotira va tezlik namoyishdagi bilan bir xil bo‘ladi. U quyidagilarni chiqaradi:

| Qator | Ma’nosi |
|---|---|
| Sovuq start | modelni xotiraga yuklash vaqti — kompyuter qayta yoqilgandan keyingi birinchi so‘rov narxi |
| Xotira … GPU da …% | Ollama `/api/ps`: model va kontekst xotirasining qancha qismi GPU da |
| nvidia-smi | drayverdan mustaqil tekshiruv (model yuklangan paytda band xotira) |
| generatsiya tok/s | javob yozish tezligi (qisqa javob, sharh va bo‘lim o‘lchamidagi so‘rovlar) |
| Baho | eng sekin generatsiya: ≥ 15 tok/s — tez; 6–15 — qoniqarli; < 6 — sekin |

Ishlab chiqish konteynerida (4 yadroli CPU, GPU yo‘q) skript ikki o‘lchovda 2.2–3.7 tok/s ko‘rsatdi. Shu muhitda bitta
chuqur tadqiqot 1543 s (≈ 26 daqiqa) davom etgan (`docs/audit/2026-12-19-stage5-verification.md`).
GPU da sezilarli tezroq bo‘lishi kutiladi, ammo bu hali **sinalmagan**.

## 4. Model GPU ga to‘liq sig‘masa-sig‘masa

`GPU da 100%` va `ollama ps` dagi `PROCESSOR` ustunida `100% GPU` bo‘lsa — hammasi joyida.
Agar qisman (masalan `35%/65% CPU/GPU`) bo‘lsa, quyidagi tartibda sinab ko‘ring va har safar skriptni
qayta ishga tushiring:

1. Ollama xizmatiga kontekst xotirasini kichraytiruvchi sozlamalar:
   `OLLAMA_FLASH_ATTENTION=1` va `OLLAMA_KV_CACHE_TYPE=q8_0` (2-bo‘limdagi kabi `Environment=` qatorlari),
   so‘ng Ollama ni qayta ishga tushiring.
2. `.env` da `LLM_OLLAMA_MAX_CONTEXT=6144` (uzun hujjat savollari uchun kontekst qisqaradi).
3. Kichikroq model: `ollama pull qwen3.5:4b` va `.env` da `LLM_OLLAMA_MODEL=qwen3.5:4b`
   (ADR-010 baholashida sifati pastroq edi — namoyish ssenariylarini qayta ishga tushirib tekshiring).

`EMBEDDING_MODEL` yoqilgan bo‘lsa, embedding modeli ham shu GPU xotirasidan joy oladi; bu holda
Ollama modellarni almashtirib yuklashi mumkin (birinchi so‘rov sekinlashadi).

## 5. Namoyish kuni: modelni oldindan «isitish»

Ollama modelni 5 daqiqa ishlatilmasa xotiradan chiqaradi; qayta yuklash sovuq start vaqtini oladi.

- Namoyish oldidan Ollama xizmatiga `OLLAMA_KEEP_ALIVE=2h` bering (yoki `-1` — doimiy).
- Boshlashdan 5 daqiqa oldin: `python3 scripts/bench_llm.py --warm --runs 1` — model yuklanadi va
  tezlik yana bir bor tekshiriladi.
- So‘ng `python3 scripts/smoke_test.py --expect-llm` — butun stek va model javobi tekshiriladi.
