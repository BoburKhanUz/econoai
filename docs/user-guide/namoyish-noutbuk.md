# Namoyish noutbukini tayyorlash (RTX 3060, lokal GPU)

Bu hujjat 2027-01-17 namoyishi uchun noutbukni tayyorlash tartibini beradi. Stek lokal ishga tushadi
(`docker compose up`); Ollama esa noutbukning o‘zida (konteynersiz) GPU bilan ishlaydi.

> **Holat (2026-12-23):** qadamlar RTX 3060 Laptop (6 GB) noutbukda bajarildi: model `100% GPU` da,
> 79–95 tok/s, `smoke_test` va `demo_scenarios --deep --render` o‘tdi, Wi‑Fi o‘chiq holatda ham
> ssenariylar o‘tdi. Natija va cheklovlar — 3-bo‘lim oxirida va
> `docs/audit/logs/2026-12-23-rtx3060/README.md`. Sozlashda uchragan muammolar — 6-bo‘lim.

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

`POSTGRES_PASSWORD` ham bo‘sh qolmasligi kerak (masalan `openssl rand -hex 16` bilan yarating), aks holda
`docker compose up` «POSTGRES_PASSWORD is missing a value» deydi. Noutbukda 8000 yoki 3000-port boshqa
dastur bilan band bo‘lsa, `.env` da `API_PORT` / `WEB_PORT` ni o‘zgartiring (masalan 8010 va 3010) va
barcha skriptlarga `--base http://localhost:3010` bering (`bench_llm.py` dan tashqari — u Ollama ga
to‘g‘ridan-to‘g‘ri ulanadi).

Linux da Ollama faqat `127.0.0.1` ni tinglaydi, konteynerlar esa unga `host.docker.internal` orqali
murojaat qiladi. Shuning uchun Ollama xizmatiga `OLLAMA_HOST=0.0.0.0:11434` beriladi
(`sudo systemctl edit ollama` → `[Service]` ostida `Environment="OLLAMA_HOST=0.0.0.0:11434"`), so‘ng
`sudo systemctl restart ollama`. Windows/macOS dagi Docker Desktop da bu kerak emas.

> **Xavfsizlik:** Ollama API da parol yo‘q. `0.0.0.0` bilan u noutbuk ulangan **har bir tarmoqda**
> (namoyish zalidagi Wi‑Fi ham) ochiq bo‘ladi: boshqalar modelni ishlatishi, yangi model yuklashi yoki
> o‘chirishi mumkin. Shuning uchun 11434-portni faqat Docker tarmoqlari uchun oching, masalan `ufw` bilan:
>
> ```bash
> sudo ufw allow from 172.16.0.0/12 to any port 11434 proto tcp
> sudo ufw deny 11434/tcp
> sudo ufw enable
> ```
>
> (Docker tarmoqlari odatda `172.16.0.0/12` ichida; `docker network inspect econoai_default` bilan
> tekshiring.) 2026-12-23 da noutbukda `allow` qoidasi sinaldi: usiz smoke `ollama=unreachable
> (ConnectTimeout)` berdi, qo‘shilgach konteynerdan Ollama versiyasi olindi va smoke o‘tdi. `deny` qoidasi va boshqa kompyuterdan
> `curl http://<noutbuk-IP>:11434/api/version` javob bermasligi **sinalmagan**.

### Bir vaqtda bitta so‘rov va kutish muddatlari

Ollama xizmatiga quyidagilarni ham bering (xuddi `OLLAMA_HOST` kabi `Environment=` qatorlari):

- `OLLAMA_NUM_PARALLEL=1` — model bir vaqtda bitta so‘rovga javob beradi, qolganlari navbatda kutadi.
  Parallel slotlar kontekst xotirasini (`num_ctx`) ko‘paytiradi va 6 GB VRAM da modelning bir qismi
  CPU ga tushib, hamma javob sekinlashadi.
- `OLLAMA_KEEP_ALIVE=2h` — model xotiradan chiqarilmaydi (5-bo‘lim).

Ilova tomonida (`.env`) ikki muddat bor:

