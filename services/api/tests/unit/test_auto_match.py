"""Question -> terms -> official indicator, the deterministic part (ADR-029). The SIAT catalogue is a trimmed
real one (tests/fixtures/datasources/auto); the full catalogue is checked by the live test."""

import json
from pathlib import Path

import pytest

from app.datasources.auto import MAX_TERMS, parse_terms
from app.datasources.auto_match import (
    CONCEPTS,
    THRESHOLD,
    column_name,
    concepts_in,
    countries_to_compare,
    level_concept,
    match_concept,
    mentions_region,
    score_catalog,
    years_from_question,
)
from app.datasources.siat import parse_catalog
from app.datasources.worldbank import CODE_RE

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "auto"
CATALOG = parse_catalog(json.loads((FIX / "siat_catalog.json").read_text()))


@pytest.mark.parametrize(
    ("term", "column"),
    [
        ("inflyatsiyaning", "inflyatsiya"),
        ("inflyatsiya darajasi", "inflyatsiya"),
        ("Inflatsiyani", "inflyatsiya"),
        ("iste'mol narxlarining o'sishi", "inflyatsiya"),
        ("iste’mol narxlari indeksi", "istemol_narxlari_indeksi"),
        ("eksporti", "eksport"),
        ("Eksport hajmiga", "eksport"),
        ("tovar va xizmatlar eksporti", "eksport"),
        ("importning", "import"),
        ("YaIMga", "yaim"),
        ("YAIM", "yaim"),
        ("YaIMning hajmi", "yaim"),
        ("yalpi ichki mahsulot", "yaim"),
        ("YHM", "yahm"),
        ("YaHMning", "yahm"),
        ("yalpi hududiy mahsuloti", "yahm"),
        ("YaIM o‘sishi", "yaim_osishi"),
        ("YaIM o'sish sur'ati", "yaim_osishi"),
        ("iqtisodiy oʻsish", "yaim_osishi"),
        ("aholi jon boshiga YaIM", "yaim_jon_boshiga"),
        ("Aholi jon boshiga to‘g‘ri keladigan yalpi ichki mahsulot", "yaim_jon_boshiga"),
        ("ishsizlik darajasini", "ishsizlik"),
        ("yoshlar o‘rtasidagi ishsizlik", "yoshlar_ishsizligi"),
        ("aholisining soni", "aholi_soni"),
        ("investitsiyalarning", "investitsiya"),
        ("asosiy kapitalga investitsiyalar", "investitsiya"),
        ("investitsiyalarning YaIMdagi ulushi", "investitsiya_ulushi"),
        ("xorijiy investitsiyalar oqimi", "xorijiy_investitsiya"),
        ("to'g'ridan-to'g'ri xorijiy investitsiyalar", "xorijiy_investitsiya"),
        ("pul o‘tkazmalari", "pul_otkazmalari"),
        ("mehnat migrantlarining pul o'tkazmalari", "pul_otkazmalari"),
        ("kambag'allikning darajasi", "kambagallik"),
        ("o‘rtacha oylik ish haqi", "ish_haqi"),
        ("maoshlar", "ish_haqi"),
        ("qishloq xo‘jaligining YaIMdagi ulushi", "qishloq_xojaligi_ulushi"),
        ("sanoat ulushining", "sanoat_ulushi"),
        ("xizmatlar sohasining YaIMdagi ulushi", "xizmatlar_ulushi"),
        ("tashqi qarzning", "tashqi_qarz"),
        ("dollar kursiga", "valyuta_kursi"),
        ("GDP", "yaim"),
        ("Dollar kursiga bog'liqlik", "valyuta_kursi"),
    ],
)
def test_uzbek_phrasings_find_the_curated_indicator(term, column):
    concept, through_english = match_concept(term)
    assert concept is not None and concept.column == column
    assert through_english is False


@pytest.mark.parametrize(
    "term",
    [
        "paxta eksporti",  # not all exports
        "eksport narxlari",
        "gaz importi",
        "inflyatsiya kutilmalari",
        "ishsizlik nafaqasi",
        "ayollar ishsizligi",
        "real ish haqi",
        "oltin narxi",
        "baxt indeksi",
        "aholi daromadlari",
        "sanoat korxonalari",
        "YaIM prognozi",
        "yil",
        "",
    ],
)
def test_a_term_with_an_unexplained_word_is_not_a_curated_indicator(term):
    assert match_concept(term) == (None, False)


def test_english_helps_but_never_broadens_the_uzbek_term():
    concept, through_english = match_concept("chet eldan yuborilgan pullar", ["remittances"])
    assert concept.column == "pul_otkazmalari" and through_english is True
    assert match_concept("paxta eksporti", ["cotton exports", "exports"])[0] is None
    assert match_concept("paxta", ["cotton exports", "exports"])[0] is None
    assert match_concept("YaIM", ["GDP growth"])[0].column == "yaim"  # the Uzbek name decides


