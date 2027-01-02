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


def test_bank_terms_are_not_left_to_the_model():
    """«foydalanuvchanlik» was written for the profitability of banks (real answer, 2027-01-02)."""
    found = glossary(["Non-performing loans lower profitability: return on assets (ROA) falls as NPLs grow."])
    assert "profitability — rentabellik" in found and "non-performing loan — muammoli kredit" in found
    assert "return on assets — aktivlar rentabelligi (ROA)" in found