| O‘zgaruvchi | Default | Ma’nosi |
|---|---|---|
| `LLM_FIRST_TOKEN_TIMEOUT_SECONDS` | 300 | birinchi tokengacha kutish: navbat (boshqa so‘rov tugashi), model yuklanishi, uzun promptni o‘qish |
| `LLM_READ_TIMEOUT_SECONDS` | 120 | javob oqayotganda ikki bo‘lak orasidagi eng uzun pauza (oqim «qotib qolgan») |

API ga ulanish javobdan oldin uzilsa (masalan web proxy so‘rovni 300 s dan keyin uzsa), API model
so‘rovini ham bekor qiladi va Ollama o‘sha generatsiyani to‘xtatadi. Brauzer sahifani yopganda web proxy
API ga ulanishni hozircha uzmaydi — bu frontend backlogida (2026-12-20 dagi CPU regressiyasida bu yo‘q edi:
tashlab ketilgan so‘rov keyingisini 120 s dan ortiq ushlab turib, xatoga olib kelgan). RTX 3060 da
sovuq start 6.45 s, eng uzun (700 token) javob 8.12 s bo‘ldi — default muddatlar bilan barcha ssenariylar
o‘tdi (2026-12-23).

Model nomi faqat `.env` da turadi (ADR-002, ADR-009) — boshqa modelga o‘tish uchun kodni o‘zgartirish
shart emas.

## 3. GPU va tezlikni o‘lchash (RTX 3060 noutbukda bajariladi)

> **Muhim:** bu sinovni faqat NVIDIA GPU bor noutbukda o‘tkazing. Ishlab chiqish konteynerida GPU yo‘q;
> u yerdagi o‘lchovlar (pastda) **GPU benchmarki emas** va RTX 3060 natijasi sifatida ishlatilmaydi.

Repozitoriy ildizida, stek ishga tushirilgandan keyin (`docker compose up -d --build --wait`), quyidagi
buyruqlarni ketma-ket bajaring. `SANA` o‘rniga sinov sanasini yozing (masalan `2027-01-10`).
Windows (PowerShell) da `python3` o‘rniga `python`, `tee` o‘rniga `Tee-Object` ishlating.

1. GPU va drayverni tekshirish:

```bash
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
```

2. Ollama versiyasi va model:

```bash
ollama --version
```

```bash
ollama pull gemma4:e4b
```

3. Benchmark (sovuq start + har bir so‘rov 3 martadan; 10–20 daqiqa):

```bash
python3 scripts/bench_llm.py --runs 3 --out docs/audit/logs/SANA-rtx3060-bench.json | tee docs/audit/logs/SANA-rtx3060-bench.log
```

4. Model qayerda ishlayotganini Ollama’ning o‘zidan tekshirish (benchmarkdan darhol keyin, model hali yuklangan):

```bash
ollama ps | tee -a docs/audit/logs/SANA-rtx3060-bench.log
```

5. Namoyish ssenariylari GPU bilan (chuqur tadqiqot ham):

```bash
python3 scripts/demo_scenarios.py --expect-llm --render --deep | tee docs/audit/logs/SANA-rtx3060-demo.log
```

### Qabul mezonlari

Bu jadval o‘lchangan natija emas — natijani shu mezonlar bilan solishtirasiz.

| Tekshiruv | Qayerdan o‘qiladi | Mezon |
|---|---|---|
| GPU ko‘rinadi | 1-buyruq | `NVIDIA GeForce RTX 3060 ...` qatori, xotira ~6144 MiB |
| Benchmark yakunlandi | 3-buyruq | chiqish kodi 0, «Xatolar» qatori yo‘q |
| Model to‘liq GPU da | 3-buyruqdagi «Xotira … GPU da …%» va 4-buyruqdagi `PROCESSOR` | ≥ 99% va `100% GPU` |
| nvidia-smi mustaqil tekshiruvi | 3-buyruqdagi «nvidia-smi:» qatori | band xotira model hajmiga yaqin; «topilmadi» bo‘lmasligi kerak |
| Generatsiya tezligi | 3-buyruqdagi «Baho» qatori | ≥ 15 tok/s — tez; 6–15 — qoniqarli; < 6 — 4-bo‘limni bajaring |
| Sovuq start | 3-buyruqdagi «Sovuq start» qatori | qiymatni yozib qo‘ying — namoyishdan oldin model shuncha vaqt oldin yuklanishi kerak (5-bo‘lim) |
| Ssenariylar | 5-buyruq oxiri | `=== 1/1 passed ...`; WARN bo‘lsa, sababini logdan o‘qing |

