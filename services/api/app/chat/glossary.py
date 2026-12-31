"""Uzbek names of economic terms for the summary of English abstracts.

A small local model translates some terms word by word: on 2026-12-27 gemma4:e4b wrote «yolg'onchilik» for
corruption, «shaxsiy xabar yuborishlar» for personal remittances and «Turkiston» for Turkey. Only the terms
found in the given texts are added to the prompt, so it stays short."""

import re

TERMS: dict[str, str] = {
    "absorptive capacity": "o‘zlashtirish salohiyati",
    "budget deficit": "budjet taqchilligi",
    "capital formation": "kapital jamg‘arilishi",
    "causality": "sabab-oqibat bog‘liqligi",
    "cointegration": "kointegratsiya",
    "corruption": "korrupsiya",
    "crowding out": "siqib chiqarish",
    "economic freedom": "iqtisodiy erkinlik",
    "economic growth": "iqtisodiy o‘sish",
    "exchange rate": "valyuta kursi",
    "foreign aid": "tashqi yordam",
    "foreign direct investment": "to‘g‘ridan-to‘g‘ri xorijiy investitsiyalar",
    "gross domestic product": "yalpi ichki mahsulot (YaIM)",
    "gdp": "yalpi ichki mahsulot (YaIM)",
    "household": "uy xo‘jaligi",
    "human capital": "inson kapitali",
    "inequality": "tengsizlik",
    "institutional quality": "institutlar sifati",
    "interest rate": "foiz stavkasi",
    "labor productivity": "mehnat unumdorligi",
    "labour productivity": "mehnat unumdorligi",
    "long-run": "uzoq muddatli",
    "long run": "uzoq muddatli",
    "money supply": "pul massasi",
    "poverty": "kambag‘allik",
    "purchasing power": "xarid qobiliyati",
    "remittance": "pul o‘tkazmalari",
    "robustness": "natijaning barqarorligi",
    "short-run": "qisqa muddatli",
    "short run": "qisqa muddatli",
    "smallholder": "kichik fermer xo‘jaligi",
    "spillover": "yondosh ta’sir",
    "threshold": "chegaraviy qiymat",
    "trade openness": "savdo ochiqligi",
    "unemployment": "ishsizlik",
    "wage": "ish haqi",
    "per capita": "aholi jon boshiga",
    "quintile": "aholining beshdan bir qismi",
    "gini coefficient": "Jini koeffitsiyenti",
}
# Another country in the answer is an invented result: on 2026-12-31 the model wrote «Nijer» for Nigeria. Only
# names that a word-by-word translation gets wrong or that are close to one another.
COUNTRIES: dict[str, str] = {
    "austria": "Avstriya",
    "australia": "Avstraliya",
    "belarus": "Belarus",
    "cameroon": "Kamerun",
    "china": "Xitoy",
    "egypt": "Misr",
    "ethiopia": "Efiopiya",
    "france": "Fransiya",
    "georgia": "Gruziya",
    "germany": "Germaniya",
    "ghana": "Gana",
    "greece": "Gretsiya",
    "guinea": "Gvineya",
    "guyana": "Gayana",
    "hungary": "Vengriya",
    "india": "Hindiston",
    "indonesia": "Indoneziya",
    "iran": "Eron",
    "iraq": "Iroq",
    "japan": "Yaponiya",
    "jordan": "Iordaniya",
    "kenya": "Keniya",
    "korea": "Koreya",
    "kyrgyzstan": "Qirg‘iziston",
    "malaysia": "Malayziya",
    "mali": "Mali",
    "malawi": "Malavi",
    "mexico": "Meksika",
    "mongolia": "Mo‘g‘uliston",
    "morocco": "Marokash",
    "myanmar": "Myanma",
    "niger": "Niger",
    "nigeria": "Nigeriya",
    "philippines": "Filippin",
    "poland": "Polsha",
    "romania": "Ruminiya",
    "rwanda": "Ruanda",
    "slovakia": "Slovakiya",
    "slovenia": "Sloveniya",
    "south africa": "Janubiy Afrika Respublikasi",
    "south korea": "Janubiy Koreya",
    "spain": "Ispaniya",
    "sweden": "Shvetsiya",
    "switzerland": "Shveytsariya",
    "tajikistan": "Tojikiston",
    "thailand": "Tailand",
    "tunisia": "Tunis",
    "turkey": "Turkiya",
    "türkiye": "Turkiya",
    "turkmenistan": "Turkmaniston",
    "uganda": "Uganda",
    "ukraine": "Ukraina",
    "vietnam": "Vyetnam",
    "zambia": "Zambiya",
    "zimbabwe": "Zimbabve",
}
MOST, MOST_COUNTRIES = 14, 10


def _pattern(en: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(en)}(?:s|es)?(?!\w)", re.I)


_TERMS = {en: _pattern(en) for en in TERMS}
_COUNTRIES = {en: _pattern(en) for en in COUNTRIES}


def _found(texts: list[str], patterns: dict[str, re.Pattern[str]], most: int) -> list[str]:
    hits = {en: sum(bool(p.search(t)) for t in texts) for en, p in patterns.items()}
    return sorted((en for en, n in hits.items() if n), key=lambda en: -hits[en])[:most]


def glossary(texts: list[str]) -> str:
    """«corruption — korrupsiya; …» for the terms and then the countries in the texts, those in more texts
    first; empty when none."""
    countries = _found(texts, _COUNTRIES, MOST_COUNTRIES)
    if "south korea" in countries and "korea" in countries:
        countries.remove("korea")
    names = {en: TERMS[en] for en in _found(texts, _TERMS, MOST)} | {en: COUNTRIES[en] for en in countries}
    return "; ".join(f"{en} — {uz}" for en, uz in names.items())
