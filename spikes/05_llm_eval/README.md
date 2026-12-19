# Spike 05 — LLM va embedding baholash (sizning kompyuteringizda)

Bu spike bulutdagi muhitda bajarilmadi: unda GPU, Ollama va LLM API kaliti yo‘q.
Skriptlar faqat "plumbing" darajasida (soxta lokal server bilan) tekshirildi — **model natijalari hali yo‘q**.

## 1. Tayyorgarlik (Zorin OS)

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

```bash
python3.11 -m venv .venv && . .venv/bin/activate && pip install requests
```

Modellarni yuklang. 6 GB VRAM uchun ~8B gacha (4-bit) modellar to‘liq GPU da ishlaydi; kattaroqlari qisman CPU ga o‘tadi (32 GB RAM bor, lekin sekin).
Ollama kutubxonasidagi eng so‘nggi versiyalarni tekshiring — quyidagilar faqat boshlang‘ich nomzodlar:

```bash
ollama pull qwen3:8b
```

```bash
ollama pull gemma3:4b
```

```bash
ollama pull bge-m3
```

```bash
ollama pull qwen3-embedding:0.6b
```

Model litsenziyalarini ham qayd eting (Qwen — Apache-2.0; Gemma — Gemma Terms of Use; Llama — Llama Community License).

## 2. LLM baholash (30 ta o‘zbekcha savol)

```bash
python run_llm_eval.py --base-url http://localhost:11434/v1 --model qwen3:8b
```

```bash
python run_llm_eval.py --base-url http://localhost:11434/v1 --model gemma3:4b
```

Tashqi API bilan solishtirish (kalit faqat env orqali, hech qachon commit qilinmaydi):

```bash
export ANTHROPIC_API_KEY=...   # yoki OPENAI_API_KEY va h.k.
```

```bash
python run_llm_eval.py --provider anthropic --model <model-nomi> --api-key-env ANTHROPIC_API_KEY
```

```bash
python run_llm_eval.py --base-url https://api.openai.com/v1 --model <model-nomi> --api-key-env OPENAI_API_KEY
```

Natijalar `results/` papkasida:
- `<label>.summary.json` — avtomatik ko‘rsatkichlar
- `<label>.jsonl` — barcha javoblar
- `<label>.scoring.csv` — **qo‘lda baholash**: har javobga 1–5 (to‘g‘rilik, o‘zbek tili sifati). Iloji bo‘lsa, kafedradan bir mutaxassis baholasin.

Avtomatik tekshiruvlar:
| Tekshiruv | Ma’nosi | Yaxshi natija |
|---|---|---|
| `cyrillic_ratio` | javobdagi kirill harflar ulushi | ≈ 0 |
| `numbers_not_in_prompt` | sharhlash vazifalarida o‘ylab topilgan raqamlar | bo‘sh |
| `json_valid` | qidiruv so‘rovi JSON formati | 3/3 |
| `dois_in_answer` | "halollik" savollarida DOI keltirish (tekshirilmasa — uydirma) | 0 |
| `tokens_per_sec`, `seconds` | tezlik | — |

## 3. Embedding baholash (o‘zbekcha so‘rov → uz/ru/en matnlar)

```bash
python run_embed_eval.py --base-url http://localhost:11434/v1 --model bge-m3
```

```bash
python run_embed_eval.py --base-url http://localhost:11434/v1 --model qwen3-embedding:0.6b
```

Ko‘rsatkichlar: `recall@1`, `recall@3`, `mrr`, til bo‘yicha taqsimot.

## 4. OCR: Tesseract (o‘zbek tili paketlari bilan)

Bulut muhitida Tesseract yo‘q edi. Skanerlangan o‘zbekcha hujjatlar uchun sinab ko‘ring:

```bash
sudo apt install tesseract-ocr tesseract-ocr-uzb tesseract-ocr-uzb-cyrl tesseract-ocr-rus
```

```bash
python ../04_docling/run.py <pdf_papka> --full-ocr --ocr tesseract --lang uz,en
```

## 5. Natijalarni qaytarish

`results/*.summary.json`, `results/embed_*.json` va to‘ldirilgan `*.scoring.csv` fayllarini menga yuboring
(yoki `spikes/05_llm_eval/results/` ga commit qiling — ichida maxfiy ma’lumot yo‘qligini tekshirib).
Shular asosida ADR-002 dagi `tasks` xaritasi (qaysi vazifaga qaysi model) to‘ldiriladi.
