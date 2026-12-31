from app.chat.glossary import MOST, TERMS, glossary


def test_only_terms_of_the_texts_most_frequent_first():
    texts = [
        "The effect of corruption on foreign direct investment",
        "Corruption, personal remittances and growth: the case of Turkey",
    ]
    out = glossary(texts)
    assert out.startswith("corruption — korrupsiya; ")
    assert "remittance — pul o‘tkazmalari" in out and "turkey — Turkiya" in out
    assert "poverty" not in out


def test_no_terms_and_parts_of_words():
    assert glossary(["Swagelok valves"]) == "" and glossary([]) == ""


def test_the_list_stays_short():
    assert glossary([" ".join(TERMS)]).count(";") == MOST - 1


def test_countries_have_their_own_places_and_are_not_mixed_up():
    out = glossary([" ".join(TERMS) + " in Nigeria"])
    assert out.endswith("; nigeria — Nigeriya") and out.count(";") == MOST
    assert glossary(["The case of Niger"]) == "niger — Niger"
    assert glossary(["Evidence from South Korea"]) == "south korea — Janubiy Koreya"
