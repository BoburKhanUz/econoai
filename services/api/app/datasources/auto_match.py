"""Deterministic mapping of indicator terms (extracted from a question) to official indicators (ADR-029).

Nothing here calls a network or a language model. A term is matched in two steps:
1. `match_concept`: a small curated table of common macro indicators. A term matches only when *every*
   meaningful word of it is explained by the concept, so «paxta eksporti» (cotton exports) never becomes
   "exports".
2. `score_catalog`: the same idea over the real SIAT catalogue for everything else, with a score; matches
   below THRESHOLD are only shown to the user as hints.

Uzbek is agglutinative («inflyatsiyaning», «eksportiga», «YaIMdagi»), so words are compared by a light stem:
case ending, possessive and plural are cut, in that order, once each.
"""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import cache, lru_cache

from app.datasources.siat import CatalogEntry

THRESHOLD = 0.9  # score_catalog: every word of the term is in the name and the name adds nothing essential
HINT = 0.25  # weaker similarity than this is not even worth showing as a hint
CLOSE = 0.1  # candidates within this distance of the best one are named to the user

# --- words ----------------------------------------------------------------------------------------------

_APOSTROPHES = dict.fromkeys(map(ord, "'‘’ʻʼ`´′՚ʹ"))
# Cyrillic letters that look Latin occur inside Latin SIAT names («хo‘jаligi»).
_HOMOGLYPHS = str.maketrans("аеорсухі", "aeopcyxi")
_WORD = re.compile(r"[^\W_]+")
_ACRONYMS = {"yaim", "yim", "yahm", "yhm", "gdp", "grp", "xti", "fdi", "cpi", "ini"}
_CASES = ("dagi", "gacha", "ning", "dan", "ni", "ga", "da")
_SYNONYMS = {
    "nisbat": "ulush",
    "nisbatan": "ulush",
    "ortish": "osish",
    "kopayish": "osish",
    "growing": "growth",
}


def norm(text: str) -> str:
    """Case-folded text without apostrophes: o‘sish, o'sish and osish are the same word."""
    t = unicodedata.normalize("NFC", text).casefold().translate(_HOMOGLYPHS)
    return t.translate(_APOSTROPHES)


def stem(word: str) -> str:
    """Light stem of a normalised Uzbek word: case, possessive and plural endings are cut."""
    for a in _ACRONYMS:
        if word.startswith(a) and re.fullmatch(r"(si|i)?(dagi|gacha|ning|dan|ni|ga|da)?", word[len(a) :]):
            return a
    for s in _CASES:
        if word.endswith(s) and len(word) - len(s) >= 4:
            word = word[: -len(s)]
            break
    for s in ("si", "i"):
        if word.endswith(s) and len(word) - len(s) >= 3:
            word = word[: -len(s)]
            break
    if word.endswith("lar") and len(word) >= 6:
        word = word[:-3]
    if word.endswith("i") and len(word) >= 5:  # aholisi -> aholi -> ahol, the same as aholi -> ahol
        word = word[:-1]
    if word.endswith("lig"):  # kambag‘alligi -> kambag‘allik
        word = word[:-1] + "k"
    elif word.endswith("og") and len(word) >= 5:  # qishlog‘i -> qishloq
        word = word[:-1] + "q"
    return _SYNONYMS.get(word, word)


def stem_en(word: str) -> str:
    word = word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
    return _SYNONYMS.get(word, word)


# Words that do not change which indicator is meant.
_NEUTRAL_UZ = {
    stem(w)
    for w in norm(
        "hajmi darajasi miqdori soni ko‘rsatkichi dinamikasi o‘zgarishi holati jami umumiy yillik yil yillar "
        "davr davri O‘zbekiston respublikasi mamlakat mamlakatimiz bo‘yicha va bilan uchun sur’ati "
        "statistikasi ma’lumotlari foiz foizda foizi oxirgi so‘nggi hisobida ning milliy usulida kesimida "
        "bog‘liqlik bog‘liqligi ta’siri munosabati o‘rtasida o‘rtasidagi o‘zaro tahlili"
    ).split()
}
_NEUTRAL_EN = {
    stem_en(w)
    for w in (
        "of the in and for a to rate level total annual volume number amount uzbekistan republic data change "
        "dynamics trend value yearly by percentage percent national "
        "dependency dependence relationship impact effect influence between on"
    ).split()
}


@lru_cache(maxsize=20_000)  # the SIAT catalogue (~2400 annual names, two languages) is compared repeatedly
def tokens(text: str, en: bool = False) -> frozenset[str]:
    """Meaningful word stems of a term or an indicator name."""
    words = _WORD.findall(norm(text))
    if en:
        return frozenset(stem_en(w) for w in words) - _NEUTRAL_EN
    return frozenset(stem(w) for w in words) - _NEUTRAL_UZ


# --- curated table --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Concept:
    column: str  # dataset column name: plain ASCII, so a small model can repeat it exactly
    label: str
    uz: tuple[str, ...]
    en: tuple[str, ...]
    wb: str | None = None  # WDI code
    unit: str | None = None  # unit of the World Bank series, from its official name
    imf: str | None = None  # IMF WEO code, for series the two others lack and for tables that need them
    siat: int | None = None  # SIAT indicator with a national (Republic) annual series
    extra: str = ""  # words that may accompany the term without changing the indicator
    prefer_siat: bool = False
    note: str = ""  # said to the user whenever the concept is used


