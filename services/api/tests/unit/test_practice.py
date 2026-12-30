"""Practice problems (ADR-041): the calculator, the bank, the recogniser and the check of the model's JSON."""

import json
import random
from fractions import Fraction as F

import pytest

from app.analysis import practice as pr
from app.analysis import practice_bank as bank
from app.analysis.market_expr import FormulaError
from app.chat import practice
from app.chat.practice import EXAMPLE, read, recognise
from app.chat.routing import RouteInput, rule_route

USER_QUESTION = (
    'salom, qishloq xojaligi iqtisodiyoti fanidan amali mashgulot uchun "Mahsulot tannarxi " mavzusida '
    "Ozbekistonga xos 3 ta misollar kerak"
)


def draw(seed):
    return random.Random(seed)  # noqa: S311


def problem(given, steps):
    return pr.Problem(
        "T", "V", [pr.Given(k, k, F(str(v)), u) for k, v, u in given], [pr.Step(*s) for s in steps]
    )


# --- formulas and units ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("formula", "value"),
    [
        ("a + b * 2", 16),
        ("(a + b) * 2", 24),
        ("a - b - 1", 3),
        ("a / b / 2", 1),
        ("-a + b", -4),
        ("a * (1 + b / 100) ^ 2", F(8 * 104**2, 100**2)),
        ("a × b ÷ 2 − 1", 15),
        ("0,5 * a", 4),
    ],
)
def test_formulas(formula, value):
    assert pr.evaluate(pr.parse(formula), {"a": F(8), "b": F(4)}) == value


@pytest.mark.parametrize(
    "bad", ["a +", "(a", "a b", "a $ b", "", "a; b", "a ^ 0.5", "a / (a - a)", "a ^ 999"]
)
def test_bad_formulas(bad):
    with pytest.raises(FormulaError):
        pr.evaluate(pr.parse(bad), {"a": F(8), "b": F(4)})


def test_units_follow_the_formula():
    assert pr.read_unit("mln so‘m/tonna") == pr.read_unit("mln so'm / t")
    given = [("x", 100, "mln so‘m"), ("q", 40, "t"), ("n", 5, "kishi")]
    assert pr.solve(problem(given, [("c", "Tannarx", "x / q", "mln so‘m/t")])).values["c"] == F(5, 2)
    pr.solve(problem(given, [("c", "Tannarx", "x / q * 1000", "ming so‘m/t")]))  # a number changed the unit
    with pytest.raises(pr.ProblemError, match="birlikdagi qiymatlar"):
        pr.solve(problem(given, [("c", "Jami", "x + q", "mln so‘m")]))
    with pytest.raises(pr.ProblemError, match="mos emas"):
        pr.solve(problem(given, [("c", "Unumdorlik", "x / q", "mln so‘m/kishi")]))


def test_a_formula_is_written_in_words_and_numbers_with_its_brackets():
    s = pr.solve(
        problem([("a", 10, ""), ("b", 4, ""), ("c", 2, "")], [("d", "D", "(a - (b - c)) / (b * c)", "")])
    )
    node = s.nodes["d"]
    assert pr.write(node, str) == "(a − (b − c)) / (b × c)"
    assert "(10 − (4 − 2)) / (4 × 2) = **1**" in pr.solution(s, 1)


def test_a_result_that_cannot_be_negative():
    given = [("a", 3, "t"), ("b", 5, "t")]
    pr.solve(problem(given, [("c", "Foyda yoki zarar", "a - b", "t")]))
    with pytest.raises(pr.ProblemError, match="manfiy"):
        pr.solve(problem(given, [("c", "Yalpi hosil", "a - b", "t")]))


def test_numbers_are_shown_as_in_a_textbook():
    assert [pr.show(F(x)) for x in ("12", "2.5", "6.5625", "12345")] == ["12", "2,5", "6,5625", "12 345"]
    assert pr.show(F(6, 70)) == "0,09" and pr.show(F(1, 3)) == "0,33"


# --- the bank -------------------------------------------------------------------------------------


@pytest.mark.parametrize("topic", bank.TOPICS)
def test_every_problem_of_the_bank_is_solved_for_any_draw(topic):
    for kind, maker in bank.TOPICS[topic][1].items():
        for seed in range(150):
            s = pr.solve(maker(draw(seed)))
            assert not pr.unused(s.problem), kind
            assert len(s.problem.given) >= 4 and any(x.asked for x in s.problem.steps)
            assert "**Xulosa.**" in pr.solution(s, 1)


def test_wheat_checked_by_hand():
    s = pr.solve(bank.wheat_with_straw(draw(3)))
    v = s.values
    costs = v["urug"] + v["ogit"] + v["texnika"] + v["ish_haqi"] + v["suv"] + v["boshqa"]
    assert v["tannarx"] == (costs - v["somon"]) / (v["maydon"] * v["hosildorlik"] / 10)


def test_checks_inside_the_problems_hold():
    for seed in range(100):
        c = pr.solve(bank.cotton_factors(draw(seed))).values
        assert c["tekshir"] == c["farq"] == c["x1"] / c["h1"] - c["x0"] / c["h0"]
        g = pr.solve(bank.grain_and_waste(draw(seed))).values
        assert g["tekshir"] == g["xarajat"]
        p = pr.solve(bank.potato_break_even(draw(seed))).values
        assert p["nuqta"] * p["narx"] == p["doimiy"] + p["nuqta"] * p["ozgaruvchan"]


def test_official_averages_come_from_the_published_totals():
    values = {k: round(float(o.value()), 1) for k, o in bank.OFFICIAL.items()}
    assert values == {"bugdoy": 53.2, "paxta": 30.0, "kartoshka": 331.1, "sut": 2461.6}
    line = bank.OFFICIAL["bugdoy"].line()
    assert "53,2 s/ga" in line and "https://siat.stat.uz/data/1458/" in line and "CC BY 4.0" in line


