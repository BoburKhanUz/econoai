import pytest

from app.search.query_builder import ConceptSet, build_queries, clean_term, parse_concepts


def test_parse_bare_and_fenced_json():
    raw = '{"concepts": [{"name": "Pul o‘tkazmalari", "synonyms_en": ["Remittances"]}], "years_from": null}'
    assert parse_concepts(raw).concepts[0].synonyms_en == ["Remittances"]
    fenced = f"Mana:\n```json\n{raw}\n```"
    assert parse_concepts(fenced).concepts[0].name == "Pul o‘tkazmalari"


@pytest.mark.parametrize("raw", ["", "no json here", '{"concepts": []}', '{"concepts": [{"x": 1}]}', "{bad"])
def test_parse_rejects_invalid(raw):
    with pytest.raises(ValueError):
        parse_concepts(raw)


def test_build_queries_is_deterministic_and_safe():
    cs = ConceptSet.model_validate(
        {
            "concepts": [
                {
                    "name": "Inflyatsion targetlash",
                    "synonyms_en": ['Inflation "targeting")', "inflation targeting"],
                },
                {
                    "name": "Rivojlanayotgan mamlakatlar",
                    "synonyms_en": ["Emerging markets", "Developing countries"],
                },
                {"name": "O‘zbekiston", "synonyms_en": []},
            ],
            "years_from": 2015,
        }
    )
    q = build_queries(cs)
    # quotes/parens from the model are stripped; case-insensitive duplicates removed
    assert cs.concepts[0].synonyms_en == ["Inflation targeting"]
    assert q.search_text == "Inflation targeting Emerging markets O‘zbekiston"
    assert q.scopus_query == (
        'TITLE-ABS-KEY(("Inflation targeting") AND ("Emerging markets" OR "Developing countries") '
        'AND ("O‘zbekiston")) AND PUBYEAR > 2014 AND SUBJAREA(ECON)'
    )


def test_clean_term():
    assert clean_term('  a (b) "c"*: d ') == "a b c d"
