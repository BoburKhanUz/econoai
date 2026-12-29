"""Supply and demand problems (ADR-035): reading formulas and tasks from text, exact results, the answer."""

import json
import random
from fractions import Fraction

import pytest

from app.analysis import market as mk
from app.analysis.market_expr import FormulaError, Rational, formula, inverse_linear, number, read_formula
from app.chat import market
from app.chat.routing import RouteInput, rule_route

PROBLEM = """Masala: Talab va taklif muvozanati

Bozorda bir dona mahsulotga bo‘lgan talab va taklif quyidagi funksiyalar orqali ifodalangan:

* Talab:{d}
* Taklif:{s}

Bu yerda:

* — talab miqdori;
* — taklif miqdori;
* — mahsulot narxi.

Topshiriqlar:

* Bozor muvozanat narxini aniqlang.
* Muvozanat miqdorini hisoblang.
* Agar davlat mahsulot narxini 15 pul birligi etib belgilasa, bozorda ortiqcha talab yoki ortiqcha taklif
yuzaga keladimi? Miqdorini aniqlang.

Yechish uchun: Talab va taklif tenglamalaridan foydalaning."""


def F(x):
    return Fraction(str(x))


def answer(text, previous=None):
    turn, note = market.recognise(text, previous)
    assert turn is not None, note
    return market.solve(turn, text)


# --- formulas -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("100 - 4P", "100 − 4P"),
        ("100-4*P", "100 − 4P"),
        ("-20 + 0.5p", "−20 + 0.5P"),
        ("5P + 10 bo‘lsa", "10 + 5P"),
        ("100 - 4P (dona)", "100 − 4P"),
        ("100 - 4P - talab miqdori", "100 − 4P"),
        ("2(50 - 2P)", "100 − 4P"),
        ("50 - P^2", "50 − P²"),
        ("240/P", "240 / P"),
        ("100/(2 + P)", "100 / (2 + P)"),
        ("100 - P/4", "100 − 0.25P"),
        ("P", "P"),
        ("20 ta", "20"),
    ],
)
def test_formulas_are_read(text, shown):
    assert formula(read_formula(text, "P")) == shown


@pytest.mark.parametrize(
    "text",
    [
        "100 - 4Y",
        "100 - 4P + 2Y",
        "100 - 4P + Y",
        "100/2P",
        "P 5",
        "5%",
        "√P",
        "P^0.5",
        "(100",
        "100 +",
        "",
        "1/0",
    ]
    + ["2P^9", "1234567890123456P"],
)
def test_anything_unclear_is_refused(text):
    with pytest.raises(FormulaError):
        read_formula(text, "P")


def test_numbers_are_exact_or_marked_as_rounded():
    assert [number(F(x)) for x in ("10", "12.5", "0.0625", "-3", "12500", "1200000")] == [
        "10", "12.5", "0.0625", "−3", "12 500", "1 200 000"
    ]  # fmt: skip
    assert number(Fraction(100, 7)) == "14.29" and number(Fraction(1, 3000)) == "0.000333"


def test_price_as_a_function_of_quantity_is_inverted():
    f = inverse_linear(read_formula("100 - 2Q", "Q"))
    assert formula(f) == "50 − 0.5P"
    with pytest.raises(FormulaError):
        inverse_linear(read_formula("100 - Q^2", "Q"))


# --- the market -----------------------------------------------------------------------------------


def test_equilibrium_of_random_linear_markets_satisfies_both_formulas():
    rnd = random.Random(35)  # noqa: S311
    for _ in range(300):
        a, b, c, d = rnd.randint(50, 900), rnd.randint(1, 40), rnd.randint(-40, 40), rnd.randint(1, 40)
        m = mk.solve(Rational((F(a), F(-b))), Rational((F(c), F(d))))
        p = Fraction(a - c, b + d)
        assert ([x.price for x in m.points] or m.outside) == [p]
        for x in m.points:
            assert a - b * x.price == c + d * x.price == x.quantity
        tax = mk.unit_tax(m, F(3)) if m.points else None
        if tax:
            assert tax.buyers_pay - tax.sellers_get == 3
            assert a - b * tax.buyers_pay == c + d * tax.sellers_get == tax.quantity
            assert tax.budget == 3 * tax.quantity and tax.buyers_share == Fraction(d, b + d)


def test_shortage_surplus_and_quantities_below_zero():
    m = mk.solve(read_formula("100-4P", "P"), read_formula("10+5P", "P"))
    states = [(a.state, a.gap) for a in (mk.at_price(m, F(p)) for p in (15, 8, 10))]
    assert states == [("surplus", 45), ("shortage", 18), ("balance", 0)]
    high = mk.at_price(m, F(30))
    assert high.clipped and high.demand == 0 and high.gap == 160