_USD = "joriy narxlarda, AQSh dollari"
_GDP = "YaIMga nisbatan foiz"

# Every `wb` code was requested from the live World Bank API v2 (source=2, WDI) for UZB and KAZ on 2026-12-27
# and returned annual values for UZB; every `siat` id was opened on the live SIAT portal the same day and has
# an annual row for the Republic (code 1700). The numbers in the comments are the years available for UZB.
CONCEPTS: tuple[Concept, ...] = (
    Concept(
        "yaim",
        "Yalpi ichki mahsulot (YaIM)",
        ("YaIM", "YIM", "yalpi ichki mahsulot"),
        ("GDP", "gross domestic product"),
        wb="NY.GDP.MKTP.CD",  # 1990–2025
        imf="NGDPD",
        unit=_USD,
        siat=1920,  # 1991–2025
        extra="nominal joriy narxlarda current us dollar",
        note="YaIM joriy narxlarda olindi (narx o‘zgarishi ham kiradi). Real o‘sish kerak bo‘lsa, savolda "
        "«YaIM o‘sishi» deb yozing.",
    ),
    Concept(
        "real_yaim",
        "Real YaIM (2015-yil narxlarida)",
        ("real YaIM", "real yalpi ichki mahsulot", "doimiy narxlarda YaIM"),
        ("real GDP", "GDP constant prices", "real gross domestic product"),
        wb="NY.GDP.MKTP.KD",  # 1990–2025
        unit="2015-yil doimiy narxlarida, AQSh dollari",
    ),
    Concept(
        "yaim_osishi",
        "YaIMning real o‘sish sur’ati",
        ("YaIM o‘sishi", "yalpi ichki mahsulot o‘sishi", "iqtisodiy o‘sish", "iqtisodiyot o‘sishi"),
        ("GDP growth", "economic growth", "real GDP growth", "gross domestic product growth"),
        wb="NY.GDP.MKTP.KD.ZG",  # 1990–2025
        imf="NGDP_RPCH",
        unit="yillik, foiz",
        siat=1921,  # 1991–2025
        extra="real",
    ),
    Concept(
        "yaim_jon_boshiga",
        "Aholi jon boshiga YaIM",
        ("aholi jon boshiga YaIM", "jon boshiga YaIM", "aholi jon boshiga yalpi ichki mahsulot"),
        ("GDP per capita", "gross domestic product per capita", "per capita GDP"),
        wb="NY.GDP.PCAP.CD",  # 1990–2025
        imf="NGDPDPC",
        unit=_USD,
        siat=660,  # 2010–2025
        extra="nominal joriy narxlarda to‘g‘ri keladigan current us dollar",
    ),
    Concept(
        "yaim_jon_boshiga_osishi",
        "Aholi jon boshiga YaIM o‘sishi",
        ("aholi jon boshiga YaIM o‘sishi", "aholi jon boshiga yalpi ichki mahsulot o‘sishi"),
        ("GDP per capita growth",),
        wb="NY.GDP.PCAP.KD.ZG",  # 1990–2025
        unit="yillik, foiz",
        extra="real",
    ),
    Concept(
        "yahm",
        "Yalpi hududiy mahsulot (respublika bo‘yicha jami)",
        ("YHM", "YaHM", "yalpi hududiy mahsulot"),
        ("GRP", "gross regional product"),
        siat=1299,  # 2010–2025
        extra="yalpi ichki mahsulot nominal joriy narxlarda",
        note="Yalpi hududiy mahsulot bo‘yicha respublika jami qatori olindi (u YaIMga teng). Hududlar kesimi "
        "kerak bo‘lsa, SIAT 1299 ni «Ma’lumot tahlili» sahifasida import qiling.",
    ),
    Concept(
        "inflyatsiya",
        "Inflyatsiya (iste’mol narxlari)",
        (
            "inflyatsiya",
            "inflatsiya",
            "infilyatsiya",
            "iste’mol narxlari o‘sishi",
            "narxlar o‘sishi",
            "narx-navo o‘sishi",
        ),
        ("inflation", "consumer price inflation", "CPI inflation", "consumer price growth"),
        wb="FP.CPI.TOTL.ZG",  # 2011–2025
        imf="PCPIPCH",
        unit="yillik, foiz",
        extra="iste’mol narxlari indeksi INI CPI consumer price index",
    ),
    Concept(
        "istemol_narxlari_indeksi",
        "Iste’mol narxlari indeksi",
        ("iste’mol narxlari indeksi", "INI", "iste’mol narxlari"),
        ("consumer price index", "CPI", "consumer prices"),
        wb="FP.CPI.TOTL",  # 2010–2025
        unit="2010-yil = 100",
    ),
    Concept(
        "yaim_deflyatori",
        "YaIM deflyatori (yillik o‘zgarish)",
        ("YaIM deflyatori", "deflyator"),
        ("GDP deflator", "deflator"),
        wb="NY.GDP.DEFL.KD.ZG",  # 1990–2025
        unit="yillik, foiz",
        extra="inflyatsiya inflation",
    ),
    Concept(
        "ishsizlik",
        "Ishsizlik darajasi",
        ("ishsizlik", "ishsizlar"),
        ("unemployment",),
        wb="SL.UEM.TOTL.ZS",  # 1991–2025, ILO model estimate
        imf="LUR",
        unit="ishchi kuchiga nisbatan foiz (XMT modeli bahosi)",
        siat=1875,  # 2010–2025, official
        prefer_siat=True,
    ),
    Concept(
        "yoshlar_ishsizligi",
        "Yoshlar ishsizligi (15–24 yosh)",
        ("yoshlar ishsizligi", "yoshlar o‘rtasida ishsizlik", "yoshlar orasida ishsizlik"),
        ("youth unemployment",),
        wb="SL.UEM.1524.ZS",  # 1991–2025
        unit="15–24 yoshdagi ishchi kuchiga nisbatan foiz (XMT modeli bahosi)",
    ),
    Concept(
        "aholi_soni",
        "Aholi soni",
        ("aholi", "doimiy aholi"),
        ("population",),
        wb="SP.POP.TOTL",  # 1990–2025
        unit="kishi",
        siat=246,  # 2010–2026
    ),
    Concept(
        "aholi_osishi",
        "Aholi o‘sishi",
        ("aholi o‘sishi",),
        ("population growth",),
        wb="SP.POP.GROW",  # 1990–2025
        unit="yillik, foiz",
    ),
    Concept(
        "shahar_aholisi_ulushi",
        "Shahar aholisi ulushi (urbanizatsiya)",
        ("urbanizatsiya", "shahar aholisi ulushi"),
        ("urbanization", "urbanisation", "urban population", "urban population share"),
        wb="SP.URB.TOTL.IN.ZS",  # 1990–2025
        unit="jami aholiga nisbatan foiz",
        extra="jami share",
    ),
    Concept(
        "umr_davomiyligi",
        "Kutilayotgan umr davomiyligi",
        ("umr davomiyligi", "umr ko‘rish davomiyligi", "kutilayotgan umr davomiyligi"),
        ("life expectancy",),
        wb="SP.DYN.LE00.IN",  # 1990–2024
        unit="yil",
        extra="o‘rtacha tug‘ilishda at birth average",
    ),
    Concept(
        "eksport",
        "Tovar va xizmatlar eksporti",
        ("eksport", "eksport tovar xizmatlar"),
        ("export", "exports of goods and services"),
        wb="NE.EXP.GNFS.CD",  # 1997–2025
        unit=_USD,
        siat=1142,  # 2010–2025
        extra="current us dollar",
    ),
    Concept(
        "eksport_ulushi",
        "Eksportning YaIMdagi ulushi",
        ("eksportning YaIMdagi ulushi", "eksport ulushi"),
        ("exports share of GDP", "exports GDP", "export share"),
        wb="NE.EXP.GNFS.ZS",  # 1997–2025
        unit=_GDP,
    ),
    Concept(
        "eksport_osishi",
        "Eksportning real o‘sishi",
        ("eksport o‘sishi",),
        ("export growth",),
        wb="NE.EXP.GNFS.KD.ZG",  # 1996–2025
        unit="yillik, foiz",
    ),
    Concept(
        "import",
        "Tovar va xizmatlar importi",
        ("import", "import tovar xizmatlar"),
        ("import", "imports of goods and services"),
        wb="NE.IMP.GNFS.CD",  # 1997–2025
        unit=_USD,
        siat=1149,  # 2010–2025
        extra="current us dollar",
    ),
    Concept(
        "import_ulushi",
        "Importning YaIMdagi ulushi",
        ("importning YaIMdagi ulushi", "import ulushi"),
        ("imports share of GDP", "imports GDP", "import share"),
        wb="NE.IMP.GNFS.ZS",  # 1997–2025
        unit=_GDP,
    ),
    Concept(
        "import_osishi",
        "Importning real o‘sishi",
        ("import o‘sishi",),
        ("import growth",),
        wb="NE.IMP.GNFS.KD.ZG",  # 1996–2025
        unit="yillik, foiz",
    ),
    Concept(
        "savdo_ochiqligi",
        "Tashqi savdo aylanmasining YaIMdagi ulushi",
        ("savdo ochiqligi", "tashqi savdo ulushi", "tashqi savdoning YaIMdagi ulushi"),
        ("trade openness", "trade share of GDP", "trade GDP"),
        wb="NE.TRD.GNFS.ZS",  # 1997–2025
        unit=_GDP,
    ),
    Concept(
        "savdo_balansi",
        "Tashqi savdo balansi (tovar va xizmatlar)",
        ("savdo balansi", "tashqi savdo balansi", "tashqi savdo saldosi", "savdo saldosi"),
        ("trade balance", "external trade balance", "net exports"),
        wb="NE.RSB.GNFS.CD",  # 1997–2025
        unit=_USD,
    ),
    Concept(
        "investitsiya",
        "Asosiy kapitalga investitsiyalar",
        ("investitsiya", "investitsiyalar asosiy kapitalga", "sarmoya", "kapital qo‘yilmalar"),
        ("investment", "gross fixed capital formation", "fixed capital investment", "fixed asset investment"),
        wb="NE.GDI.FTOT.CD",  # 1992–2025
        unit=_USD,
        siat=1326,  # 2010–2025
        extra="o‘zlashtirilgan domestic current us dollar capital",
        note="Investitsiya sifatida asosiy kapitalga investitsiyalar olindi (xorijiy investitsiya alohida "
        "ko‘rsatkich: «to‘g‘ridan-to‘g‘ri xorijiy investitsiyalar»).",
    ),
    Concept(
        "investitsiya_ulushi",
        "Investitsiyalarning YaIMdagi ulushi",
        ("investitsiyalarning YaIMdagi ulushi", "investitsiya ulushi"),
        ("investment share of GDP", "investment GDP", "gross fixed capital formation GDP"),
        wb="NE.GDI.FTOT.ZS",  # 1992–2025
        unit=_GDP,
        siat=1340,  # 2000–2025
        extra="asosiy kapitalga o‘zlashtirilgan fixed share",
    ),
    Concept(
        "xorijiy_investitsiya",
        "To‘g‘ridan-to‘g‘ri xorijiy investitsiyalar (sof kirim)",
        (
            "to‘g‘ridan-to‘g‘ri xorijiy investitsiyalar",
            "xorijiy investitsiya",
            "chet el investitsiyalari",
            "TTXI",
            "to‘g‘ridan-to‘g‘ri chet el investitsiyalari",
        ),
        ("foreign direct investment", "FDI", "foreign investment"),
        wb="BX.KLT.DINV.CD.WD",  # 1992–2025
        unit="joriy AQSh dollari",
        extra="kirimi oqimi net inflow current us dollar",
    ),
    Concept(
        "xorijiy_investitsiya_ulushi",
        "To‘g‘ridan-to‘g‘ri xorijiy investitsiyalarning YaIMdagi ulushi",
        ("xorijiy investitsiyalarning YaIMdagi ulushi",),
        ("foreign direct investment GDP", "FDI share of GDP", "FDI GDP"),
        wb="BX.KLT.DINV.WD.GD.ZS",  # 1992–2025
        unit=_GDP,
        extra="to‘g‘ridan to‘g‘ri net inflow share",
    ),
    Concept(
        "pul_otkazmalari",
        "Shaxsiy pul o‘tkazmalari (kelib tushgan)",
        (
            "pul o‘tkazmalari",
            "migrantlar pul o‘tkazmalari",
            "mehnat migrantlari pul o‘tkazmalari",
            "remitans",
        ),
        ("remittance", "personal remittances", "migrant remittances"),
        wb="BX.TRF.PWKR.CD.DT",  # 2005–2025
        unit="joriy AQSh dollari",
        extra="xorijdan chet eldan kelgan kelib tushgan xalqaro shaxsiy received inflow worker",
    ),
    Concept(
        "pul_otkazmalari_ulushi",
        "Pul o‘tkazmalarining YaIMdagi ulushi",
        ("pul o‘tkazmalarining YaIMdagi ulushi",),
        ("remittances GDP", "remittances share of GDP"),
        wb="BX.TRF.PWKR.DT.GD.ZS",  # 2005–2025
        unit=_GDP,
        extra="migrantlar mehnat xorijdan kelgan personal received",
    ),
    Concept(
        "kambagallik",
        "Kambag‘allik darajasi (milliy chegara bo‘yicha)",
        ("kambag‘allik", "qashshoqlik", "kam ta’minlanganlik"),
        ("poverty", "poverty headcount", "poverty headcount ratio"),
        wb="SI.POV.NAHC",  # 2001–2025, 14 values
        unit="aholiga nisbatan foiz",
        siat=3495,  # 2021–2025
    ),
    Concept(
        "jini",
        "Jini koeffitsienti (daromadlar tengsizligi)",
        ("Jini", "Jini koeffitsienti", "Jini indeksi", "daromadlar tengsizligi", "tengsizlik"),
        ("Gini", "Gini index", "Gini coefficient", "income inequality"),
        wb="SI.POV.GINI",  # 1998–2025, 9 values
        unit="indeks, 0–100",
    ),
    Concept(
        "ish_haqi",
        "O‘rtacha oylik ish haqi",
        ("ish haqi", "oylik ish haqi", "maosh", "oylik maosh"),
        ("wage", "average wage", "salary", "average salary", "average monthly wage"),
        siat=500,  # 2017–2025
        extra="o‘rtacha oylik nominal hisoblangan average monthly nominal accrued",
        note="Ish haqi — nominal (inflyatsiya hisobga olinmagan).",
    ),
    Concept(
        "qishloq_xojaligi_ulushi",
        "Qishloq xo‘jaligining YaIMdagi ulushi",
        ("qishloq xo‘jaligi ulushi", "qishloq xo‘jaligining YaIMdagi ulushi", "agrar soha ulushi"),
        ("agriculture share of GDP", "agriculture value added GDP", "agriculture GDP", "agriculture share"),
        wb="NV.AGR.TOTL.ZS",  # 1990–2025
        unit=_GDP,
        extra="qo‘shilgan qiymat added",
    ),
    Concept(
        "qishloq_xojaligi",
        "Qishloq xo‘jaligi mahsuloti",
        ("qishloq xo‘jaligi", "qishloq xo‘jaligi mahsuloti", "qishloq xo‘jaligi ishlab chiqarishi"),
        ("agriculture", "agricultural production", "agricultural output", "agriculture value added"),
        wb="NV.AGR.TOTL.CD",  # 1990–2025, value added
        unit=f"qo‘shilgan qiymat, {_USD}",
        siat=1439,  # 2010–2025, output
        extra="qo‘shilgan qiymat",
    ),
    Concept(
        "sanoat_ulushi",
        "Sanoatning YaIMdagi ulushi (qurilish bilan)",
        ("sanoat ulushi", "sanoatning YaIMdagi ulushi"),
        ("industry share of GDP", "industry value added GDP", "industry GDP", "industry share"),
        wb="NV.IND.TOTL.ZS",  # 1990–2025
        unit=_GDP,
        extra="qo‘shilgan qiymat added",
    ),
    Concept(
        "sanoat",
        "Sanoat mahsuloti",
        ("sanoat", "sanoat mahsuloti", "sanoat ishlab chiqarishi", "sanoat mahsulotlari ishlab chiqarish"),
        ("industry", "industrial production", "industrial output", "industry value added"),
        wb="NV.IND.TOTL.CD",  # 1990–2025, value added
        unit=f"qo‘shilgan qiymat, {_USD}",
        siat=552,  # 2010–2025, output
        extra="qo‘shilgan qiymat",
    ),
    Concept(
        "qayta_ishlash_ulushi",
        "Qayta ishlash sanoatining YaIMdagi ulushi",
        ("qayta ishlash sanoati ulushi", "qayta ishlash sanoatining YaIMdagi ulushi"),
        ("manufacturing share of GDP", "manufacturing GDP", "manufacturing value added GDP"),
        wb="NV.IND.MANF.ZS",  # 2010–2025
        unit=_GDP,
        extra="share",
    ),
    Concept(
        "xizmatlar_ulushi",
        "Xizmatlar sohasining YaIMdagi ulushi",
        (
            "xizmatlar ulushi",
            "xizmatlar sohasi ulushi",
            "xizmat ko‘rsatish sohasi ulushi",
            "xizmatlarning YaIMdagi ulushi",
        ),
        ("services share of GDP", "services value added GDP", "services GDP", "services share"),
        wb="NV.SRV.TOTL.ZS",  # 1990–2025
        unit=_GDP,
        extra="sohasi ko‘rsatish YaIM sector",
    ),
    Concept(
        "davlat_qarzi",
        "Davlat qarzi (umumiy davlat sektori yalpi qarzi)",
        ("davlat qarzi", "davlat qarzdorligi", "davlat qarzi YaIMga nisbatan"),
        ("government debt", "public debt", "government gross debt", "sovereign debt"),
        imf="GGXWDG_NGDP",  # UZB 1997–2025; the World Bank has no value for UZB, SIAT no such indicator
        unit=_GDP,
        extra="YaIM ulushi umumiy sektori yalpi general central gross GDP ratio share stock state",
    ),
    Concept(
        "tashqi_qarz",
        "Tashqi qarz (jami)",
        ("tashqi qarz",),
        ("external debt",),
        wb="DT.DOD.DECT.CD",  # 1992–2025
        unit="joriy AQSh dollari",
        extra="stock",
    ),
    Concept(
        "valyuta_kursi",
        "Rasmiy valyuta kursi (yillik o‘rtacha)",
        ("valyuta kursi", "dollar kursi", "so‘m kursi", "almashuv kursi", "ayirboshlash kursi"),
        ("exchange rate", "official exchange rate"),
        wb="PA.NUS.FCRF",  # 1995–2025, 19 values
        unit="1 AQSh dollari uchun milliy valyuta",
        extra="rasmiy valyuta dollar so‘m AQSh us average",
    ),
    Concept(
        "oltin_valyuta_zaxirasi",
        "Xalqaro zaxiralar (oltin bilan)",
        ("oltin-valyuta zaxiralari", "xalqaro zaxiralar", "valyuta zaxiralari"),
        ("foreign reserves", "international reserves", "foreign exchange reserves", "gold reserves"),
        wb="FI.RES.TOTL.CD",  # 1999–2025, 14 values
        unit="joriy AQSh dollari",
    ),
    Concept(
        "pul_massasi_ulushi",
        "Keng pul massasi (YaIMga nisbatan)",
        ("pul massasi", "keng pul massasi", "pul massasining YaIMdagi ulushi"),
        ("broad money", "money supply", "broad money GDP"),
        wb="FM.LBL.BMNY.GD.ZS",  # 2013–2025
        unit=_GDP,
    ),
    Concept(
        "xususiy_kredit_ulushi",
        "Xususiy sektorga ichki kredit (YaIMga nisbatan)",
        ("xususiy sektorga kredit", "xususiy sektorga berilgan kreditlar", "xususiy sektor kreditlari"),
        ("domestic credit to private sector", "private sector credit"),
        wb="FS.AST.PRVT.GD.ZS",  # 2013–2025
        unit=_GDP,
        extra="ichki bank YaIM ulushi gdp",
    ),
    Concept(
        "kredit_stavkasi",
        "Kredit foiz stavkasi",
        ("kredit stavkasi", "kredit foiz stavkasi", "bank krediti foiz stavkasi"),
        ("lending rate", "lending interest rate"),
        wb="FR.INR.LEND",  # 2013–2024
        unit="foiz",
        extra="o‘rtacha",
    ),
    Concept(
        "joriy_hisob_ulushi",
        "To‘lov balansining joriy hisobi (YaIMga nisbatan)",
        ("joriy operatsiyalar hisobi", "to‘lov balansi joriy hisobi", "joriy hisob balansi"),
        ("current account balance", "current account"),
        wb="BN.CAB.XOKA.GD.ZS",  # 2005–2025
        unit=_GDP,
        extra="YaIM ulushi to‘lov balansi gdp",
    ),
    Concept(
        "talim_xarajatlari_ulushi",
        "Davlatning ta’lim xarajatlari (YaIMga nisbatan)",
        ("ta’lim xarajatlari", "ta’limga xarajatlar", "davlat ta’lim xarajatlari"),
        ("education expenditure", "education spending", "government expenditure on education"),
        wb="SE.XPD.TOTL.GD.ZS",  # 2013–2025
        unit=_GDP,
        extra="YaIM ulushi davlat budjeti gdp government public",
    ),
    Concept(
        "sogliqni_saqlash_xarajatlari_ulushi",
        "Sog‘liqni saqlash xarajatlari (YaIMga nisbatan)",
        ("sog‘liqni saqlash xarajatlari", "sog‘liqni saqlashga xarajatlar"),
        ("health expenditure", "health spending", "healthcare expenditure"),
        wb="SH.XPD.CHEX.GD.ZS",  # 2000–2023
        unit=_GDP,
        extra="YaIM ulushi joriy gdp current",
    ),
    Concept(
        "soliq_ulushi",
        "Soliq tushumlari (YaIMga nisbatan)",
        ("soliq tushumlari", "soliq yuki", "soliq tushumlarining YaIMdagi ulushi"),
        ("tax revenue", "tax burden", "tax revenue GDP"),
        wb="GC.TAX.TOTL.GD.ZS",  # 2011–2023
        unit=_GDP,
    ),
    Concept(
        "jamgarma_ulushi",
        "Yalpi jamg‘arma (YaIMga nisbatan)",
        ("jamg‘arma", "jamg‘armalar", "yalpi jamg‘arma"),
        ("savings", "gross savings", "national savings"),
        wb="NY.GNS.ICTR.ZS",  # 2005–2025
        unit=_GDP,
        extra="YaIM ulushi gdp",
    ),
)


