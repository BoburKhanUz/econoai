# Namoyish materiallari (demo)

MVP namoyishi senariylari uchun fayllar. Senariylar `scripts/demo_scenarios.py` bilan avtomatik,
`docs/user-guide/namoyish-senariylari.md` bo‘yicha esa qo‘lda (brauzerda) bajariladi.
4-senariy (tadqiqot yordamchisi, 5-bosqich) ham `hududlar_panel_2010_2025.xlsx` dan foydalanadi: gipoteza
`ln_YHM` ~ `ln_Investitsiya` (panel, `Hudud`/`Yil`) shu faylda tekshiriladi. Bu senariy hali sinalmagan.

## `data/` — haqiqiy rasmiy statistika

| Fayl | Mazmuni |
|---|---|
| `hududlar_panel_2010_2025.xlsx` | 14 hudud × 16 yil (224 qator): aholi jon boshiga YHM, investitsiyalar, aholi, mehnatga layoqatli aholi va ulardan hisoblangan ustunlar |
| `respublika_2010_2025.xlsx` | O‘zbekiston Respublikasi bo‘yicha xuddi shu ko‘rsatkichlar, har yilga bitta qator (prognoz uchun) |

- **Manba:** O‘zbekiston Respublikasi Statistika agentligi, SIAT portali — <https://siat.stat.uz>
  (ko‘rsatkichlar: 660, 1900, 246, 2835). Har bir faylning **«Manba»** varag‘ida ko‘rsatkich nomi, kodi,
  o‘lchov birligi, agentlik izohi, yuklab olish manzili va sanasi yozilgan.
- **Litsenziya:** CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Ishlatganda manbani ko‘rsating.
- Qiymatlar o‘zgartirilmagan. Qo‘shilgan ustunlar (`Investitsiya_aholi_boshiga`, `Mehnat_ulushi`, `ln_YHM`,
  `ln_Investitsiya`) formulalari «Manba» varag‘ida.
- Yangilash: `cd services/api && uv run python ../../scripts/make_demo_data.py` (SIAT dan qayta yuklaydi).

## `data/namuna_xojalik_2021_2024.xlsx` — NAMUNA (haqiqiy emas)

5-senariy (xo‘jalik: foyda va rentabellik) uchun. Ochiq litsenziyali haqiqiy xo‘jalik hisoboti (ekinlar
bo‘yicha daromad va xarajatlar) yo‘q, shuning uchun bu fayl **o‘ylab topilgan** va shunday belgilangan:
- fayl nomi «namuna» bilan boshlanadi; varaq nomi «Xo‘jalik (namuna)»;
- «Manba» varag‘ida: «NAMUNA — haqiqiy xo‘jalik emas».

| Mazmuni | Qiymat |
|---|---|
| Qatorlar | 4 ekin (bug‘doy, paxta, sabzavot, bog‘) × 2021–2024 = 16 |
| Ustunlar | `yil`, `ekin`, `maydon_ga`, `hosil_t`, `tushum`, `urug`, `ogit`, `yoqilgi`, `ish_haqi`, `ijara` |
| Birlik | pul — ming so‘m; maydon — gektar; hosil — tonna |
| Xususiyati | paxta 2023–2024 yillari zarar ko‘radi; ijara (gektariga 1200) — doimiy xarajat |

Qayta yaratish: `cd services/api && uv run python ../../scripts/make_demo_farm.py` (tasodifiy son yo‘q, har safar
bir xil qiymatlar). Bu namunadan olingan natijalarni haqiqiy xo‘jalik haqida xulosa sifatida ishlatmang.

## `docs/` — namoyish uchun o‘quv matnlari

| Fayl | Mazmuni |
|---|---|
| `pul_massasi_inflyatsiya.pdf` | Pul massasi va inflyatsiya: nazariy asoslar (almashinuv tenglamasi, transmissiya, stasionarlik, kointegratsiya) |
| `panel_regressiya.pdf` | Panel regressiya: pooled, FE, RE, Hausman testi, klasterlangan xatolar |

Bu matnlarni EconoAI jamoasi platformani sinash uchun yozgan. Ular **ilmiy nashr emas** va har bir sahifada
shunday belgilangan. Ulardagi da’volar oxiridagi manbalarga bog‘langan; DOI lar Crossref orqali tekshirilgan.
Manba matni `docs/src/*.html`. PDF ni qayta yaratish:
`soffice --headless --convert-to pdf:writer_web_pdf_Export --outdir demo/docs demo/docs/src/*.html`.