Model qisman GPU da bo‘lsa (masalan `ollama ps` da `35%/65% CPU/GPU`) — 4-bo‘limga o‘ting.
Natija loglarini (`docs/audit/logs/SANA-rtx3060-*`) commit qiling: shundan keyingina GPU tezligi
«sinalgan» deb hisoblanadi.

### RTX 3060 natijasi (2026-12-23, `c8758df`)

| Tekshiruv | Natija |
|---|---|
| GPU | NVIDIA GeForce RTX 3060 Laptop GPU, 6144 MiB, drayver 550.163.01 |
| Model to‘liq GPU da | bench «100% — to‘liq GPU da», `ollama ps` → `100% GPU` |
| Generatsiya tezligi | 78.9 (qisqa), 95.2 (sharh), 86.9 (bo‘lim) tok/s — «tez» |
| Sovuq start | yuklash 5.74 s, birinchi javob 6.45 s |
| nvidia-smi | 4706/6144 MiB band, generatsiyada GPU 89% |
| `smoke_test.py --expect-llm` | ALL PASSED (81 PASS) |
| `demo_scenarios.py --expect-llm --render --deep` | 1/1 o‘tdi, 137 s (chuqur tadqiqot 80 s); 1 WARN — tekshiruvchining soxta signali, model xatosi emas |
| Wi‑Fi o‘chiq, `demo_scenarios.py --expect-llm` | 1/1 o‘tdi, 50 s, ogohlantirishsiz (kesh o‘sha kuni to‘ldirilgan) |
| `31b79e6`: `demo_scenarios.py --repeat 3 --expect-llm --render --deep` | 3/3 o‘tdi (142, 127, 158 s); 2 WARN — model xatolari, tekshiruvchi to‘g‘ri belgilagan |
| `08b7da5`: xuddi shu buyruq | 3/3 o‘tdi, lekin 4–5 baravar sekin (663, 772, 332 s); keyingi `bench_llm.py` normal — sabab aniqlanmagan. Namoyish oldidan `bench_llm.py` ni qayta ishga tushiring va noutbukni salqin joyda, zaryadkada saqlang |

`ollama ps` dagi `SIZE` (418 MB) va skriptdagi «Xotira: 0.42 GB» bu Ollama versiyasida haqiqiy VRAM ni
ko‘rsatmaydi; band xotirani `nvidia-smi` dan o‘qing. Loglar va sinalmaganlar ro‘yxati:
`docs/audit/logs/2026-12-23-rtx3060/README.md`.

### Sinov paytida GPU ni kuzatish (sekinlik sababini topish uchun)

`08b7da5` dagi sekin sinovda GPU harorati va chastotasi yozilmagani uchun sabab aniqlanmadi.
`scripts/gpu_monitor.py` buyruq bajarilayotgan paytda har 5 soniyada `nvidia-smi` dan harorat, grafik
chastota, quvvat va «throttle» sabablarini (issiqlik, quvvat chegarasi) yozadi va oxirida xulosa chiqaradi:

```bash
python3 scripts/gpu_monitor.py --out docs/audit/logs/SANA-gpu.csv -- python3 scripts/demo_scenarios.py --base http://localhost:3010 --repeat 3 --expect-llm --render --deep
```

Xulosada `SLOWDOWN: ... sw_thermal_slowdown` yoki `hw_thermal_slowdown` bo‘lsa — GPU qizib ketib
sekinlashgan (noutbukni sovutish taglikka qo‘ying, havo teshiklarini ochiq qoldiring); `sw_power_cap` —
quvvat chegarasi (zaryadkaga ulang, «Performance» rejimini tanlang). «no thermal or power throttling» bo‘lsa,
sabab GPU da emas. Skript haqiqiy NVIDIA GPU da hali sinalmagan (faqat soxta `nvidia-smi` bilan testlangan).

### GPU siz muhitdagi o‘lchov (faqat solishtirish uchun, GPU benchmarki emas)

