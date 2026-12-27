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
    "georgia": "Gruziya",
    "turkey": "Turkiya",
    "türkiye": "Turkiya",
}
MOST = 14
_PATTERNS = {en: re.compile(rf"(?<!\w){re.escape(en)}(?:s|es)?(?!\w)", re.I) for en in TERMS}


def glossary(texts: list[str]) -> str:
    """«corruption — korrupsiya; …» for the terms in the texts, those in more texts first; empty when none."""
    hits = {en: sum(bool(p.search(t)) for t in texts) for en, p in _PATTERNS.items()}
    found = sorted((en for en, n in hits.items() if n), key=lambda en: -hits[en])[:MOST]
    return "; ".join(f"{en} — {TERMS[en]}" for en in found)
