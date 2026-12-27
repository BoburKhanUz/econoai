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