@cache
def _phrases(c: Concept) -> tuple[tuple[frozenset[str], ...], tuple[frozenset[str], ...], frozenset[str]]:
    # `extra` mixes Uzbek and English words, so both stemmers are applied to it.
    extra = tokens(c.extra) | tokens(c.extra, en=True)
    return tuple(tokens(p) for p in c.uz), tuple(tokens(p, en=True) for p in c.en), extra


def _covers(c: Concept, words: frozenset[str], en: bool) -> tuple[bool, bool]:
    """(a phrase of the concept occurs in the term, every word of the term is explained by the concept)."""
    uz, eng, extra = _phrases(c)
    found = [p for p in (eng if en else uz) if p and p <= words]
    if not found:
        return False, False
    return True, words <= frozenset().union(*found) | extra


def _exact(text: str, en: bool) -> Concept | None:
    words = tokens(text, en)
    if not words:
        return None
    hits = [c for c in CONCEPTS if _covers(c, words, en)[1]]
    # «yalpi ichki mahsulot» is explained by GDP and, through `extra`, by others: the longest own phrase wins.
    return max(hits, key=lambda c: max(len(p) for p in _phrases(c)[en] if p <= words), default=None)


def match_concept(name: str, english: list[str] | None = None) -> tuple[Concept | None, bool]:
    """(concept, matched through English). The Uzbek name decides; an English synonym helps only when it does
    not broaden the term: {name: «paxta eksporti», synonyms: [cotton exports, exports]} is not "exports"."""
    english = english or []
    hit = _exact(name, en=False) or _exact(name, en=True)
    if hit:
        return hit, False
    for text in english:
        c = _exact(text, en=True)
        if c is None:
            continue
        narrower = [(name, False)] + [(e, True) for e in english]
        if any(_covers(c, tokens(t, en), en) == (True, False) for t, en in narrower):
            continue
        return c, True
    return None, False