def test_new_types_come_before_used_ones():
    first = [p.kind for p in bank.make("tannarx", 3, draw(1))]
    second = [p.kind for p in bank.make("tannarx", 3, draw(1), first)]
    assert len({*first, *second}) == 6
    assert len(bank.make("zararsizlik", 5, draw(1))) == 5  # more than there are types


# --- which messages ask for problems --------------------------------------------------------------


@pytest.mark.parametrize(
    ("question", "count", "topic"),
    [
        (USER_QUESTION, 3, "tannarx"),
        ("Rentabellik bo‘yicha 2 ta masala tuz", 2, "rentabellik"),
        ("Маҳсулот таннархи мавзусида 3 та масала туз", 3, "tannarx"),
        ("Seminar uchun zararsizlik nuqtasiga beshta mashq tayyorlab ber", 5, "zararsizlik"),
        ("Foyda solig‘i mavzusida talabalar uchun masalalar tayyorla", 3, None),
        ("Zavodda mahsulot tannarxi bo‘yicha 3 ta masala ber", 3, None),  # not a farm
        ("elastiklik mavzusida 40ta mashq kerak", 6, None),
    ],
)
def test_asks_for_problems(question, count, topic):
    t = recognise(question)
    assert t is not None and (t.count, t.topic) == (count, topic)


@pytest.mark.parametrize(
    "question",
    [
        "inflyatsiyaga misol keltir",
        "Kambag‘allik masalasi bo‘yicha maqola top",
        "kitobdan 3 ta masala ber",
        "Shu masalani yechib ber",
        "O‘zbekiston iqtisodiyotining 5 ta dolzarb masalasini yoz",
        "Talabalar uchun inflyatsiya haqida tushuntir",
        "Dars uchun YaIM ni tushuntirib misol keltir",
        "iqtisodiy masalalar bo‘yicha 3 ta mavzu ber",
        "yana 3 ta",  # nothing was given before
    ],
)
def test_other_messages(question):
    assert recognise(question) is None


def test_more_of_the_same():
    before = {"topic": "tannarx", "question": USER_QUESTION, "used": ["wheat_with_straw"]}
    for q, n in (("yana", 3), ("Yana 2 ta masala tuz", 2), ("Boshqa misollar ber", 3)):
        t = recognise(q, before)
        assert t is not None and (t.count, t.topic, t.used) == (n, "tannarx", ["wheat_with_straw"])
    assert recognise("yana inflyatsiya haqida ayt", before) is None


def test_the_route_needs_no_model_and_respects_the_users_choice():
    base = {"local_only": True, "sensitive": False}
    route = rule_route(RouteInput(question=USER_QUESTION, **base))
    assert route.tool == "practice" and route.exercises.count == 3
    assert rule_route(RouteInput(question=USER_QUESTION, attached_documents=True, **base)).tool == "documents"
    assert rule_route(RouteInput(question=USER_QUESTION, forced="search", **base)).tool == "search"


# --- problems written by the model ----------------------------------------------------------------


def changed(**fields):
    return json.dumps({**EXAMPLE, **fields}, ensure_ascii=False)


def test_the_example_in_the_prompt_passes_its_own_check():
    s = read("```json\n" + changed() + "\n```")
    assert s.values["w0"] == 12 and s.values["w1"] == 15 and s.values["osish"] == 25
    assert "| Oylik mahsulot, oldin | mln so‘m | 960 |" in pr.conditions(s, 1)


@pytest.mark.parametrize(
    ("raw", "why"),
    [
        ("Mana masala: ...", "JSON"),
        (changed(given=EXAMPLE["given"][:1]), "given"),
        (changed(steps=EXAMPLE["steps"][1:]), "berilmagan belgi"),
        (changed(steps=EXAMPLE["steps"][:1]), "ishlatilmagan"),
        (changed(situation="Sexda 300 ishchi bor."), "300"),
        (changed(given=[{**EXAMPLE["given"][0], "value": "ko‘p"}, *EXAMPLE["given"][1:]]), "son emas"),
        (changed(given=[{**EXAMPLE["given"][0], "value": 0}, *EXAMPLE["given"][1:]]), "musbat"),
        (changed(given=[{**EXAMPLE["given"][0], "key": "q 0"}, *EXAMPLE["given"][1:]]), "belgi"),
    ],
)
def test_a_wrong_problem_is_refused_with_the_reason(raw, why):
    with pytest.raises(pr.ProblemError, match=why):
        read(raw)


def test_the_same_problem_with_another_title_is_refused():
    first = read(changed())
    with pytest.raises(pr.ProblemError, match="sonlar 1-masaladagi"):
        read(changed(title="Boshqa nom"), [first])
    other = [{**g, "value": g["value"] + 7} for g in EXAMPLE["given"]]
    with pytest.raises(pr.ProblemError, match="yechim 1-masaladagi"):
        read(changed(given=other), [first])


def test_a_conclusion_with_numbers_of_the_model_is_not_shown():
    assert read(changed(conclusion="Unumdorlik 30 foizga oshgan.")).problem.conclusion == ""
    assert read(changed(situation="Sex 2025-yilda 80 ishchi bilan ishlagan.")).problem.situation


def test_messages_name_the_error_and_the_problems_already_there():
    t = practice.PracticeTurn("Foyda solig‘i", 2)
    text = practice.messages(t, 2, ["Birinchi"], ("{}", "javob to‘g‘ri JSON emas"))
    assert "Birinchi" in text[-3].content and "javob to‘g‘ri JSON emas" in text[-1].content