@pytest.mark.parametrize(
    ("question", "columns"),
    [
        ("Qozog‘istonda ishsizlik iqtisodiy o‘sishga qanday ta’sir qiladi?", ["ishsizlik", "yaim_osishi"]),
        ("Migrantlar yuborgan pullar kambag‘allikni kamaytiryaptimi?", ["kambagallik"]),
        ("Investitsiya va YaIM o‘rtasida bog‘liqlik bormi?", ["investitsiya", "yaim"]),
        ("O‘zbekiston eksporti va importi qanday?", ["eksport", "import"]),
        ("Aholi jon boshiga YaIM qancha?", ["yaim_jon_boshiga"]),
        # part of a longer name, so not the general indicator
        ("Paxta eksporti qanday o‘zgardi?", []),
        ("Eksport narxlari qanday o‘zgardi?", []),
        ("Ishsizlik nafaqasi kimga beriladi?", []),
        ("Aholi daromadlari qancha?", []),
        ("Bugun ob-havo qanday?", []),
    ],
)
def test_indicators_named_in_the_question(question, columns):
    assert [c.column for _, c in concepts_in(question)] == columns


def test_growth_without_a_series_of_its_own_points_to_the_level():
    assert level_concept("O'rtacha ish haqi o'sishi").column == "ish_haqi"
    assert level_concept("ish haqi") is None and level_concept("paxta eksporti o‘sishi") is None


def test_curated_table_is_consistent():
    columns = [c.column for c in CONCEPTS]
    assert len(columns) == len(set(columns))
    codes = [c.wb for c in CONCEPTS if c.wb]
    assert len(codes) == len(set(codes)) and all(CODE_RE.match(c) for c in codes)
    for c in CONCEPTS:
        assert c.wb or c.siat or c.imf
        assert not c.wb or c.unit
        assert c.column.isascii() and c.column.isidentifier()
        for phrase in c.uz:
            assert match_concept(phrase)[0] is c, phrase
        for phrase in c.en:
            assert match_concept("—", [phrase])[0] is c, phrase


@pytest.mark.parametrize(
    ("term", "siat_id"),
    [
        ("qurilish ishlari hajmi", 2402),
        ("tug'ilish", 241),
        ("o‘lim darajasi", 229),
        ("tuzilgan nikohlar soni", 2439),
        ("talabalar soni", 2447),
        ("ayollar ishsizligi", 2817),
        ("elektr energiyasini ishlab chiqarish", 440),
        ("xizmatlar eksporti", 1146),
    ],
)
def test_other_terms_are_found_in_the_siat_catalogue(term, siat_id):
    best = score_catalog(CATALOG, term)[0]
    assert best.entry.id == siat_id and best.score >= THRESHOLD


@pytest.mark.parametrize(
    "term",
    [
        "paxta eksporti",
        "avtomobil ishlab chiqarish",
        "turizm",
        "neft qazib olish",
        "bitkoin",
        "sanoat robotlari",
    ],
)
def test_catalogue_matches_below_the_threshold_are_only_hints(term):
    assert all(s.score < THRESHOLD for s in score_catalog(CATALOG, term))


def test_hints_prefer_the_rare_word():
    names = [s.entry.name for s in score_catalog(CATALOG, "neft qazib olish")]
    assert names[0] == "Neft qazib chiqarish hajmi"


def test_catalogue_english_name_does_not_broaden_the_term():
    assert score_catalog(CATALOG, "binolar barpo etish", ["construction works"])[0].score >= THRESHOLD
    assert all(s.score < THRESHOLD for s in score_catalog(CATALOG, "paxta eksporti", ["export"]))


def test_column_name():
    taken = {"qurilish_ishlari_hajmi"}
    assert column_name("Qurilish ishlari hajmi (yillik)", set()) == "qurilish_ishlari_hajmi"
    assert column_name("Qurilish ishlari hajmi (yillik)", taken) == "qurilish_ishlari_hajmi_2"
    assert column_name("O‘lim koeffitsienti (jami)", set()) == "olim_koeffitsienti"
    assert column_name("Объём", set()) == "korsatkich"


@pytest.mark.parametrize(
    ("question", "years"),
    [
        ("Inflyatsiya oxirgi 15 yilda qanday o‘zgargan?", (2011, 2025)),
        ("So‘nggi o‘n yilda eksport", (2016, 2025)),
        ("so'nggi o'n besh yillik YaIM", (2011, 2025)),
        ("eksport 5 yil ichida", (2021, 2025)),
        ("2010–2020 yillarda ishsizlik", (2010, 2020)),
        ("2015-yildan beri import", (2015, None)),
        ("2015 yildan boshlab import", (2015, None)),
        ("2018-yilgacha import", (None, 2018)),
        ("2017 yilda inflyatsiya qancha edi?", (2000, None)),
        ("1995 yilda aholi qancha edi?", (1995, None)),
        ("YaIM 2030-yilda qancha bo‘ladi?", (None, None)),
        ("Inflyatsiya qanday o‘zgargan?", (None, None)),
    ],
)
def test_years_come_from_the_question(question, years):
    assert years_from_question(question, 2025) == years