def level_concept(name: str) -> Concept | None:
    """For «... o‘sishi» without a growth series of its own: the indicator whose growth is meant."""
    words = _WORD.findall(norm(name))
    if "osish" not in {stem(w) for w in words}:
        return None
    return match_concept(" ".join(w for w in words if stem(w) != "osish"))[0]


_VERB = re.compile(r"(?:yapti|di|(?:yapti|di|n|r|q)mi)$")  # kamaytiryaptimi, oshdi, bormi: not possessive


def _possessed(word: str) -> bool:
    """«eksporti», «narxlarini»: the word belongs to the noun before it (paxta eksporti)."""
    case = next((s for s in _CASES if word.endswith(s) and len(word) - len(s) >= 4), "")
    word = word[: len(word) - len(case)]
    return len(word) > 3 and word.endswith("i") and not _VERB.search(word)


def concepts_in(question: str) -> list[tuple[str, Concept]]:
    """Curated indicators named in the question itself, in order. A small model sometimes leaves one out.
    A phrase that is part of a longer name is skipped: «eksport» in «paxta eksporti» or «eksport narxlari»."""
    words = _WORD.findall(norm(question))
    out: list[tuple[str, Concept]] = []
    i = 0
    while i < len(words):
        for n in range(min(7, len(words) - i), 0, -1):
            phrase = " ".join(words[i : i + n])
            # A window starts and ends with a word of the name itself: neutral words are not part of it.
            if not (tokens(words[i]) and tokens(words[i + n - 1])) or not (c := match_concept(phrase)[0]):
                continue
            before = words[i - 1] if i else ""
            after = words[i + n] if i + n < len(words) else ""
            narrowed = _possessed(words[i + n - 1]) and tokens(before)
            narrows = after and _possessed(after) and tokens(after)
            if not narrowed and not narrows and all(c is not x for _, x in out):
                out.append((phrase, c))
            i += n - 1
            break
        i += 1
    return out


