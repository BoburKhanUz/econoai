# Spike 05 — LLM va embedding baholash

**Holat (2026-12-19):** 1-qism bulutdagi konteynerda **CPU da** bajarildi (4 vCPU, 15 GB RAM, GPU yo‘q, Ollama 0.40.24).
Sifat natijalari haqiqiy model javoblaridan olingan. Ular foydalanuvchi kompyuterida ham amal qiladi, chunki bir xil model va bir xil kvantlash ishlatiladi.
**Tezlik raqamlari RTX 3060 uchun emas.** GPU tezligi va bulutli API bilan solishtirish **hali o‘lchanmagan**.

To‘liq hisobot: `docs/audit/2026-12-19-spike-results.md`, «2-tur — Spike 5» bo‘limi.

## 1. Natijalar (`results/`)

### 1.1 LLM — 30 ta o‘zbekcha savol

Barcha modellar quyidagi sozlamalar bilan sinaldi:
- `--provider ollama`, `think=off`;
- `num_predict=800`, `num_ctx=8192`, `temperature=0.2`;
- tizim prompti — `run_llm_eval.py` dagi EconoAI prompti.

| Model (Ollama, Q4_K_M) | Hajm | Litsenziya | Javob | Kirill | JSON | Uydirma DOI | To‘g‘rilik* | O‘zbek tili* | ≤2 ball* | CPU tok/s |
|---|---|---|---|---|---|---|---|---|---|---|
| `gemma4:e4b` | 6.58 GB | Apache-2.0 | 30/30 | 0.0 | 3/3 | 0 | **4.17** | **3.93** | 0 | 3.4 |
| `qwen3.5:9b` | 6.55 GB | Apache-2.0 | 30/30 | 0.0 | 3/3 | 0 | 3.43 | 3.59 | 5 | 3.6 |
| `qwen3.5:4b` | 3.32 GB | Apache-2.0 | 30/30 | 0.0 | 3/3 | 0 | 3.13 | 3.07 | 7 | 5.4 |

\* **AI yordamida qo‘yilgan dastlabki ball** (`*.scoring.csv`, `scorer=ai_preliminary`). Ekspert (kafedra o‘qituvchisi) tasdig‘i kerak.
1–5 shkala; `≤2 ball` — jiddiy xatoli javoblar soni.

Qo‘shimcha kuzatuvlar:
- **Thinking rejimi:** `qwen3.5:4b` standart `think` bilan 400 token chegarasida faqat "fikrlab", **bo‘sh javob** qaytardi.
  Shuning uchun `LLM_OLLAMA_THINK=off` qo‘shildi va default qilindi (`services/api`).
- **Kesilish:** 800 token chegarasida uzun tushuntirishlar kesildi: qwen3.5:4b — 13/30, qwen3.5:9b — 13/30, gemma4:e4b — 15/30.
  `services/api` dagi `LLM_MAX_OUTPUT_TOKENS=2048` (default) chat uchun mos; uni 800 dan pastga tushirmang.
- **«Yangi raqam» tekshiruvi** (`numbers_not_in_prompt`) qo‘pol. U `0.05` (ahamiyatlilik chegarasi), `43` (R²=0.43 → 43%) va `0.087` (`-0.087` ning moduli) ni ham sanaydi.
  Haqiqiy uydirma raqamlarni qo‘lda baholash ko‘rsatdi (`scoring.csv` izohlari).

### 1.2 Embedding — 12 ta o‘zbekcha so‘rov → 18 ta uz/ru/en matn

| Model | O‘lcham | recall@1 | recall@3 | MRR | Litsenziya |
|---|---|---|---|---|---|
| **`bge-m3`** | 1024 | **1.00** | **1.00** | **1.00** | MIT |
| `qwen3-embedding:0.6b` | 1024 | 0.67 | 0.83 | 0.75 | Apache-2.0 (model kartasi; Ollama manifestida litsenziya qatlami yo‘q) |
| `embeddinggemma` | 768 | 0.42 | 0.58 | 0.57 | Gemma Terms of Use |

To‘plam kichik (12 so‘rov). Natija yo‘nalishni ko‘rsatadi, lekin yakuniy isbot emas.

## 2. Qayta ishga tushirish (masalan, RTX 3060 kompyuterda)

```bash
ollama pull gemma4:e4b
```

```bash
python run_llm_eval.py --provider ollama --base-url http://localhost:11434 --model gemma4:e4b --think off --max-tokens 800
```

Ishlayotgan model GPU ga to‘liq sig‘ganini tekshiring. `PROCESSOR` ustunida `100% GPU` bo‘lishi kerak:

```bash
ollama ps
```

Embedding:

```bash
python run_embed_eval.py --base-url http://localhost:11434/v1 --model bge-m3
```

Tashqi API bilan solishtirish uchun kalit faqat env orqali beriladi va hech qachon commit qilinmaydi:

```bash
python run_llm_eval.py --provider anthropic --model <model-nomi> --api-key-env ANTHROPIC_API_KEY
```

```bash
python run_llm_eval.py --base-url https://api.openai.com/v1 --model <model-nomi> --api-key-env OPENAI_API_KEY
```

Chiqish fayllari:
- `<label>.summary.json` — avtomatik ko‘rsatkichlar.
- `<label>.jsonl` — barcha javoblar.
- `<label>.scoring.csv` — har bir javobga qo‘lda beriladigan ikki ball, 1–5 shkalada: to‘g‘rilik va o‘zbek tili sifati.

Avtomatik tekshiruvlar:
| Tekshiruv | Ma’nosi | Yaxshi natija |
|---|---|---|
| `cyrillic_ratio` | javobdagi kirill harflar ulushi | ≈ 0 |
| `numbers_not_in_prompt` | sharhlash vazifalarida promptda yo‘q raqamlar (qo‘lda tekshiriladi) | bo‘sh |
| `json_valid` | qidiruv so‘rovi JSON formati | 3/3 |
| `dois_in_answer` | "halollik" savollarida DOI keltirish (tekshirilmasa — uydirma) | 0 |
| `ollama.done_reason` | `length` — token chegarasida kesilgan | `stop` |
| `ollama.thinking_chars` | yashirin fikrlash matni uzunligi | 0 (think=off) |

## 3. OCR: Tesseract (hali sinalmagan)

```bash
sudo apt install tesseract-ocr tesseract-ocr-uzb tesseract-ocr-uzb-cyrl tesseract-ocr-rus
```

```bash
python ../04_docling/run.py <pdf_papka> --full-ocr --ocr tesseract --lang uz,en
```