Ishlab chiqish konteynerida (4 yadroli CPU, GPU yo‘q, `nvidia-smi` topilmadi) skript ikki o‘lchovda
2.2–3.7 tok/s ko‘rsatdi; Ollama `/api/ps` bu muhitda ma’nosiz GPU ulushini (15%) qaytardi — shuning uchun
skript `nvidia-smi` bilan alohida tekshiradi. Shu muhitda bitta chuqur tadqiqot 1543 s (≈ 26 daqiqa)
davom etgan (`docs/audit/2026-12-19-stage5-verification.md`). RTX 3060 natijasi yuqorida.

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
Shuning uchun `.env.example` da `EMBEDDING_NUM_GPU=0`: `bge-m3` CPU da ishlaydi (ADR-022, GPU da hali
o‘lchanmagan). Yoqish: `ollama pull bge-m3`, `.env` ga `EMBEDDING_MODEL=bge-m3` va `EMBEDDING_NUM_GPU=0`,
`docker compose up -d api worker`, so‘ng `docker compose exec api python -m app.cli reembed-documents`.
Hujjatga savol bergandan keyin `ollama ps`: `bge-m3` — `100% CPU`, chat modeli — `100% GPU` bo‘lishi kerak.
Chat modeli GPU dan siqib chiqarilsa, `.env` da `EMBEDDING_MODEL=` (bo‘sh) qilib, faqat matnli qidiruvga qayting.

## 5. Namoyish kuni: modelni oldindan «isitish»

Ollama modelni 5 daqiqa ishlatilmasa xotiradan chiqaradi; qayta yuklash sovuq start vaqtini oladi.

- Namoyish oldidan Ollama xizmatiga `OLLAMA_KEEP_ALIVE=2h` bering (yoki `-1` — doimiy). Xizmatda avvaldan
  sozlama fayli bo‘lishi mumkin — `systemctl cat ollama` bilan qaysi qiymat ustun ekanini tekshiring
  (6-bo‘lim). Tekshiruv: so‘rovdan keyin `ollama ps` dagi `UNTIL` «2 hours from now».
- Modelni `ollama run` bilan isitmang: u Ollama xizmatidagi `OLLAMA_CONTEXT_LENGTH` bilan yuklaydi, EconoAI
  esa `num_ctx` ni `.env` dagi `LLM_OLLAMA_MAX_CONTEXT` bilan yuboradi; farq bo‘lsa, birinchi so‘rov
  modelni qayta yuklashi mumkin (sinalmagan).
- Boshlashdan 5 daqiqa oldin: `python3 scripts/bench_llm.py --warm --runs 1` — model yuklanadi va
  tezlik yana bir bor tekshiriladi.
- So‘ng `python3 scripts/smoke_test.py --expect-llm` — butun stek va model javobi tekshiriladi.

## 6. Noutbukda uchragan muammolar (2026-12-23)

| Belgi | Sabab | Yechim |
|---|---|---|
| `POSTGRES_PASSWORD is missing a value`; `bench_llm.py`: «Model nomi yo‘q» | `.env` to‘ldirilmagan | 2-bo‘lim: `POSTGRES_PASSWORD` va `LLM_OLLAMA_MODEL` |
| `Bind for 0.0.0.0:8000 failed: port is already allocated`; `docker compose ps` da `web` yo‘q | port boshqa dastur bilan band | `.env` da `API_PORT` / `WEB_PORT`, skriptlarga `--base` (2-bo‘lim) |
| smoke: `ollama=unreachable` (`ConnectTimeout`), lekin hostda `ss -ltn` → `*:11434` | `ufw` Docker tarmog‘idan kelgan ulanishni yopgan | `sudo ufw allow from 172.16.0.0/12 to any port 11434 proto tcp`; tekshiruv: `docker compose exec api python -c "import urllib.request;print(urllib.request.urlopen('http://host.docker.internal:11434/api/version',timeout=5).read())"` |
| smoke: `ollama=model_missing` | model Ollama xizmatining papkasida yo‘q | `ollama pull gemma4:e4b`, `ollama list` |
| `ollama pull` darhol `Error: EOF` (manifest bosqichida), internet esa bor | oldingi yuklash paytida disk to‘lgan (`journalctl -u ollama` da `no space left on device`); chala fayl holat qismlari 0 bayt bo‘lib qolgan | `df -h /` bilan joyni tekshiring (model 6.6 GB + image’lar); `sudo systemctl stop ollama`, `sudo ls -la /usr/share/ollama/.ollama/models/blobs/ \| grep partial` dagi shu blobning `-partial*` fayllarini o‘chiring, `start`, qayta `pull` |
| `pull` uzilib qoladi (DNS xatosi, `i/o timeout`, `connection reset`) | beqaror internet | `until ollama pull gemma4:e4b; do sleep 20; done` — chala qismdan davom etadi |
| `ollama ps` → `UNTIL 29 minutes from now` | `/etc/systemd/system/ollama.service.d/override.conf` da avvaldan `OLLAMA_KEEP_ALIVE=30m` | `sudo sed -i 's/^Environment="OLLAMA_KEEP_ALIVE=.*/Environment="OLLAMA_KEEP_ALIVE=2h"/' /etc/systemd/system/ollama.service.d/override.conf`, `sudo systemctl daemon-reload && sudo systemctl restart ollama` |