def near_concepts(name: str, english: list[str] | None = None) -> list[str]:
    """Labels of curated indicators that share a phrase with the term (hints only)."""
    out = []
    for c in CONCEPTS:
        if _covers(c, tokens(name), False)[0] or any(
            _covers(c, tokens(e, True), True)[0] for e in english or []
        ):
            out.append(c.label)
    return out


# --- SIAT catalogue -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Scored:
    entry: CatalogEntry
    score: float  # 0–1


# Words that only make a SIAT name more formal: «Tug‘ilish koeffitsienti» is the answer to «tug‘ilish».
# Any other extra word narrows or changes the indicator («Erta nikohlar soni», «Avtomobil dvigatellari ...»).
_FORMAL_UZ = tokens("koeffitsienti o‘rtacha doimiy ishlari tuzilgan hisoblangan")
_FORMAL_EN = tokens("average coefficient crude general works", en=True)


def _score(
    term: frozenset[str], name: frozenset[str], formal: frozenset[str], idf: dict[str, float]
) -> float:
    common = term & name
    if not common:
        return 0.0
    # Rare words weigh more: for «paxta eksporti» a name with «paxta» is closer than any other export.
    recall = sum(idf.get(w, _MAX_IDF) for w in common) / sum(idf.get(w, _MAX_IDF) for w in term)
    precision = len(common) / len(name)
    if common == term and name - term <= formal:
        return 0.9 + 0.1 * precision
    return min(0.6 * recall + 0.1 * precision, 0.7)


