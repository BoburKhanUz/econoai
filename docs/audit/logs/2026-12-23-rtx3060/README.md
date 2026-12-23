# P0-1: RTX 3060 noutbukda sinov (2026-12-23)

Sinovni foydalanuvchi o‘z noutbukida bajargan. Loglar uning terminal chiqishidan aynan ko‘chirilgan
(faqat shell prompti olib tashlangan, buyruq `$` bilan ko‘rsatilgan). Benchmark JSON fayli
(`--out ...bench.json`) noutbukda qolgan va bu yerga qo‘shilmagan.

## Muhit

| | |
|---|---|
| Kod | `develop` = `c8758df` (PR #61 merge). Toza `git clone -b develop`; `warm_cache` dagi SIAT qatorlari PR #61 kodini tasdiqlaydi, o‘shandan beri `develop` o‘zgarmagan |
| GPU | NVIDIA GeForce RTX 3060 Laptop GPU, 6144 MiB, drayver 550.163.01 (CUDA 12.4) |
| OS | Linux, Docker Engine (compose classic builder) |
| Ollama | 0.40.22, hostda tizim xizmati (konteynersiz) |
| Model | `gemma4:e4b`, `num_ctx` 8192, `think off` |
| Portlar | noutbukda 8000 va 3000 band edi: `.env` da `API_PORT=8010`, `WEB_PORT=3010`; skriptlar `--base http://localhost:3010` bilan |

## Natijalar

| # | Buyruq | Natija | Log |
|---|---|---|---|
| 1 | `smoke_test.py --expect-llm` | **ALL PASSED** — 81 PASS, 0 FAIL | `1-smoke-c8758df.log` |
| 2 | `bench_llm.py --runs 3` + `ollama ps` + `nvidia-smi` | **100% GPU**; generatsiya 78.9 / 95.2 / 86.9 tok/s (qisqa / sharh / bo‘lim, 3/3 urinish medianasi); sovuq start 5.74 s yuklash, 6.45 s birinchi javob; band VRAM 4706/6144 MiB, generatsiya paytida GPU 89% | `2-bench-c8758df.log` |
| 3 | `warm_cache.py` | **cache warmed** — qidiruv ×2, Crossref, mavzular, SIAT katalogi (3277), SIAT 1299 va 1326 | `3-warm-cache-c8758df.log` |
| 4 | `demo_scenarios.py --expect-llm --render --deep` | **1/1 passed, 137 s** — 66 PASS, 1 WARN, 0 FAIL; chuqur tadqiqot 80 s (3 savol, 15 manba, 1 tahrir raundi) | `4-demo-deep-render-c8758df.log` |
| 5 | Wi‑Fi o‘chiq (`curl` → `OFFLINE`), `demo_scenarios.py --expect-llm` | **1/1 passed, 50 s** — 55 PASS, 0 WARN, 0 FAIL | `5-demo-offline-c8758df.log` |
| 6 | `31b79e6` da (PR #62, #63 dan keyin, stek qayta qurilgan): `demo_scenarios.py --repeat 3 --expect-llm --render --deep` | **3/3 passed** (142 s, 127 s, 158 s) — 198 PASS, 2 WARN, 0 FAIL | `6-demo-x3-31b79e6.log` |
| 7 | `08b7da5` da (PR #64, #65 dan keyin, stek qayta qurilgan): `demo_scenarios.py --repeat 3 --expect-llm --render --deep` | **3/3 passed** (663 s, 772 s, 332 s) — 198 PASS, 2 WARN, 0 FAIL | `7-demo-x3-08b7da5.log` |
| 8 | 7-rundan keyin: `ollama --version`, `bench_llm.py` | 0.40.22; 73.6 / 96.1 / 86.3 tok/s, 100% GPU — 2-logdagi bilan bir xil | `8-bench-after-x3-08b7da5.log` |

Solishtirish uchun (GPU siz ishlab chiqish konteyneri, xuddi shu model): `--deep` bilan demo
2283–4695 s (`../2026-12-23-deep-citation-only-lines/2-demo-deep-fde5572.log`,
`../2026-12-22-regress-demo-x3-deep-04916f1.log`), benchmark 2.2–3.7 tok/s (`../2026-12-20-bench-cpu-no-gpu.log`).

## Topilganlar

1. **WARN (4-log) — tekshiruvchining soxta signali, model xatosi emas.** Model: «…Mehnat ulushining YHMga
   aniq ahamiyatli ta'sirini 5% dalilida ko‘rsatishga yetarli emas» — bu to‘g‘ri (p = 0.42, ahamiyatsiz).
   `app/analysis/claims.py` dagi `_NEGATED_AFTER` inkorni «ahamiyatli» dan keyin ko‘pi bilan 4 so‘z ichida
   qidiradi; bu jumlada «emas» 6-so‘z, «5%» tokeni ham qidiruvni to‘xtatadi. Jumla bilan qayta o‘ynatildi:
   `negated=False`. Alohida PR da tuzatiladi. 5-logda model boshqacha yozgan, WARN yo‘q.
2. **`ollama ps` va skriptdagi model hajmi (418–443 MB, «0.42 GB») haqiqiy VRAM emas.** Model diskda 6.6 GB;
   `nvidia-smi` 4706 MiB band ko‘rsatadi (unga ekran va boshqa dasturlar ham kiradi). GPU ulushi (`100% GPU`)
   va tezlik bunga bog‘liq emas.
3. **Noutbukdagi Ollama xizmatida avvaldan `override.conf` bor edi** (`OLLAMA_KEEP_ALIVE=30m`,
   `OLLAMA_CONTEXT_LENGTH=32768`). `KEEP_ALIVE` 2h ga o‘zgartirildi (`ollama ps` → «2 hours from now»).
   `CONTEXT_LENGTH` EconoAI ga ta’sir qilmaydi: ilova har so‘rovda `num_ctx` (8192) yuboradi
   (`app/llm/ollama.py`; bench va `ollama ps` da 8192). `ollama run` esa modelni 32768 kontekst bilan
   yuklaydi — shuning uchun modelni `ollama run` bilan emas, `warm_cache.py` / `bench_llm.py --warm` bilan
   isitish kerak (aks holda keyingi EconoAI so‘rovi modelni qayta yuklashi mumkin; bu **sinalmagan**).
4. **Oflayn rejimda tavsiyalarning birinchi varianti tekshiruvdan o‘tmagan** (`contradictions=1`), avtomatik
   bitta qayta yozish (N-3) bilan tuzalgan. Birinchi variant matni logda yo‘q — sababi (model yoki 1-banddagi
   tekshiruvchi xatosi) aniqlanmagan.
5. Hujjat savoliga javobda model LaTeX yozgan (`$M \cdot V = P \cdot Y$`). Skript xom oqimni chiqaradi; web
   LaTeX ni tozalaydi (R-6).

6. **`--repeat 3` dagi 2 ta WARN — ikkalasi ham to‘g‘ri topilgan (soxta signal emas):**
   - 1-takror, AI sharhi: «Mehnat ulushi … koeffitsienti 0.034 bo‘lib, bu ham ijobiy ta'sirni ko‘rsatadi» —
     hisoblangan p = 0.4204, ehtiyot so‘zisiz ta’sir da’vosi. Bu model xatosi; tahlil sharhida avtomatik qayta
     yozish yo‘q, shuning uchun foydalanuvchiga ogohlantirish bilan ko‘rsatiladi.
   - 1-takror, chuqur tadqiqot «Xulosa»: oxirgi paragrafda iqtibos yo‘q, 2 tahrir raundidan keyin ham —
     bo‘lim «tekshiruvdan o‘tmagan» deb belgilangan.
   - 2- va 3-takrorda bittadan sub-savol uchun annotatsiyali manba topilmagan va bo‘lim yozilmagan (ochiq
     ogohlantirish bilan) — kutilgan xatti-harakat.
   - PR #63 (inkor) tuzatishi: 3 takrordagi 13 ta tekshirilgan sharh jumlasida soxta ziddiyat yo‘q, lekin
     4-logdagi jumla turi qayta uchramadi — tuzatish real model bilan alohida tasdiqlanmagan.

7. **7-run (`08b7da5`) — 3/3 o‘tdi, lekin 4–5 baravar sekin; sababi aniqlanmadi.**
   - Model qadamlari sekinlashgan: metodologiya 23–26 s (6-runda 4 s); chuqur tadqiqotning yozish bosqichi
     1–2-takrorda 211 s va 180 s (6-runda 10–30 s), 3-takrorda yana ~20 s.
   - Ollama journali: model run boshida bir marta yuklangan, 43/43 qatlam GPU da, qayta yuklash yo‘q.
     Run’dan keyin `bench_llm.py` 2-logdagi tezlikni ko‘rsatdi (8-log). Noutbuk zaryadkaga ulangan.
   - Demak sekinlik run vaqtidagi vaqtinchalik holat (ehtimol GPU harorati/quvvat chegarasi yoki boshqa
     yuklama) — bu **tekshirilmagan taxmin**: run paytida GPU chastotasi va harorati yozib olinmagan.
   - WARN 1 (2-takror, chuqur tadqiqot): bitta bo‘limda iqtibossiz xatboshi, 2 tahrirdan keyin ham —
     to‘g‘ri belgilangan.
   - WARN 2 (3-takror, tavsiyalar): **tekshiruvchining soxta signali** — «… ahamiyati tasdiqlanmagan
     (p = 0.0738517) … nazariy va amaliy ahamiyatga ega bo‘lishi kerak» jumlasi to‘g‘ri. PR #66 da tuzatildi
     (real model bilan qayta sinalmagan).
   - Sharhni qayta yozish (PR #65): uchala sharhda ziddiyat chiqmadi, shuning uchun ishga tushmadi —
     **GPU da sinalmagan**. Tavsiyalardagi qayta yozish 3/3 takrorda ishladi (birinchi matnda 1 ta
     ziddiyat, qayta yozilgan matn olindi).

## Sozlashda uchragan muammolar (namoyish-noutbuk.md ga qo‘shildi)

| Belgi | Sabab | Yechim |
|---|---|---|
| `POSTGRES_PASSWORD is missing a value`, bench: «Model nomi yo‘q» | `.env` to‘ldirilmagan | `POSTGRES_PASSWORD` (`openssl rand -hex 16`) va `LLM_OLLAMA_MODEL` |
| `Bind for 0.0.0.0:8000 failed: port is already allocated`; web konteyneri yo‘q | noutbukda boshqa servislar 8000 va 3000 da | `API_PORT`, `WEB_PORT` ni `.env` da o‘zgartirish, skriptlarga `--base` |
| smoke: `ollama=unreachable` (`ConnectTimeout`) | `ufw` faol, Docker tarmog‘idan 11434 yopiq | `ufw allow from 172.16.0.0/12 to any port 11434 proto tcp` |
| `ollama pull`: `Error: EOF` darhol, manifestda | avvalgi yuklash paytida disk to‘lgan (`no space left on device`), chala fayllarning holat qismlari 0 bayt | joy bo‘shatish; `systemctl stop ollama`, shu blobning `-partial*` fayllarini o‘chirish, qayta `pull` |
| `pull` uzilib qoladi (DNS, `i/o timeout`, `connection reset`) | beqaror internet | `until ollama pull gemma4:e4b; do sleep 20; done` |
| `UNTIL 29 minutes from now` | xizmatdagi eski `OLLAMA_KEEP_ALIVE=30m` | `override.conf` dagi qatorni 2h ga, `daemon-reload`, `restart` |

## Sinalmaganlar

- **Oflayn — faqat yangi kesh bilan.** Kesh shu kuni (24 soatlik muddat ichida) to‘ldirilgan, shuning uchun
  manbalar tarmoqqa murojaat qilmasdan keshdan berilgan (`sources` da `ok`). Kesh muddati o‘tgan + tarmoq
  yo‘q holati (stale) noutbukda emas, faqat bulut stekida sinalgan (`../2026-12-23-siat-offline/README.md`).
  Oflayn `--deep` va `--render` bajarilmagan. Model qidiruv matnini keshdagidan boshqacha tuzsa, oflayn
  qidiruv javob bermaydi — bu holat sinalmagan.
- Web sahifadagi «keshdan» ogohlantirishi brauzerda oflayn ko‘rilmagan; Playwright noutbukda ishga tushirilmagan.
- `ufw` dagi `deny 11434/tcp` va sukutdagi siyosat tekshirilmagan; boshqa kompyuterdan 11434 ga ulanib
  bo‘lmasligi sinalmagan.
- `--repeat 3` 6- va 7-logda (`31b79e6`, `08b7da5`); oflayn holat bir marta.
- 7-rundagi sekinlik sababi (run paytida GPU chastotasi/harorati yozilmagan).
- P0-3 (DOCX ni MS Word da ochish) — bu sinovga kirmaydi.