Worker image birinchi qurilishda Docling modellarini ham yuklaydi (noutbukda butun qurilish 551 s); internet sekin bo‘lsa,
image’larni namoyishdan bir necha kun oldin quring.

## 7. 2026-12-24 yangilanishidan keyin noutbukda tekshirish (`develop` ≥ `911c445`)

VAR/IRF/Johansen, IMF, OCR va iqtibossiz xatboshini olib tashlash CPU stekda sinalgan
(`docs/audit/logs/2026-12-24-regress-911c445/README.md`), GPU noutbukda hali **sinalmagan**. Buyruqlar
repozitoriy ildizidan (`.env` dagi `WEB_PORT=3010` bilan); har bir buyruq chiqishini to‘liq saqlang.

1. Yangilash va qayta qurish (worker image endi ~4.8 GB: Tesseract OCR qo‘shildi; internet kerak):

   ```bash
   git fetch origin && git checkout develop && git pull --ff-only
   ```

   ```bash
   docker compose up -d --build --wait
   ```

2. Smoke va GPU kuzatuvi bilan 3 takroriy namoyish (sekinlik bo‘lsa, sababi CSV da ko‘rinadi):

   ```bash
   python3 scripts/smoke_test.py --base http://localhost:3010 --expect-llm 2>&1 | tee docs/audit/logs/SANA-smoke.log
   ```

   ```bash
   python3 scripts/gpu_monitor.py --out docs/audit/logs/SANA-gpu.csv -- python3 scripts/demo_scenarios.py --base http://localhost:3010 --repeat 3 --expect-llm --render --deep 2>&1 | tee docs/audit/logs/SANA-demo-x3.log
   ```

3. Yangi funksiyalar (IMF importi — internet kerak; VAR/IRF/Johansen sharhi haqiqiy model bilan; sun’iy skan
   PDF OCR). Natijada har bir sharh matni to‘liq chiqadi — dastur tekshiruvi tutmaydigan xatolarni (davr birligi,
   zid jumla) o‘qib tekshiring:

   ```bash
   python3 docs/audit/logs/2026-12-24-regress-911c445/new_features_probe.py --base http://localhost:3010 2>&1 | tee docs/audit/logs/SANA-new-features.log
   ```

4. Brauzer e2e (Playwright) GPU da hali bajarilmagan. Node ≥ 20.9 kerak; Chromium bir marta o‘rnatiladi:

   ```bash
   cd apps/web && npm ci && npx playwright install chromium
   ```

   ```bash
   E2E_BASE_URL=http://localhost:3010 E2E_EXPECT_LLM=1 npm run test:e2e -- --trace off 2>&1 | tee ../../docs/audit/logs/SANA-playwright.log
   ```

5. Haqiqiy skan: telefon yoki skaner bilan olingan 2–3 betlik PDF ni (masalan, darslik sahifasi) «Hujjatlar»
   sahifasida yuklang. Kutiladi: «N bet OCR» belgisi va matnga tayangan [n] havolali javob. Bet uchun ketgan
   vaqtni va tanilmagan so‘zlarni yozib qo‘ying (ayniqsa kirill va jadval).

Yuborish: `SANA-*.log` va `SANA-gpu.csv` fayllarini to‘liq (yoki `cat` chiqishini) yuboring.
