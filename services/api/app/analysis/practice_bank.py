"""Ready problem types on the economics of agriculture: cost price, profitability, break-even; and on the
elasticity of demand (ADR-041).

A type fixes the situation and the formulas; the given values are drawn anew each time from ranges close to
farms in Uzbekistan. They are conditional teaching figures and are always labelled so. The yields are chosen
near the official republic averages in `OFFICIAL`, which are shown with their source.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from app.analysis.practice import Given, Problem, Step, show

F = Fraction
V = dict[str, Fraction]
MLN, PER_T = "mln so‘m", "mln so‘m/t"


@dataclass(frozen=True)
class Official:
    """An average computed from two published totals of the Statistics Agency."""

    text: str
    total: tuple[str, str]  # value, what it is
    base: tuple[str, str]
    scale: int  # from total/base to the unit
    unit: str
    pages: tuple[int, int]  # SIAT indicators

    def value(self) -> Fraction:
        return F(self.total[0]) / F(self.base[0]) * self.scale

    def line(self) -> str:
        def big(x: str) -> str:
            return show(F(x))

        links = ", ".join(f"[{i}](https://siat.stat.uz/data/{i}/)" for i in self.pages)
        average = show(F(round(self.value() * 10), 10) if self.value() < 1000 else F(round(self.value())))
        return (
            f"{self.text} ≈ {average} {self.unit} ({big(self.total[0])} {self.total[1]} / "
            f"{big(self.base[0])} {self.base[1]}). Manba: Milliy statistika qo‘mitasi, SIAT, "
            f"ko‘rsatkichlar {links} (CC BY 4.0), olingan sana: {RETRIEVED}."
        )


# Published totals for 2024, all categories of farms, the Republic (read from SIAT on this date).
RETRIEVED = "2026-12-30"
_ALL = "2024-yilda respublika bo‘yicha o‘rtacha"
OFFICIAL = {
    "bugdoy": Official(
        f"{_ALL} bug‘doy hosildorligi",
        ("6729.4", "ming t"),
        ("1263.747", "ming ga"),
        10,
        "s/ga",
        (1458, 2761),
    ),
    "paxta": Official(
        f"{_ALL} paxta hosildorligi", ("2938.1", "ming t"), ("977.838", "ming ga"), 10, "s/ga", (2389, 2039)
    ),
    "kartoshka": Official(
        f"{_ALL} kartoshka hosildorligi",
        ("4153.6", "ming t"),
        ("125.455", "ming ga"),
        10,
        "s/ga",
        (323, 2040),
    ),
    "sut": Official(
        f"{_ALL} bir bosh sigirga sut",
        ("12422.1", "ming t"),
        ("5046.3", "ming bosh"),
        1000,
        "kg",
        (493, 2034),
    ),
}


def _pick(r: random.Random, *values: str | int) -> Fraction:
    return F(str(r.choice(values)))


def _more(x: Fraction) -> str:
    return "oshgan" if x > 0 else "pasaygan"


def wheat_with_straw(r: random.Random) -> Problem:
    area = _pick(r, 40, 50, 60, 80)
    place = r.choice(["Andijon", "Qashqadaryo", "Samarqand", "Farg‘ona"])
    return Problem(
        title="Bug‘doy tannarxi: asosiy va qo‘shimcha mahsulot",
        situation=(
            f"{place} viloyatidagi fermer xo‘jaligi kuzgi bug‘doy yetishtirdi. Don — asosiy "
            "mahsulot, somon — "
            "qo‘shimcha mahsulot. Somon qiymati jami xarajatdan chegiriladi."
        ),
        given=[
            Given("maydon", "Bug‘doy maydoni", area, "ga"),
            Given("hosildorlik", "Don hosildorligi", _pick(r, 50, 52, 54, 55, 56), "s/ga"),
            Given("urug", "Urug‘lik", area * _pick(r, "1.5", "1.6", "1.8"), MLN),
            Given("ogit", "Mineral o‘g‘it va himoya vositalari", area * _pick(r, "3.6", "3.9", "4.2"), MLN),
            Given("texnika", "Yoqilg‘i va texnika xizmati", area * _pick(r, "3", "3.3", "3.5"), MLN),
            Given("ish_haqi", "Ish haqi (ijtimoiy soliq bilan)", area * _pick(r, "2.4", "2.6", "2.8"), MLN),
            Given("suv", "Sug‘orish va yer solig‘i", area * _pick(r, "1", "1.1", "1.2"), MLN),
            Given("boshqa", "Boshqa xarajatlar", area * _pick(r, "0.8", "0.9", "1"), MLN),
            Given("somon", "Somon qiymati", area * _pick(r, "0.6", "0.7", "0.8"), MLN),
        ],
        steps=[
            Step("hosil", "Yalpi hosil", "maydon * hosildorlik / 10", "t", True),
            Step("jami", "Jami xarajat", "urug + ogit + texnika + ish_haqi + suv + boshqa", MLN, True),
            Step("gektar", "1 gektarga xarajat", "jami / maydon", "mln so‘m/ga", True),
            Step("don", "Donga tegishli xarajat", "jami - somon", MLN),
            Step("tannarx", "1 tonna don tannarxi", "don / hosil", PER_T, True),
            Step("ulush", "O‘g‘it va himoya vositalari ulushi", "ogit / jami * 100", "%", True),
        ],
        conclusion=lambda v: (
            f"1 kg don xo‘jalikka o‘rtacha {show(F(round(v['tannarx'] * 1000)))} so‘mga tushgan. Somon "
            "chegirilmasa, don tannarxi "
            f"{show(v['jami'] / v['hosil'])} {PER_T} bo‘lib, sun’iy ravishda yuqori ko‘rinardi."
        ),
        source="bugdoy",
    )


def milk_and_calves(r: random.Random) -> Problem:
    cows = _pick(r, 40, 50, 60, 80, 100)
    return Problem(
        title="Sut va buzoq tannarxi: xarajatni ikki mahsulotga taqsimlash",
        situation=(
            f"{r.choice(['Toshkent', 'Andijon', 'Samarqand', 'Buxoro'])} viloyatidagi chorvachilik xo‘jaligi "
            "sut sigirlarini boqadi. Sut va buzoq — birgalikda olinadigan mahsulotlar, go‘ng — qo‘shimcha "
            "mahsulot. Go‘ng qiymati chegirilgach, qolgan xarajatning 90 foizi sutga, 10 foizi buzoqqa "
            "tegishli deb olinadi."
        ),
        given=[
            Given("sigir", "Sigirlar soni", cows, "bosh"),
            Given("sogim", "Bir sigirdan yillik sog‘im", _pick(r, 2800, 3000, 3200, 3400), "kg/bosh"),
            Given("buzoq", "Olingan buzoqlar", cows * _pick(r, "0.85", "0.9", "0.8"), "bosh"),
            Given("ozuqa", "Ozuqa", cows * _pick(r, "8.4", "8.8", "9.2"), MLN),
            Given("ish_haqi", "Ish haqi (ijtimoiy soliq bilan)", cows * _pick(r, "2.5", "2.7", "3"), MLN),
            Given("vet", "Veterinariya xizmati", cows * _pick(r, "0.4", "0.5"), MLN),
            Given("amort", "Amortizatsiya va ta’mirlash", cows * _pick(r, "1.2", "1.4"), MLN),
            Given("boshqa", "Boshqa xarajatlar", cows * _pick(r, "0.8", "0.9"), MLN),
            Given("gong", "Go‘ng qiymati", cows * _pick(r, "0.4", "0.5"), MLN),
            Given("sut_ulushi", "Xarajatning sutga tegishli ulushi", F(90), "%"),
            Given("buzoq_ulushi", "Xarajatning buzoqqa tegishli ulushi", F(10), "%"),
        ],
        steps=[
            Step("sut", "Yalpi sut", "sigir * sogim / 1000", "t", True),
            Step("jami", "Jami xarajat", "ozuqa + ish_haqi + vet + amort + boshqa", MLN, True),
            Step("taqsim", "Sut va buzoqqa taqsimlanadigan xarajat", "jami - gong", MLN, True),
            Step("sut_xarajat", "Sutga tegishli xarajat", "taqsim * sut_ulushi / 100", MLN),
            Step("buzoq_xarajat", "Buzoqqa tegishli xarajat", "taqsim * buzoq_ulushi / 100", MLN),
            Step("sut_tannarx", "1 kg sut tannarxi", "sut_xarajat / sut * 1000", "so‘m/kg", True),
            Step("buzoq_tannarx", "1 bosh buzoq tannarxi", "buzoq_xarajat / buzoq", "mln so‘m/bosh", True),
        ],
        conclusion=lambda v: (
            f"Ozuqa jami xarajatning {show(F(round(v['ozuqa'] / v['jami'] * 1000), 10))} foizini "
            "tashkil qiladi, "
            "shuning uchun sut tannarxini pasaytirishning asosiy yo‘li — ozuqa bazasi va sog‘imni oshirish."
        ),
        source="sut",
    )


def cotton_factors(r: random.Random) -> Problem:
    x0, y0 = _pick(r, "20.4", "21", "21.6", "22.4"), _pick(r, 28, 30, 32)
    changes = [(F(x), F(y)) for x in ("1.2", "1.8", "2.4", "3") for y in (2, 3, 4, -2)]
    # A cost price that hardly changes teaches nothing and looks like a rounding error.
    x1, y1 = r.choice(
        [(x0 + x, y0 + y) for x, y in changes if abs((x0 + x) / (y0 + y) - x0 / y0) * 10 >= F(15, 100)]
    )

    def conclusion(v: V) -> str:
        text = (
            f"Haqiqiy tannarx rejaga nisbatan {show(abs(v['farq']))} {PER_T} ga {_more(v['farq'])}. "
            f"Hosildorlik o‘zgarishi tannarxni {show(abs(v['hosil_tasir']))} {PER_T} ga "
            f"{'oshirgan' if v['hosil_tasir'] > 0 else 'pasaytirgan'}, 1 gektar xarajatining o‘sishi esa "
            f"{show(v['xarajat_tasir'])} {PER_T} ga oshirgan. "
        )
        if v["farq"] < 0:
            return text + "Demak, hosil xarajatdan tezroq o‘sgan."
        if v["hosil_tasir"] < 0:
            return text + "Demak, xarajat hosildan tezroq o‘sgan va hosil o‘sishi buni qoplay olmagan."
        return text + "Demak, tannarxni ikkala omil ham oshirgan."

    return Problem(
        title="Paxta tannarxining rejadan farqi: omillar ta’siri",
        situation=(
            f"{r.choice(['Buxoro', 'Xorazm', 'Qashqadaryo', 'Sirdaryo'])} viloyatidagi "
            "paxta-to‘qimachilik klasteri "
            "paxta xomashyosi tannarxini tahlil qilmoqda. Tannarx ikki omilga bog‘liq: 1 gektarga xarajat va "
            "hosildorlik. Omillar ta’siri zanjirli almashtirish usulida topiladi (avval hosildorlik "
            "almashtiriladi)."
        ),
        given=[
            Given("x0", "1 gektarga xarajat, reja", x0, "mln so‘m/ga"),
            Given("x1", "1 gektarga xarajat, haqiqatda", x1, "mln so‘m/ga"),
            Given("h0", "Hosildorlik, reja", y0 / 10, "t/ga"),
            Given("h1", "Hosildorlik, haqiqatda", y1 / 10, "t/ga"),
        ],
        steps=[
            Step("t0", "Reja bo‘yicha tannarx", "x0 / h0", PER_T, True),
            Step("t1", "Haqiqiy tannarx", "x1 / h1", PER_T, True),
            Step("shartli", "Shartli tannarx (reja xarajati, haqiqiy hosildorlik)", "x0 / h1", PER_T),
            Step("farq", "Tannarxning umumiy o‘zgarishi", "t1 - t0", PER_T, True),
            Step("hosil_tasir", "Hosildorlik ta’siri", "shartli - t0", PER_T, True),
            Step("xarajat_tasir", "1 gektar xarajatining ta’siri", "t1 - shartli", PER_T, True),
            Step("tekshir", "Tekshirish: ikki ta’sir yig‘indisi", "hosil_tasir + xarajat_tasir", PER_T),
        ],
        conclusion=conclusion,
        source="paxta",
    )


def grain_and_waste(r: random.Random) -> Problem:
    clean = _pick(r, 240, 260, 300, 320)
    return Problem(
        title="To‘liq qiymatli don va don chiqindisi tannarxi",
        situation=(
            "Fermer xo‘jaligida bug‘doy tozalangach, to‘liq qiymatli don va tarkibida don bor "
            "chiqindi olindi. "
            "Chiqindi laboratoriya aniqlagan don ulushi bo‘yicha shartli to‘liq qiymatli donga "
            "aylantiriladi, "
            "xarajat shu shartli hajmga taqsimlanadi."
        ),
        given=[
            Given("don", "To‘liq qiymatli don", clean, "t"),
            Given("chiqindi", "Don chiqindisi", _pick(r, 15, 20, 25), "t"),
            Given("ulush", "Chiqindidagi don ulushi", _pick(r, 40, 50, 60), "%"),
            Given(
                "xarajat",
                "Donga tegishli xarajat (somon chegirilgan)",
                clean * _pick(r, "2.6", "2.7", "2.8"),
                MLN,
            ),
        ],
        steps=[
            Step("shartli", "Chiqindining shartli don hajmi", "chiqindi * ulush / 100", "t", True),
            Step("jami", "Jami shartli don", "don + shartli", "t", True),
            Step("tannarx", "1 tonna to‘liq qiymatli don tannarxi", "xarajat / jami", PER_T, True),
            Step("chiqindi_tannarx", "1 tonna chiqindi tannarxi", "tannarx * ulush / 100", PER_T, True),
            Step(
                "tekshir",
                "Tekshirish: taqsimlangan xarajat",
                "tannarx * don + chiqindi_tannarx * chiqindi",
                MLN,
            ),
        ],
        conclusion=lambda v: (
            "Taqsimlangan xarajat berilgan xarajatga teng, demak hisob to‘g‘ri. Chiqindini oddiy don bilan "
            "bir xil baholasak, donning tannarxi asossiz past chiqardi."
        ),
        source="bugdoy",
    )


def potato_break_even(r: random.Random) -> Problem:
    area = _pick(r, 10, 15, 20)
    variable = _pick(r, "1.6", "1.8", "2")
    return Problem(
        title="Kartoshka: hajm tannarxga qanday ta’sir qiladi va zararsizlik nuqtasi",
        situation=(
            f"{r.choice(['Samarqand', 'Toshkent', 'Andijon'])} viloyatidagi xo‘jalik kartoshka yetishtiradi. "
            "Doimiy xarajat hosilga bog‘liq emas (ijara, amortizatsiya, boshqaruv), o‘zgaruvchan "
            "xarajat har bir "
            "tonna bilan o‘sadi."
        ),
        given=[
            Given("maydon", "Maydon", area, "ga"),
            Given("h1", "Hosildorlik, odatdagi yil", _pick(r, 32, 33, 34), "t/ga"),
            Given("h2", "Hosildorlik, noqulay yil", _pick(r, 22, 24, 25), "t/ga"),
            Given("doimiy", "Doimiy xarajat", area * _pick(r, 18, 20, 22), MLN),
            Given("ozgaruvchan", "1 tonnaga o‘zgaruvchan xarajat", variable, PER_T),
            Given("narx", "Sotish narxi", variable + _pick(r, "1.4", "1.6", "1.8"), PER_T),
        ],
        steps=[
            Step("q1", "Hosil, odatdagi yil", "maydon * h1", "t"),
            Step("q2", "Hosil, noqulay yil", "maydon * h2", "t"),
            Step("t1", "1 tonna tannarxi, odatdagi yil", "doimiy / q1 + ozgaruvchan", PER_T, True),
            Step("t2", "1 tonna tannarxi, noqulay yil", "doimiy / q2 + ozgaruvchan", PER_T, True),
            Step("nuqta", "Zararsizlik nuqtasi", "doimiy / (narx - ozgaruvchan)", "t", True),
            Step("nuqta_ga", "Zararsiz hosildorlik", "nuqta / maydon", "t/ga", True),
            Step("foyda", "Noqulay yildagi foyda", "q2 * (narx - ozgaruvchan) - doimiy", MLN, True),
        ],
        conclusion=lambda v: (
            f"Hosil kamayganda doimiy xarajat kamroq tonnaga taqsimlanadi, shuning uchun tannarx "
            f"{show(v['t1'])} dan {show(v['t2'])} {PER_T} ga ko‘tariladi. Xo‘jalik zarar ko‘rmasligi "
            "uchun kamida "
            f"{show(v['nuqta'])} t kartoshka sotishi kerak."
        ),
        source="kartoshka",
    )


def tomato_full_cost(r: random.Random) -> Problem:
    output = _pick(r, 200, 240, 300, 400)
    cost = output * _pick(r, "2.4", "2.6", "2.8")
    return Problem(
        title="Pomidor: ishlab chiqarish tannarxi, to‘liq tannarx va rentabellik",
        situation=(
            f"{r.choice(['Surxondaryo', 'Toshkent', 'Farg‘ona'])} viloyatidagi issiqxona pomidorni "
            "to‘liq sotdi. "
            "To‘liq (tijorat) tannarx ishlab chiqarish xarajatiga sotish xarajatlarini qo‘shib topiladi."
        ),
        given=[
            Given("hosil", "Yetishtirilgan va sotilgan pomidor", output, "t"),
            Given("ishlab", "Ishlab chiqarish xarajati", cost, MLN),
            Given("qadoq", "Saralash va qadoqlash", output * _pick(r, "0.2", "0.25", "0.3"), MLN),
            Given("transport", "Transport va sotish xizmati", output * _pick(r, "0.3", "0.35", "0.4"), MLN),
            Given("narx", "O‘rtacha sotish narxi", _pick(r, "4.2", "4.5", "4.8"), PER_T),
        ],
        steps=[
            Step("t_ishlab", "Ishlab chiqarish tannarxi", "ishlab / hosil", PER_T, True),
            Step("toliq", "Jami to‘liq xarajat", "ishlab + qadoq + transport", MLN),
            Step("t_toliq", "To‘liq tannarx", "toliq / hosil", PER_T, True),
            Step("tushum", "Sotishdan tushum", "hosil * narx", MLN, True),
            Step("foyda", "Foyda", "tushum - toliq", MLN, True),
            Step(
                "rent", "Rentabellik (foydaning to‘liq xarajatga nisbati)", "foyda / toliq * 100", "%", True
            ),
        ],
        conclusion=lambda v: (
            f"Sotish bilan bog‘liq xarajatlar har bir tonnani {show(v['t_toliq'] - v['t_ishlab'])} "
            "mln so‘mga "
            f"qimmatlashtirgan. Har 100 so‘m xarajat {show(v['rent'])} so‘m foyda bergan."
        ),
    )


def crops_compared(r: random.Random) -> Problem:
    wheat_y, cotton_y = _pick(r, 52, 54, 56) / 10, _pick(r, 30, 31, 32) / 10

    def conclusion(v: V) -> str:
        better, worse = ("bug‘doy", "paxta") if v["r1"] > v["r2"] else ("paxta", "bug‘doy")
        per_ha = "bug‘doy" if v["f1"] > v["f2"] else "paxta"
        if better == per_ha:
            return f"Ikkala ko‘rsatkich bo‘yicha ham {better} {worse}dan samaraliroq."
        return (
            f"Xarajat qaytimi bo‘yicha {better} {worse}dan samaraliroq, 1 gektardan ko‘proq foydani esa "
            f"{per_ha} bergan."
        )

    return Problem(
        title="Bug‘doy va paxta rentabelligini solishtirish",
        situation="Fermer 1 gektar hisobida ikki ekinning samaradorligini solishtirmoqda.",
        given=[
            Given("h1", "Bug‘doy hosildorligi", wheat_y, "t/ga"),
            Given("p1", "Bug‘doy narxi", _pick(r, "3.2", "3.4", "3.5"), PER_T),
            Given("x1", "Bug‘doyga xarajat", _pick(r, "13.5", "14", "14.8"), "mln so‘m/ga"),
            Given("h2", "Paxta hosildorligi", cotton_y, "t/ga"),
            Given("p2", "Paxta xomashyosi narxi", _pick(r, "8.2", "8.6", "9"), PER_T),
            Given("x2", "Paxtaga xarajat", _pick(r, "21", "22", "23.5"), "mln so‘m/ga"),
        ],
        steps=[
            Step("d1", "Bug‘doydan daromad", "h1 * p1", "mln so‘m/ga"),
            Step("f1", "Bug‘doydan foyda", "d1 - x1", "mln so‘m/ga", True),
            Step("r1", "Bug‘doy rentabelligi", "f1 / x1 * 100", "%", True),
            Step("d2", "Paxtadan daromad", "h2 * p2", "mln so‘m/ga"),
            Step("f2", "Paxtadan foyda", "d2 - x2", "mln so‘m/ga", True),
            Step("r2", "Paxta rentabelligi", "f2 / x2 * 100", "%", True),
        ],
        conclusion=conclusion,
        source="paxta",
    )


def milk_price_shock(r: random.Random) -> Problem:
    cost, price = _pick(r, 4600, 4800, 5000), _pick(r, 5800, 6000, 6200)
    return Problem(
        title="Sut rentabelligi: ozuqa qimmatlashsa nima bo‘ladi",
        situation=(
            "Xo‘jalik sutni shartnoma narxida sotadi. Ozuqa narxi oshdi, sotish narxi va boshqa xarajatlar "
            "o‘zgarmadi."
        ),
        given=[
            Given("sut", "Sotilgan sut", _pick(r, 150, 180, 200, 240), "t"),
            Given("narx", "Sotish narxi", price / 1000, PER_T),
            Given("tannarx", "Boshlang‘ich tannarx", cost / 1000, PER_T),
            Given("ulush", "Tannarxdagi ozuqa ulushi", _pick(r, 55, 60, 65), "%"),
            Given("osish", "Ozuqa narxining oshishi", _pick(r, 10, 15, 20), "%"),
        ],
        steps=[
            Step("r0", "Boshlang‘ich rentabellik", "(narx - tannarx) / tannarx * 100", "%", True),
            Step("t_osish", "Tannarxning o‘sishi", "ulush * osish / 100", "%", True),
            Step("t1", "Yangi tannarx", "tannarx * (1 + t_osish / 100)", PER_T, True),
            Step("r1", "Yangi rentabellik", "(narx - t1) / t1 * 100", "%", True),
            Step("f", "Foydaning o‘zgarishi", "sut * (tannarx - t1)", MLN, True),
        ],
        conclusion=lambda v: (
            f"Ozuqa narxi {show(v['osish'])}% oshganda tannarx {show(v['t_osish'])}% o‘sadi, rentabellik esa "
            f"{show(v['r0'])}% dan {show(v['r1'])}% ga tushadi."
        ),
        source="sut",
    )


def greenhouse_target_profit(r: random.Random) -> Problem:
    variable = _pick(r, "2.4", "2.6", "2.8")
    fixed = _pick(r, 180, 200, 240)
    return Problem(
        title="Issiqxona: zararsizlik hajmi va maqsadli foyda",
        situation="Issiqxona pomidor yetishtiradi va hammasini bir xil narxda sotadi.",
        given=[
            Given("doimiy", "Yillik doimiy xarajat", fixed, MLN),
            Given("ozgaruvchan", "1 tonnaga o‘zgaruvchan xarajat", variable, PER_T),
            Given("narx", "Sotish narxi", variable + _pick(r, "1.6", "2", "2.4"), PER_T),
            Given("maqsad", "Ko‘zlangan foyda", _pick(r, 80, 100, 120), MLN),
            Given("hajm", "Rejadagi sotish hajmi", _pick(r, 200, 220, 250), "t"),
        ],
        steps=[
            Step("marja", "1 tonnadan qoplash summasi", "narx - ozgaruvchan", PER_T, True),
            Step("nuqta", "Zararsizlik hajmi", "doimiy / marja", "t", True),
            Step("kerak", "Ko‘zlangan foyda uchun hajm", "(doimiy + maqsad) / marja", "t", True),
            Step("foyda", "Rejadagi hajmda foyda", "hajm * marja - doimiy", MLN, True),
            Step("tannarx", "Rejadagi hajmda 1 tonna tannarxi", "doimiy / hajm + ozgaruvchan", PER_T, True),
        ],
        conclusion=lambda v: (
            f"{show(v['nuqta'])} t dan kam sotilsa, xo‘jalik zarar ko‘radi. Rejadagi {show(v['hajm'])} t "
            + (
                "ko‘zlangan foydani ta’minlaydi."
                if v["foyda"] >= v["maqsad"]
                else "ko‘zlangan foydaga yetmaydi."
            )
        ),
    )


Maker = Callable[[random.Random], Problem]


def _arc(a: str, b: str) -> str:
    """Change in percent of the middle of the two values: the same in both directions."""
    return f"({b} - {a}) / (({a} + {b}) / 2) * 100"


def price_elasticity(r: random.Random) -> Problem:
    name, p0 = r.choice([("tovuq go‘shti", 40000), ("olma", 12000), ("guruch", 18000), ("pomidor", 8000)])
    q0, rise = _pick(r, 100, 150, 200), _pick(r, 10, 20)
    fall = rise * _pick(r, "0.4", "0.6", "1.5", "1.8")
    return Problem(
        title=f"Talabning narx bo‘yicha elastikligi: {name}",
        situation=(
            f"Dehqon bozorida {name} narxi oshgach, oylik sotuv kamaydi. Boshqa sharoit o‘zgarmadi. Foizli "
            "o‘zgarishlar o‘rta nuqta usulida, ya’ni ikki qiymatning o‘rtachasiga nisbatan topiladi."
        ),
        given=[
            Given("p0", "Narx, oldin", F(p0), "so‘m/kg"),
            Given("p1", "Narx, keyin", p0 * (1 + rise / 100), "so‘m/kg"),
            Given("q0", "Oylik sotuv, oldin", q0, "t"),
            Given("q1", "Oylik sotuv, keyin", q0 * (1 - fall / 100), "t"),
        ],
        steps=[
            Step("dq", "Talab miqdorining o‘zgarishi", _arc("q0", "q1"), "%", True),
            Step("dp", "Narxning o‘zgarishi", _arc("p0", "p1"), "%", True),
            Step("e", "Talabning narx bo‘yicha elastikligi", "dq / dp", "", True),
            Step("t0", "Tushum, oldin", "p0 * q0 / 1000", MLN),
            Step("t1", "Tushum, keyin", "p1 * q1 / 1000", MLN),
            Step("dt", "Tushumning o‘zgarishi", "t1 - t0", MLN, True),
        ],
        conclusion=lambda v: (
            f"Elastiklik moduli {show(abs(v['e']))}: talab "
            + (
                "elastik. Narx oshganda tushum kamaygan, sotuvchiga narxni oshirish foyda bermaydi."
                if abs(v["e"]) > 1
                else "noelastik. Xaridorlar narxga kam sezgir, narx oshganda tushum ham oshgan."
                if abs(v["e"]) < 1
                else "birlik elastiklikka ega, tushum o‘zgarmagan."
            )
        ),
    )


def income_elasticity(r: random.Random) -> Problem:
    i0 = _pick(r, 6, 8, 10)
    q0, q1 = r.choice([(5, 7), (4, 6), (10, 11), (8, 9)])
    name = "mol go‘shti" if q0 < 8 else "sabzavot"
    return Problem(
        title=f"Talabning daromad bo‘yicha elastikligi: {name}",
        situation=(
            f"Oila daromadi oshgach, oylik {name} iste’moli ham o‘zgardi. Narxlar o‘zgarmadi. Foizli "
            "o‘zgarishlar o‘rta nuqta usulida topiladi."
        ),
        given=[
            Given("i0", "Oila daromadi, oldin", i0, "mln so‘m/oy"),
            Given("i1", "Oila daromadi, keyin", i0 * _pick(r, "1.2", "1.25"), "mln so‘m/oy"),
            Given("q0", "Iste’mol, oldin", F(q0), "kg/oy"),
            Given("q1", "Iste’mol, keyin", F(q1), "kg/oy"),
        ],
        steps=[
            Step("dq", "Iste’molning o‘zgarishi", _arc("q0", "q1"), "%", True),
            Step("di", "Daromadning o‘zgarishi", _arc("i0", "i1"), "%", True),
            Step("e", "Talabning daromad bo‘yicha elastikligi", "dq / di", "", True),
        ],
        conclusion=lambda v: (
            f"Koeffitsient {show(v['e'])}, musbat: bu normal tovar. "
            + (
                "U birdan katta: iste’mol daromaddan tezroq o‘sadi."
                if v["e"] > 1
                else "U birdan kichik: iste’mol daromaddan sekinroq o‘sadi, bu zarur tovarlarga xos."
            )
        ),
    )


def cross_elasticity(r: random.Random) -> Problem:
    substitute = r.random() < 0.5
    first, second = ("Mol go‘shti", "tovuq go‘shti") if substitute else ("Choy", "shakar")
    p0 = _pick(r, 90000, 100000) if substitute else _pick(r, 50000, 60000)
    q0 = _pick(r, 40, 50, 80)
    q1 = q0 * (_pick(r, "1.05", "1.08") if substitute else _pick(r, "0.94", "0.96"))
    return Problem(
        title=f"Kesishgan elastiklik: {first.lower()} va {second}",
        situation=(
            f"{first} narxi oshdi, {second} narxi o‘zgarmadi. Do‘konlar tarmog‘ida {second} sotuvi qanday "
            "o‘zgargani kuzatildi. Foizli o‘zgarishlar o‘rta nuqta usulida topiladi."
        ),
        given=[
            Given("p0", f"{first} narxi, oldin", p0, "so‘m/kg"),
            Given("p1", f"{first} narxi, keyin", p0 * _pick(r, "1.1", "1.2"), "so‘m/kg"),
            Given("q0", f"Oylik {second} sotuvi, oldin", q0, "t"),
            Given("q1", f"Oylik {second} sotuvi, keyin", q1, "t"),
        ],
        steps=[
            Step("dq", f"{second.capitalize()} sotuvining o‘zgarishi", _arc("q0", "q1"), "%", True),
            Step("dp", f"{first} narxining o‘zgarishi", _arc("p0", "p1"), "%", True),
            Step("e", "Kesishgan elastiklik", "dq / dp", "", True),
        ],
        conclusion=lambda v: (
            f"Koeffitsient {show(v['e'])}, "
            + (
                "musbat: tovarlar bir-birining o‘rnini bosadi."
                if v["e"] > 0
                else "manfiy: tovarlar bir-birini to‘ldiradi."
            )
        ),
    )


def good_harvest(r: random.Random) -> Problem:
    name, p0 = r.choice([("kartoshka", 5000), ("piyoz", 3000), ("sabzi", 4000)])
    return Problem(
        title=f"Mo‘l hosil va narx: {name}",
        situation=(
            f"Hosil mo‘l bo‘lib, bozorga chiqadigan {name} hajmi oshdi. Hammasi sotilishi uchun narx qancha "
            "pasayishi kerakligini toping. Hisobda nuqtaviy elastiklik ishlatiladi."
        ),
        given=[
            Given("q0", "Oylik sotuv, oldin", _pick(r, 200, 300, 400), "t"),
            Given("dq", "Sotuv hajmining oshishi", _pick(r, 4, 6, 8), "%"),
            Given("p0", "Narx, oldin", F(p0), "so‘m/kg"),
            Given("e", "Talabning narx bo‘yicha elastikligi", _pick(r, "-0.4", "-0.5", "-0.8"), ""),
        ],
        steps=[
            Step("dp", "Narxning zarur o‘zgarishi", "dq / e", "%", True),
            Step("p1", "Yangi narx", "p0 * (1 + dp / 100)", "so‘m/kg", True),
            Step("t0", "Tushum, oldin", "p0 * q0 / 1000", MLN),
            Step("t1", "Tushum, keyin", "p1 * q0 * (1 + dq / 100) / 1000", MLN),
            Step("dt", "Tushumning o‘zgarishi", "t1 - t0", MLN, True),
        ],
        conclusion=lambda v: (
            f"Talab noelastik bo‘lgani uchun narx hajmdan ko‘proq o‘zgaradi: hajm {show(v['dq'])}% oshganda "
            f"narx {show(-v['dp'])}% pasayadi va dehqonlar tushumi {show(-v['dt'])} mln so‘mga kamayadi."
        ),
    )


TOPICS: dict[str, tuple[str, dict[str, Maker]]] = {
    "tannarx": (
        "Mahsulot tannarxi",
        {
            "wheat_with_straw": wheat_with_straw,
            "milk_and_calves": milk_and_calves,
            "cotton_factors": cotton_factors,
            "potato_break_even": potato_break_even,
            "tomato_full_cost": tomato_full_cost,
            "grain_and_waste": grain_and_waste,
        },
    ),
    "rentabellik": (
        "Rentabellik",
        {
            "tomato_full_cost": tomato_full_cost,
            "crops_compared": crops_compared,
            "milk_price_shock": milk_price_shock,
        },
    ),
    "zararsizlik": (
        "Zararsizlik nuqtasi",
        {"potato_break_even": potato_break_even, "greenhouse_target_profit": greenhouse_target_profit},
    ),
    "elastiklik": (
        "Talab elastikligi",
        {
            "price_elasticity": price_elasticity,
            "income_elasticity": income_elasticity,
            "good_harvest": good_harvest,
            "cross_elasticity": cross_elasticity,
        },
    ),
}


def make(topic: str, count: int, r: random.Random, used: list[str] | None = None) -> list[Problem]:
    """`count` problems of different types; types already given in this conversation come last."""
    makers = TOPICS[topic][1]
    order = sorted(makers, key=lambda k: k in (used or []))  # stable: the order above, unused first
    out = []
    for i in range(count):
        kind = order[i % len(order)]
        p = makers[kind](r)
        p.kind = kind
        out.append(p)
    return out