def test_curved_formulas():
    m = mk.solve(read_formula("50 - P^2", "P"), read_formula("5P", "P"))
    assert [(p.price, p.quantity) for p in m.points] == [(5, 25)] and m.outside == [-10]
    m = mk.solve(read_formula("240/P", "P"), read_formula("10+2P", "P"))
    [pt] = m.points
    assert float(pt.price) == pytest.approx((-10 + (100 + 8 * 240) ** 0.5) / 4) and len(m.outside) == 1
    assert mk.elasticity(m.demand, pt.price) == -1 and mk.unit_tax(m, F(1)) is None


# --- messages -------------------------------------------------------------------------------------


def test_the_users_problem_is_solved():
    text, data = answer(PROBLEM.format(d=" Qd = 100 - 4P", s=" Qs = 10 + 5P"))
    assert data["equilibrium"] == [{"price": 10.0, "quantity": 60.0}]
    assert data["prices"] == [
        {"price": 15.0, "demand": 40.0, "supply": 85.0, "gap": 45.0, "state": "surplus"}
    ]
    assert "ortiqcha taklif yuzaga keladi:** 85 − 40 = **45** birlik" in text and data["missed"] == []
    assert data["curves"]["demand"] and json.dumps(data)


def test_missing_formulas_are_asked_for_and_the_answer_completes_the_problem():
    text, data = answer(PROBLEM.format(d="", s=""))
    assert data["status"] == "ask" and "formulalari yo‘q" in text
    text, data = answer("Qd=200-10P, Qs=20+5P", data)
    assert data["equilibrium"] == [{"price": 12.0, "quantity": 80.0}]
    assert [p["price"] for p in data["prices"]] == [15.0]  # the task of the first message is not lost


def test_a_new_problem_without_formulas_is_not_solved_with_the_old_ones():
    _, data = answer(PROBLEM.format(d=" Qd = 100 - 4P", s=" Qs = 10 + 5P"))
    assert answer(PROBLEM.format(d="", s=""), data)[1]["status"] == "ask"


def test_follow_up_questions_use_the_same_market():
    _, first = answer("Qd = 100 - 4P, Qs = 10 + 5P")
    _, data = answer("narx 8 bo'lsa-chi?", first)
    assert data["prices"][0]["state"] == "shortage" and data["prices"][0]["gap"] == 18
    text, data = answer("Endi har bir birlikka 9 so'm soliq solinsa nima bo'ladi?", data)
    [t] = data["levies"]
    assert (t["buyers_pay"], t["sellers_get"], t["quantity"], t["budget"]) == (15, 6, 40, 360)
    assert "100 − 4P = 10 + 5(P − 9)" in text
    assert "Ed ≈ −0.67" in answer("elastiklikni ham hisobla", data)[0]
    assert market.recognise("Elastiklik nima?", data) == (None, None)
    assert market.recognise("Rahmat, tushunarli", data) == (None, None)


@pytest.mark.parametrize(
    "text",
    [
        "Talab Qd = 100 − 4P va taklif Qs = 10 + 5P",
        r"Talab \(Q_d = 100 - 4P\), taklif $$Q_{s} = 10 + 5P$$",
        "**Talab:** Q = 100 – 4·P\n**Taklif:** Q = 10 + 5·P",
        "Talab funksiyasi: Q=100-4P; taklif funksiyasi: Q=10+5P",
        "QD=100-4P QS=10+5P",
        "Qd(P) = 100 - 4P, Qs(P) = 10 + 5P",
        "D = 100 - 4P; S = 10 + 5P",
        "Qtalab = 100 - 4P, Qtaklif = 10 + 5P",
        "Qd = 100 - 4Р, Qs = 10 + 5Р",  # Cyrillic Р
        "Pd = 25 - 0,25Q, Ps = 0,2Q - 2",
        "Talab: 100 - 4P\nTaklif: 10 + 5P",
        "Talab 100-4p, taklif 10+5p. Muvozanat?",
        "1) Qd = 100 - 4P\n2) Qs = 10 + 5P\nQd = Qs",
    ],
)
def test_many_ways_to_type_the_same_market(text):
    assert answer(text)[1]["equilibrium"] == [{"price": 10.0, "quantity": 60.0}]


@pytest.mark.parametrize(
    ("task", "prices"),
    [
        ("narx 15 ga teng bo‘lsa", [15]),
        ("Davlat narxni 8 so‘m qilib belgiladi", [8]),
        ("P = 12 da nima bo‘ladi?", [12]),
        ("narx 5, 8 va 12 bo‘lganda miqdorlarni toping", [5, 8, 12]),
        ("narxi 7,5 pul birligi darajasida belgilansa", [7.5]),
        ("15 so‘m narxda nechta sotiladi?", [15]),
        ("davlat narxni 15 pul birligi etib belgilasa, ortiqcha talab yoki ortiqcha taklif bo‘ladimi?", [15]),
        ("narx 15 so‘m bo‘lsa ortiqcha taklif qancha?", [15]),
        ("narx 10% ga oshsa", []),
        ("narx 5 so‘mga oshsa", []),
    ],
)
def test_given_prices(task, prices):
    r = market.read(f"Qd = 100 - 4P\nQs = 10 + 5P\n{task}")
    assert [float(p) for p in r.prices] == prices
    assert bool(r.missed) == (not prices)


