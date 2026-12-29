"""Market equilibrium from demand and supply formulas (module B, micro analysis; ADR-035).

Exact arithmetic, no model: equilibrium price and quantity, shortage or surplus at a given price, a tax or
subsidy per unit and price elasticity. Quantities below zero do not exist, so a formula that gives one at a
given price is taken as 0 and said so.
"""

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal

from app.analysis.market_expr import FormulaError, Rational, padd, pmul, roots

CURVE_POINTS = 40
State = Literal["shortage", "surplus", "balance"]


@dataclass(frozen=True)
class Point:
    price: Fraction
    quantity: Fraction


@dataclass(frozen=True)
class AtPrice:
    price: Fraction
    demand: Fraction
    supply: Fraction
    clipped: bool  # a formula gave a negative quantity here

    @property
    def gap(self) -> Fraction:
        return abs(self.demand - self.supply)

    @property
    def state(self) -> State:
        if self.demand == self.supply:
            return "balance"
        return "shortage" if self.demand > self.supply else "surplus"


@dataclass(frozen=True)
class UnitTax:
    amount: Fraction  # per unit, positive; a subsidy when `subsidy`
    subsidy: bool
    quantity: Fraction
    buyers_pay: Fraction
    sellers_get: Fraction
    budget: Fraction  # tax revenue or subsidy cost
    buyers_share: Fraction  # part of the amount that falls on (or goes to) the buyers


@dataclass
class Market:
    demand: Rational
    supply: Rational
    points: list[Point] = field(default_factory=list)  # equilibria with P >= 0 and Q >= 0
    outside: list[Fraction] = field(default_factory=list)  # prices where the curves meet, but not in a market
    same: bool = False  # the two formulas are one curve


def solve(demand: Rational, supply: Rational) -> Market:
    if demand.constant and supply.constant:
        raise FormulaError("neither formula depends on the price")
    m = Market(demand, supply)
    difference = padd(pmul(demand.num, supply.den), pmul(supply.num, demand.den), -1)
    if not difference:
        m.same = True
        return m
    for p in roots(difference):
        q = demand.at(p)
        if q is None or supply.at(p) is None:
            continue
        if p >= 0 and q >= 0:
            m.points.append(Point(p, q))
        else:
            m.outside.append(p)
    return m


def at_price(m: Market, price: Fraction) -> AtPrice | None:
    qd, qs = m.demand.at(price), m.supply.at(price)
    if price < 0 or qd is None or qs is None:
        return None
    return AtPrice(price, max(qd, Fraction(0)), max(qs, Fraction(0)), qd < 0 or qs < 0)


def elasticity(f: Rational, price: Fraction) -> Fraction | None:
    """dQ/dP · P/Q at a point of the curve."""
    q, slope = f.at(price), f.slope_at(price)
    return slope * price / q if q and slope is not None and q > 0 else None


def unusual_slopes(m: Market, price: Fraction) -> bool:
    """Demand that grows or supply that falls with the price: the formulas may be mixed up."""
    d, s = m.demand.slope_at(price), m.supply.slope_at(price)
    return (d is not None and d > 0) or (s is not None and s < 0)


def unit_tax(m: Market, amount: Fraction, subsidy: bool = False) -> UnitTax | None:
    """Linear curves; the buyers' price minus the sellers' price is the tax (plus a subsidy: the reverse)."""
    if not (m.demand.linear and m.supply.linear) or len(m.points) != 1 or amount <= 0:
        return None
    (a, b), (c, d) = m.demand.coefficients(), m.supply.coefficients()
    wedge = -amount if subsidy else amount
    buyers = (c - a - d * wedge) / (b - d)
    sellers = buyers - wedge
    quantity = a + b * buyers
    if min(buyers, sellers, quantity) < 0:
        return None
    share = abs(buyers - m.points[0].price) / amount
    return UnitTax(amount, subsidy, quantity, buyers, sellers, amount * quantity, share)


def chart_data(m: Market, prices: list[AtPrice]) -> dict[str, Any] | None:
    """Points of both curves (quantity, price) around everything the answer mentions."""
    if not m.points:
        return None
    shown = [p.price for p in m.points] + [p.price for p in prices]
    top = max(shown) * Fraction(8, 5) or Fraction(1)
    for f in (m.demand, m.supply):  # up to where demand ends, when that is near
        if f.linear and f.coefficients()[1] < 0:
            top = min(top, -f.coefficients()[0] / f.coefficients()[1])
    top = max([top, *(x * Fraction(11, 10) for x in shown)])

    def curve(f: Rational) -> list[list[float]]:
        out = []
        for i in range(CURVE_POINTS + 1):
            p = top * i / CURVE_POINTS
            q = f.at(p)
            if q is not None and q >= 0:
                out.append([round(float(q), 6), round(float(p), 6)])
        return out

    limit = 3 * max(
        float(x) for x in [*(p.quantity for p in m.points), *(max(p.demand, p.supply) for p in prices), 1]
    )
    return {
        "demand": [pt for pt in curve(m.demand) if pt[0] <= limit],
        "supply": [pt for pt in curve(m.supply) if pt[0] <= limit],
    }