def test_mentions_region():
    assert mentions_region("Andijonda ishsizlik") and mentions_region("Farg‘ona viloyati eksporti")
    assert not mentions_region("O‘zbekistonda ishsizlik")


# --- parse_terms ----------------------------------------------------------------------------------------

GOOD = '{"indicators": [{"name": "inflyatsiya", "synonyms_en": ["inflation"]}], "country": "UZB"}'


@pytest.mark.parametrize(
    "raw", [GOOD, f"```json\n{GOOD}\n```", f"Mana javob: {GOOD} Umid qilamanki, foydali."]
)
def test_parse_terms_accepts_wrapped_json(raw):
    t = parse_terms(raw)
    assert [i.name for i in t.indicators] == ["inflyatsiya"] and t.country == "UZB"
    assert t.indicators[0].synonyms_en == ["inflation"]
    assert parse_terms(json.loads(GOOD)) == t


def test_parse_terms_tolerates_small_model_shapes():
    t = parse_terms(
        {
            "indicators": [
                "YaIM",
                {"name_uz": "eksport", "name_en": "exports", "synonyms_en": "export volume", "code": "X.Y"},
                {"name": None},
                {"name": "123"},
                42,
            ],
            "country": "uz",
            "year_from": "2010",
            "year_to": "hozir",
        }
    )
    assert [i.name for i in t.indicators] == ["YaIM", "eksport"]
    assert t.indicators[1].synonyms_en == ["exports", "export volume"]
    assert (t.country, t.year_from, t.year_to) == ("UZB", 2010, None)


def test_parse_terms_keeps_three_and_names_the_rest():
    t = parse_terms({"indicators": ["YaIM", "eksport", "import", "ishsizlik", "aholi"]})
    assert len(t.indicators) == MAX_TERMS and t.dropped == ["ishsizlik", "aholi"]


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "Kechirasiz, bilmayman.",
        '{"indicators": [{"name": "infl',
        '{"indicators": [}',
        "[]",
        "{}",
        '{"indicators": []}',
        '{"indicators": "inflyatsiya"}',
        '{"indicators": [{"name": ""}]}',
        '{"indicators": ["YaIM"], "country": "Atlantida"}',  # never silently replaced by UZB
    ],
)
def test_parse_terms_rejects_broken_output(raw):
    with pytest.raises(ValueError):
        parse_terms(raw)


@pytest.mark.parametrize("raw", [None, 5, [], "null"])
def test_parse_terms_rejects_other_types(raw):
    with pytest.raises(ValueError):
        parse_terms(raw)


def test_a_ratio_the_question_asks_for_is_kept():
    from app.datasources.auto import Term, Terms, _add_missing

    t = Terms(indicators=[Term(name="investitsiyaning YaIMdagi ulushi")])
    notes: list[str] = []
    _add_missing(t, "Investitsiyaning YaIMdagi ulushi qanday o‘zgargan?", notes)
    assert [x.name for x in t.indicators] == ["investitsiyaning YaIMdagi ulushi"] and notes == []


@pytest.mark.parametrize(
    ("question", "countries"),
    [
        ("Qozog'iston YaIMi bilan O'zbekistonnikini solishtir", ["KAZ", "UZB"]),
        ("Inflyatsiyani Qozog‘iston bilan taqqosla", ["KAZ", "UZB"]),  # with what: Uzbekistan
        ("O‘zbekiston va Qozog‘istonda inflyatsiya qanday o‘zgargan?", ["UZB", "KAZ"]),
        ("O‘zbekiston, Qozog‘iston va Qirg‘iziston davlat qarzi", ["UZB", "KAZ", "KGZ"]),
        ("Сравни инфляцию в Узбекистане и Казахстане", ["UZB", "KAZ"]),
        ("Compare GDP of Uzbekistan and Turkey", ["UZB", "TUR"]),
        # a flow between two countries is one series of one country, not a comparison
        ("Rossiyadan O‘zbekistonga pul o‘tkazmalari", []),
        ("O‘zbekistonning Xitoy bilan savdosi qanday o‘zgargan?", []),
        ("Qozog‘istonda inflyatsiya", []),
        ("Eksport va importni solishtir", []),
        ("O‘zbekistonda eksport va importni taqqosla", []),
    ],
)
def test_countries_to_compare(question, countries):
    assert countries_to_compare(question) == countries


@pytest.mark.parametrize(
    ("question", "period"),
    [
        ("Как изменился ВВП Узбекистана с 2010 года?", (2010, None)),
        ("инфляция за последние 10 лет", (2016, 2025)),
        ("охирги 10 йилда инфляция", (2016, 2025)),
        ("2012 йилдан бери ишсизлик", (2012, None)),
    ],
)
def test_cyrillic_periods(question, period):
    assert years_from_question(question, 2025) == period


def test_government_debt_is_not_external_debt_or_gdp():
    for name in ("davlat qarzi", "davlat qarzi YaIMga nisbati", "davlat qarzining YaIMdagi ulushi"):
        assert match_concept(name)[0].column == "davlat_qarzi"
    assert match_concept("tashqi qarz")[0].column == "tashqi_qarz"