@pytest.mark.parametrize(
    ("task", "levies"),
    [
        ("har bir birlikka 9 so‘m soliq solinsa", [(9, False)]),
        ("davlat birlik uchun 4,5 miqdorida subsidiya bersa", [(4.5, True)]),
        ("soliq miqdori 3 ga teng", [(3, False)]),
        ("10% soliq kiritilsa", []),
    ],
)
def test_taxes_and_subsidies(task, levies):
    r = market.read(f"Qd = 100 - 4P\nQs = 10 + 5P\n{task}")
    assert [(float(a), s) for a, s in r.levies] == levies and bool(r.missed) == (not levies)


def test_a_part_the_program_does_not_compute_is_named():
    text, data = answer("Qd = 100 - 4P, Qs = 10 + 5P. Muvozanat va iste’molchi ortiqchasini toping")
    assert data["missed"] == ["iste’molchi va ishlab chiqaruvchi yutug‘i"] and "Hisoblanmagan qismi" in text


def test_markets_without_an_equilibrium_are_explained():
    assert "parallel" in answer("Qd = 100 + 5P, Qs = 10 + 5P")[0]
    text, data = answer("Qd = 10 - P, Qs = 50 + P")
    assert "muvozanat yo‘q" in text and data["equilibrium"] == [] and data["curves"] is None
    assert "almashib qolmaganini" in answer("Qd = 10 + 5P, Qs = 100 - 4P")[0]


def test_unreadable_formulas_go_to_the_model_with_a_warning():
    turn, note = market.recognise("Talab Qd = 100 - 4P + 2Y, taklif Qs = 10 + 5P. Muvozanatni toping")
    assert turn is None and "Qd = 100 - 4P + 2Y" in note and "tekshirmaydi" in note


def test_one_buyers_formula_is_not_taken_for_the_market():
    for text in (
        "100 ta bir xil iste’molchi bor, har birining talabi qd = 10 - P. Taklif Qs = 100P. Muvozanat?",
        "Ikki xaridor: Qd1 = 50 - P, Qd2 = 30 - 2P, taklif Qs = 4P. Muvozanat?",
    ):
        assert market.recognise(text) == (None, market.MANY_NOTE)
    turn, note = market.recognise(
        "Qd = 100 - 4P, Qs = 10 + 5P. Keyin talab Qd = 120 - 4P bo‘ldi. Yangi muvozanat?"
    )
    assert turn is None and "ikki xil formula" in note


@pytest.mark.parametrize(
    ("task", "missed"),
    [
        ("P muvozanatdan 20% yuqori belgilansa?", ["matndagi 20% soniga oid topshiriq"]),
        ("Import 3 so‘mdan kiradi", ["tashqi savdo"]),
        ("Talab 20 birlikka oshsa-chi?", ["talab yoki taklifning o‘zgarishi (siljishi)"]),
        ("find it if the price floor is 15", ["matndagi 15 soniga oid topshiriq"]),
        ("1. Muvozanatni toping\n2) 3-topshiriq: 1 dona narxi qancha?", []),
        ("narx 15 bo‘lsa va 8 so‘m narxda nima bo‘ladi?", []),
    ],
)
def test_a_task_that_was_not_understood_is_never_passed_over(task, missed):
    assert market.read(f"Qd = 100 - 4P, Qs = 10 + 5P\n{task}").missed == missed


@pytest.mark.parametrize(
    "text",
    [
        "Talab va taklif nima?",
        "Talab va taklif qonunini tushuntirib bering",
        "Talab va taklif funksiyasini jadvaldagi ma’lumot bo‘yicha hisoblang",
        "O‘zbekistonda paxtaga talab va taklif bo‘yicha maqolalar top",
        "Yalpi talab qanday hisoblanadi?",
        "P = 0.05 bo‘lsa natija ahamiyatlimi?",
        "Y = 100 + 5X modelini izohlang",
    ],
)
def test_other_questions_are_left_alone(text):
    assert market.recognise(text) == (None, None)


def test_routing_order():
    q = "Qd = 100 - 4P, Qs = 10 + 5P"
    base = {"local_only": True, "sensitive": False}
    assert rule_route(RouteInput(question=q, **base)).tool == "market"
    assert rule_route(RouteInput(question=q, forced="chat", **base)).tool == "market"
    assert rule_route(RouteInput(question=q, forced="documents", **base)).tool == "documents"
    assert rule_route(RouteInput(question=q, attached_documents=True, **base)).tool == "documents"
    odd = rule_route(RouteInput(question="Talab Qd = 9 - 2Y, taklif Qs = 1 + 5P", **base))
    assert odd.tool == "chat" and odd.note