_MAX_IDF = 9.0


def _idf(names: list[frozenset[str]]) -> dict[str, float]:
    counts = Counter(w for n in names for w in n)
    return {w: min(math.log(len(names) / c) + 0.1, _MAX_IDF) for w, c in counts.items()}


def score_catalog(
    entries: list[CatalogEntry], name: str, english: list[str] | None = None, limit: int = 8
) -> list[Scored]:
    """Annual SIAT indicators by similarity to the term, best first. English names count only when the Uzbek
    name does not contradict them (shares no word, or is contained in the indicator's Uzbek name)."""
    annual = [e for e in entries if e.frequency == "A"]
    uz, first_en = tokens(name), tokens(english[0], en=True) if english else frozenset()
    names_uz = [tokens(e.name) for e in annual]
    names_en = [tokens(e.name_en, en=True) for e in annual] if first_en else []
    idf_uz, idf_en = _idf(names_uz), _idf(names_en)
    out: list[Scored] = []
    for i, e in enumerate(annual):
        s = _score(uz, names_uz[i], _FORMAL_UZ, idf_uz) if uz else 0.0
        if s < THRESHOLD and first_en and not (uz & names_uz[i] and uz - names_uz[i]):
            s = max(s, 0.98 * _score(first_en, names_en[i], _FORMAL_EN, idf_en))
        if s >= HINT:
            out.append(Scored(e, s))
    # The portal publishes some indicators twice under one name; the most recently updated copy wins.
    out.sort(key=lambda x: len(x.entry.name))
    out.sort(key=lambda x: x.entry.updated_at or "", reverse=True)
    out.sort(key=lambda x: round(x.score, 3), reverse=True)
    return out[:limit]


def column_name(text: str, taken: set[str]) -> str:
    """Readable ASCII column name from an indicator name: «Qurilish ishlari hajmi (yillik)» ->
    qurilish_ishlari_hajmi."""
    words = re.findall(r"\b[a-z0-9]{2,}\b", norm(re.sub(r"\([^)]*\)", " ", text)))
    base = "korsatkich"
    for n in range(min(len(words), 6), 0, -1):
        if len(joined := "_".join(words[:n])) <= 48:
            base = joined
            break
    out, i = base, 2
    while out in taken:
        out, i = f"{base}_{i}", i + 1
    return out


# --- years ----------------------------------------------------------------------------------------------

_NUMBER_WORDS = {
    "uch": 3, "tort": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "toqqiz": 9, "on": 10,
    "on besh": 15, "yigirma": 20, "yigirma besh": 25, "ottiz": 30,
}  # fmt: skip
_N = r"(\d{1,2}|" + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True)) + r")"
# The question is compared after norm(), which writes Cyrillic look-alikes as Latin, so the words are too.
_CYR_LAST = "|".join(norm(w) for w in ("последние", "последних", "за", "охирги", "сўнгги"))
_CYR_YEAR = "|".join(norm(w) for w in ("лет", "год", "йил"))
_LAST = re.compile(
    rf"\b(?:oxirgi|songgi|keyingi|otgan|last|past|recent|{_CYR_LAST})\s+{_N}[\s-]*(?:yil|year|{_CYR_YEAR})"
)
_SPAN = re.compile(rf"\b{_N}[\s-]*(?:yil\s+(?:ichida|davomida|mobaynida)|yillik\s+(?:davr|dinamika))")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_FROM = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[\s-]*(?:yil(?:lar)?)?(?:dan|[\s-]*(?:beri|buyon|keyin|boshlab))|since\s+(\d{4})"
    rf"|\b{norm('с')}\s+(\d{{4}})|(?<!\d)((?:19|20)\d{{2}})[\s-]*{norm('йилдан')}"
)
_TO = re.compile(r"(?<!\d)((?:19|20)\d{2})[\s-]*(?:yil(?:lar)?)?gacha")
DEFAULT_FROM = 2000


def years_from_question(question: str, last: int) -> tuple[int | None, int | None]:
    """Period written in the question, computed by code («oxirgi 15 yil» -> 15 years up to `last`, the last
    complete year). Years after `last` (a forecast horizon) are not a data period."""
    q = norm(question)
    if m := _LAST.search(q) or _SPAN.search(q):
        n = int(m.group(1)) if m.group(1).isdigit() else _NUMBER_WORDS[m.group(1)]
        return (last - n + 1, last) if n else (None, None)
    years = sorted({int(y) for y in _YEAR.findall(q) if int(y) <= last})
    if len(years) >= 2:
        return years[0], years[-1]
    if not years:
        return None, None
    start, end = _FROM.search(q), _TO.search(q)
    if start and int(next(filter(None, start.groups()))) == years[0]:
        return (years[0], None) if years[0] < last else (None, None)
    if end and int(end.group(1)) == years[0]:
        return None, years[0]
    return min(DEFAULT_FROM, years[0]), None  # one year named: a series that contains it


# --- countries ------------------------------------------------------------------------------------------

# ISO3 -> (Uzbek name, beginnings of its names in Uzbek, Russian and English as they are written in questions)
COUNTRIES: dict[str, tuple[str, str]] = {
    "UZB": ("O‘zbekiston", "o‘zbekiston узбекистан ўзбекистон uzbekistan"),
    "KAZ": ("Qozog‘iston", "qozog‘iston qozoqiston казахстан қозоғистон kazakhstan"),
    "KGZ": ("Qirg‘iziston", "qirg‘iziston киргиз кыргыз қирғизистон kyrgyz"),
    "TJK": ("Tojikiston", "tojikiston таджикистан тожикистон tajikistan"),
    "TKM": ("Turkmaniston", "turkmaniston туркмен turkmenistan"),
    "AFG": ("Afg‘oniston", "afg‘oniston афганистан afghanistan"),
    "AZE": ("Ozarbayjon", "ozarbayjon азербайджан озарбайжон azerbaijan"),
    "GEO": ("Gruziya", "gruziya грузи georgia"),
    "ARM": ("Armaniston", "armaniston армени armenia"),
    "RUS": ("Rossiya", "rossiya росси russia"),
    "BLR": ("Belarus", "belarus беларус belorus"),
    "UKR": ("Ukraina", "ukraina украин ukraine"),
    "TUR": ("Turkiya", "turkiya турция турции туркия turkey"),
    "CHN": ("Xitoy", "xitoy китай китае китая хитой china"),
    "IND": ("Hindiston", "hindiston инди ҳиндистон india"),
    "PAK": ("Pokiston", "pokiston пакистан pakistan"),
    "IRN": ("Eron", "eronda eronning eronni иран iran"),
    "KOR": ("Koreya", "koreya коре korea"),
    "JPN": ("Yaponiya", "yaponiya япони japan"),
    "VNM": ("Vyetnam", "vyetnam vetnam вьетнам vietnam"),
    "MYS": ("Malayziya", "malayziya малайзи malaysia"),
    "IDN": ("Indoneziya", "indoneziya индонези indonesia"),
    "DEU": ("Germaniya", "germaniya германи germany"),
    "POL": ("Polsha", "polsha польш poland"),
    "FRA": ("Fransiya", "fransiya франци france"),
    "EGY": ("Misr", "misrda misrning misrni египет egypt"),
}
MAX_COUNTRIES = 4
_COMPARE = re.compile(
    r"solishtir|taqqosla|qiyosla|\bqiyosiy|\bfarq|compar|versus|\bvs\b|"
    + "|".join(norm(w) for w in ("сравн", "солиштир", "таққосла"))
)
_JOINED = {",", "va", "hamda", "and", norm("и"), norm("ва")}


def _country_of(word: str) -> str | None:
    for iso, (_, names) in COUNTRIES.items():
        if any(word.startswith(norm(n)) for n in names.split()):
            return iso
    return None


def countries_to_compare(question: str) -> list[str]:
    """Countries the question sets side by side: «Qozog‘iston YaIMi bilan O‘zbekistonnikini solishtir»,
    «O‘zbekiston va Qozog‘istonda inflyatsiya». Two names alone are not enough: «Rossiyadan O‘zbekistonga pul
    o‘tkazmalari» is a flow, one series of one country. Empty when nothing is compared."""
    text = norm(question)
    at = [(m, iso) for m in _WORD.finditer(text) if (iso := _country_of(m.group()))]
    found = list(dict.fromkeys(iso for _, iso in at))
    if not found:
        return []
    if _COMPARE.search(text):
        found = found if len(found) > 1 else list(dict.fromkeys([*found, "UZB"]))
        return found[:MAX_COUNTRIES] if len(found) > 1 else []
    if len(found) < 2:
        return []
    flow = any(re.search(r"(?:ga|dan|gacha)$", m.group()) for m, _ in at)
    side_by_side = all(
        text[a.end() : b.start()].strip() in _JOINED for (a, _), (b, _) in zip(at, at[1:], strict=False)
    )
    return found[:MAX_COUNTRIES] if side_by_side and not flow else []


_REGIONS = (
    "andijon buxoro fargona jizzax xorazm namangan navoiy qashqadaryo qoraqalpog samarqand sirdaryo "
    "surxondaryo toshkent viloyat hudud tuman"
).split()


def mentions_region(question: str) -> bool:
    return any(w.startswith(r) for w in _WORD.findall(norm(question)) for r in _REGIONS)
