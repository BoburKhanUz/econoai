"""Deterministic check of what an AI text says about computed test results and coefficients (N-2, N-5).

The number check (`numbers.py`) proves that every number in a text is real; it cannot see a real number put
into a wrong sentence. This check reads the sentences that name a computed test or coefficient and compares
the claim with the computation:

- test verdict: «H0 rad etildi» / «H0 rad etilmadi» against the computed conclusion (diagnostics table,
  Hausman test, the DiD pre-trend test);
- inverted H0: the alternative hypothesis written as H0 (seen on the real model: «gomoskedastik emasligi
  haqidagi H0» for Breusch–Pagan, whose H0 is homoskedasticity);
- coefficient significance: a coefficient with p ≥ 0.05 described as an established effect («ijobiy ta’sir
  kuzatiladi») or as «ahamiyatli», and a coefficient with p < 0.05 described as «ahamiyatsiz»;
- tool-specific (sections below): Johansen ranks and warnings, the Engle–Granger verdict and its coefficients
  without standard errors, the DiD effect (sign, confidence interval) and parallel trends, FEVD shares
  (largest share, wrong pair, wrong period), one VAR lag coefficient; a p-value written negative or above 1.

Only sentences that name the test or the variable are judged, and only by fixed word patterns: a sentence the
patterns do not understand is left alone (no finding), so the check can miss a wrong sentence but should not
flag a correct one. Every finding names the sentence, the claim and the computed value.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.analysis.diagnostics import ALPHA, H1_WORDING, TEST_FINDINGS
from app.analysis.did import DID_TERM
from app.analysis.numbers import (
    _matches,
    allowed_from_texts,
    extract_numbers,
    fractions_as_percent,
    impossible_probabilities,
    normalize_latex,
    shown_matches,
)
from app.analysis.periods import Period
from app.analysis.types import AnalysisResult, result_numbers

_APOSTROPHES = str.maketrans({c: "'" for c in "‘’ʻʼ`´"})

# Verdict words. "rad etilmadi" must be tested before "rad etildi" (the second is a prefix-free match anyway
# because "etil" is followed by "ma").
_KEPT = re.compile(r"rad\s+etil(?:ma(?:di|ydi|gan|sligi|ganligi)|mas)|rad\s+eta\s+olma|rad\s+qilinma")
_REJECTED = re.compile(r"rad\s+etil(?:di|adi|gan|ishi|ganligi)\b|rad\s+qilin(?:di|adi)\b")
_H0 = re.compile(r"\bh0\b|\bh₀|nol\s+gipotez")
_BEFORE_H0 = re.compile(r"(?:haqidagi|degan|deb\s+hisoblovchi|ta'kidlovchi)\s*[«\"]?\s*$")
H0_WINDOW = 90
INVERTED = "H0 teskari ifodalangan (muqobil gipoteza H0 deb yozilgan)"

_INSIGNIFICANT = re.compile(
    r"ahamiyatsiz|ahamiyatli\s+emas|ahamiyatga\s+ega\s+emas|ahamiyatli\s+bo'lmagan|tasdiqlanma(?:di|gan)"
    r"|ahamiyatli\s+(?:bo'lmasa|hisoblanmasa)(?:\s*-\s*da|\s+ham)(?!\w)"
    r"|ishonchli\s+emas|p\s*(?:≥|>=|>)\s*0[.,]05"
)
# «muhim/katta ahamiyatga ega» means "is important", not statistical significance (seen in the final run);
# so does «nazariy va amaliy ahamiyatga ega» (RTX 3060 run at 08b7da5, recommendations: «… 5% darajada
# ahamiyati tasdiqlanmagan (p = 0.0738517), shuning uchun … chora-tadbirlari nazariy va amaliy ahamiyatga ega
# bo'lishi kerak»).
_NOT_STATISTICAL = r"(?<!muhim )(?<!katta )(?<!amaliy )(?<!nazariy )"
_SIGNIFICANT = re.compile(
    r"(?<![a-z'])" + _NOT_STATISTICAL + r"ahamiyatli(?!\s+(?:emas|bo'lmagan))"
    r"|" + _NOT_STATISTICAL + r"ahamiyatga\s+ega(?!\s+emas)"
)
# A significance word negated by what follows it within a few words (N-2/N-5 after-run, real model):
# «… 5% darajada ahamiyatli hisoblanmaydi», «… qat'iy ahamiyatga ega dalil keltirish qiyin»,
# «… ahamiyatli ta'sirini 5% dalilida ko'rsatishga yetarli emas» (RTX 3060 run, 2026-12-23: the negation is
# the 6th word and «5%» is not a word). The words may carry digits and signs but the search stops at a
# clause boundary (punctuation or a contrasting conjunction), so «ahamiyatli, ammo ta'siri katta emas» and
# «ahamiyatli va bu tasodif emas» stay claims.
# A word is any non-space run («5%», «(p», «0,42)») not ending in clause punctuation.
_CLAUSE_WORD = r"(?!(?:ammo|lekin|biroq|va|esa|bo'lib)\b)\S*[^\s,;:]"
# «ko'rsatmasligi aniqlandi» is a negation too (real model, 2026-12-25 panel rewrite: «Investitsiyalar va
# Mehnat ulushi YHMga ahamiyatli ta'sir ko'rsatmasligi aniqlandi» was flagged as «ahamiyatli»).
# So is «ahamiyatli bo'lmasa-da» ("although not significant"; demo regression, 2026-12-27).
_NEGATED_AFTER = re.compile(
    r"[^\w,;:]*(?:" + _CLAUSE_WORD + r"\s+){0,6}?"
    r"(?:qiyin|mushkul|emas\b|yo'q\b|[\w']+ma(?:ydi|gan|di|sa|sligi\w*|slik\w*)\b)"
)
# Panel results name several models; a sentence about a model other than the chosen one («pooled modelda
# … ahamiyatga ega (p = 3.41e-07)») is not about the chosen model's coefficient.
_MODELS = {
    "pooled": re.compile(r"\bpooled\b|\bols\b|birlashtirilgan"),
    "fe": re.compile(r"\bfe\b|fixed\s+effect|qat'iy\s+(?:ta'sir|effekt)|belgilangan\s+effekt"),
    "re": re.compile(r"\bre\b|random\s+effect|tasodifiy\s+(?:ta'sir|effekt)"),
}
_EFFECT = re.compile(
    r"(?:ijobiy|salbiy|musbat|manfiy|kuchli|sezilarli)\s+(?:\w+\s+){0,2}?"
    r"(?:ta'sir|bog'liqlik|bog'lanish|aloqa)\w*\s+(?:\w+\s+)?(?:(?:kuzatil|aniqlan|ko'rsat|tasdiqlan"
    r"|isbotlan)(?!ma)|mavjud|bor\b)"
    r"|\b(?:oshiradi|kamaytiradi|ta'sir\s+qiladi|ta'sir\s+ko'rsatadi)\b"
)
# Words that make an effect sentence about an insignificant coefficient a hedged one (not a claim).
_HEDGE = re.compile(
    r"ahamiyatsiz|ahamiyatli\s+emas|ahamiyatga\s+ega\s+emas|tasdiqlanmadi|aniqlanmadi|kuzatilmadi|mumkin"
    r"|ehtimol|taxmin|ishonchli\s+emas|yo'nalish|emas\b|yo'q\b|asos\s+bermaydi|xulosa\s+qilib\s+bo'lmaydi"
    r"|rad\s+etilma|\w+ma(?:ydi|di|gan)\b"
)
# A finding followed by these words is not stated as a finding («avtokorrelyatsiya bor bo‘lishi mumkin»).
# («bo'lishi mumkin»: a word may carry the apostrophe.)
_FINDING_HEDGE = re.compile(r"^\W*(?:[\w']+\s+){0,2}?(?:mumkin|ehtimol|deb\s+(?:aytib|xulosa))")
WRONG_FINDING = "test xulosasi teskari ifodalangan"
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_INTERCEPT = {"const", "intercept", "_cons"}
# The property a diagnostic test is about, as the model names it instead of the test («gomoskedastiklik va
# normallikning H0 gipotezalari rad etilmadi»).
TEST_ALIASES = {
    "Breusch–Pagan": ["gomoskedastik", "geteroskedastik"],
    "Jarque–Bera": ["normallik", "normal taqsim"],
    "Ljung–Box": ["avtokorrelyatsiya"],
}


# LaTeX the local model writes for variable names despite the prompt (seen with gemma4:e4b):
# "$\\text{ln\\_Investitsiya}$" must still name the term ln_Investitsiya.
_LATEX_WRAP = re.compile(r"\\(?:text|textrm|mathrm|mathit|operatorname)\s*\{([^{}]*)\}")


def _norm(text: str) -> str:
    text = _LATEX_WRAP.sub(r"\1", text.replace("\\_", "_")).replace("$", "")
    return text.translate(_APOSTROPHES).lower()


@dataclass
class _Fact:
    kind: str  # "test" | "coef" | "state" (VAR stability, Johansen rank)
    label: str
    mention: re.Pattern[str]
    rejected: bool  # test: H0 rejected at ALPHA; coef: significant at ALPHA
    p: float
    h1: re.Pattern[str] | None = None
    findings: tuple[re.Pattern[str], re.Pattern[str]] | None = None  # (H1 holds, H0 holds); state: (yes, no)
    value: float | None = None  # coef: the estimate (its sign goes into the rewrite hint)


@dataclass
class ClaimCheck:
    checked: int = 0  # sentences that name a computed test or coefficient
    contradictions: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"checked": self.checked, "contradictions": self.contradictions}


def _words_pattern(words: list[str], abbrev: str | None = None) -> re.Pattern[str]:
    alts = [re.escape(_norm(w)).replace(r"\ ", r"\s+") + r"\w*" for w in words]
    if abbrev:
        alts.append(re.escape(abbrev.lower()))
    return re.compile(r"(?<![\w])(?:" + "|".join(alts) + r")(?![\w])")


def _test_facts(r: AnalysisResult) -> list[_Fact]:
    facts: list[_Fact] = []
    for t in r.tables:
        if t.name == "diagnostics":
            for row in t.rows:
                name, p, conclusion = str(row[0]), row[3], str(row[4])
                label = name.split(" (")[0]
                parts = [w for w in re.split(r"[–\-\s]+", label) if len(w) >= 3]
                abbrev = "".join(w[0] for w in parts).upper() if len(parts) >= 2 else None
                h1 = H1_WORDING.get(name)
                found = TEST_FINDINGS.get(name)
                facts.append(
                    _Fact(
                        "test",
                        label,
                        _words_pattern(parts + TEST_ALIASES.get(label, []), abbrev),
                        conclusion.startswith("H0 rad etildi"),
                        float(p),
                        re.compile(h1) if h1 else None,
                        (re.compile(found[0]), re.compile(found[1])) if found else None,
                    )
                )
        elif t.name == "hausman" and t.rows and t.rows[0][2] is not None:
            p = float(t.rows[0][2])
            facts.append(_Fact("test", "Hausman", _words_pattern(["Hausman"]), p < ALPHA, p))
        elif t.name == "pre_trend" and t.rows and isinstance(t.rows[0][3], int | float):
            p = float(t.rows[0][3])
            facts.append(
                _Fact("test", PRE_TREND, _PRE_TREND_MENTION, p < ALPHA, p, _PRE_TREND_H1, _PRE_TREND_FINDINGS)
            )
    return facts


# DiD pre-period test (`did.py` `pre_trend`: H0 — the trends of both groups were the same before the policy).
# Real model, 2026-12-25 (tools branch planner check, run 5): «H0: oldingi davrlarda trendlar bir xil, rad
# etildi.» with p = 0.3256 (not rejected); the next sentence said «… H0 rad etilmadi» and the paragraph rule
# missed the pair. The test is named by the parallel trends, «trendlar bir xil» or the differential trend;
# «parallel trendlar sharti bajarilgan» is the H0 finding, «farqli trend aniqlandi» the H1 finding.
PRE_TREND = "Parallel trendlar (oldingi davr testi)"
_PRE_TREND_MENTION = re.compile(
    r"paral+el\s+trend\w*|trendlar\w*\s+bir\s+xil|farqli\s+(?:chiziqli\s+)?trend\w*|pre[\s-]?trend\w*"
    r"|oldingi\s+(?:davr\w*\s+)?trend\w*"
)
_PRE_TREND_H1 = re.compile(r"trendlar\w*\s+(?:bir\s+xil\s+emas|farq\s+qiladi|har\s+xil)")
_PRE_TREND_FINDINGS = (
    re.compile(
        r"trendlar\w*\s+(?:\S+\s+){0,2}?farq\s+qil(?:adi|gan|ishi)(?![\w'])"
        r"|farqli\s+(?:chiziqli\s+)?trend\w*\s+(?:\S+\s+){0,2}?(?:aniqlandi|mavjud|bor"
        r"|kuzatildi)(?![\w'])(?!\s+emas)"
        r"|parallel\s+trend\w*\s+(?:\S+\s+){0,3}?(?:bajarilma|buzil)\w*"
    ),
    re.compile(
        r"parallel\s+trend\w*\s+(?:\S+\s+){0,3}?(?:bajarilgan|bajariladi|bajarildi|tasdiqlan(?:di|gan)"
        r"|saqlan(?:gan|adi|di)|isbotlan(?:di|gan))(?![\w'])"
        r"|farqli\s+(?:chiziqli\s+)?trend\w*\s+(?:\S+\s+){0,2}?(?:aniqlanmadi|aniqlanmagan|yo'q|kuzatilmadi"
        r"|mavjud\s+emas)(?![\w'])"
    ),
)


def _coef_facts(r: AnalysisResult) -> list[_Fact]:
    preferred = r.summary.get("preferred_model")
    names = ["coefficients", f"coefficients_{preferred}"] if preferred else ["coefficients"]
    table = next((t for n in names for t in r.tables if t.name == n), None)
    if table is None:
        return []
    terms = [(str(row[0]), row[4], row[1]) for row in table.rows if str(row[0]).lower() not in _INTERCEPT]
    stems = [re.sub(r"^(?:ln|log)_", "", term) for term, _, _ in terms]
    facts: list[_Fact] = []
    for (term, p, coef), stem in zip(terms, stems, strict=True):
        if p is None:
            continue
        words = [term, term.replace("_", " ")]
        if stem != term and len(stem) >= 5 and stems.count(stem) == 1:
            words.append(stem.replace("_", " "))
        alts = [re.escape(_norm(w)) + r"\w*" for w in dict.fromkeys(words)]
        if r.tool == "did" and term == DID_TERM:
            alts.append(_DID_ALIASES)
        elif r.tool == "did" and re.fullmatch(r"[^\W\d_]+", term):
            # a group or period column named by a plain word («tajriba», «keyin») is everyday Uzbek: the
            # term is meant only when its coefficient is named («tajriba koeffitsiyenti …»)
            alts = [a + r"\s+(?:\S+\s+)?koeffits" for a in alts]
        mention = re.compile(r"(?<![\w])(?:" + "|".join(alts) + r")")
        value = float(coef) if isinstance(coef, int | float) else None
        facts.append(_Fact("coef", term, mention, float(p) < ALPHA, float(p), value=value))
    return facts


# VAR stability and the Johansen rank are stated as properties («VAR barqaror», «kointegratsiya mavjud»), not
# as H0 verdicts; a sentence saying the opposite of the computed property is a contradiction. Conditional
# sentences («agar … kointegratsiyalangan bo‘lsa») and the H0 wording itself are not claims.
_STABLE_MENTION = re.compile(r"(?<![\w])(?:no|be)?(?:barqaror|stabil)\w*")
_STABLE_TOPIC = re.compile(r"\bvar\b|model|ildiz|tizim")
_STABLE_NO = re.compile(
    r"(?<![\w])(?:barqaror|stabil)\w*\s+emas|(?<![\w])(?:nobarqaror|nostabil|beqaror)\w*"
    r"|barqarorlik\s+sharti\s+bajarilma"
)
_STABLE_YES = re.compile(
    r"(?<![\w])(?:barqaror|stabil)(?:dir|dur|ligi\s+(?:tasdiqlandi|ta'minlangan))?(?![\w])(?!\s+emas)"
    r"|barqarorlik\s+sharti\s+bajariladi"
)
_COINT_MENTION = re.compile(r"kointegrats\w*")
_COINT_NO = re.compile(
    r"kointegrats\w*\s+(?:\S+\s+){0,3}?(?:yo'q|aniqlanmadi|topilmadi|kuzatilmadi|mavjud\s+emas|emas)(?![\w])"
    r"|kointegratsiyalanmagan"
)
_COINT_YES = re.compile(
    r"kointegrats\w*\s+(?:\S+\s+){0,3}?(?:mavjud|bor|aniqlandi|topildi|tasdiqlandi)(?![\w])(?!\s+emas)"
    r"|kointegratsiyalangan(?![\w])(?!\s+emas)"
)
_CONDITIONAL = re.compile(r"\bagar\b|bo'lsa\b")
_STATE_HEDGE = re.compile(r"^\W*(?:[\w']+\s+){0,2}?(?:mumkin|ehtimol)")


def _state_facts(r: AnalysisResult) -> list[_Fact]:
    facts: list[_Fact] = []
    stability = r.summary.get("stability")
    if r.tool in ("var", "irf") and stability in ("barqaror", "barqaror emas"):
        facts.append(
            _Fact(
                "state",
                "VAR barqarorligi",
                _STABLE_MENTION,
                stability == "barqaror",
                float(r.summary.get("max_modulus") or 0.0),
                findings=(_STABLE_YES, _STABLE_NO),
            )
        )
    rank, k = (
        r.summary.get("rank_trace"),
        len(next((t.rows for t in r.tables if t.name == "johansen_trace"), [])),
    )
    if r.tool == "cointegration" and isinstance(rank, int) and 0 <= rank < k:
        facts.append(
            _Fact(
                "state",
                "Kointegratsiya (Johansen)",
                _COINT_MENTION,
                rank > 0,
                float(rank),
                findings=(_COINT_YES, _COINT_NO),
            )
        )
    return facts


def _states(f: _Fact, seg: str) -> tuple[bool, bool]:
    yes, no = f.findings or (None, None)

    def said(pattern: re.Pattern[str]) -> bool:
        return any(
            not _STATE_HEDGE.search(seg[m.end() :]) and not _in_h0_text(seg, m.start())
            for m in pattern.finditer(seg)
        )

    return said(yes), said(no)


def _judge_state(f: _Fact, seg: str) -> tuple[str, str] | None:
    if _CONDITIONAL.search(seg) or (f.label.startswith("VAR") and not _STABLE_TOPIC.search(seg)):
        return None
    said_yes, said_no = _states(f, seg)
    if said_yes == said_no:
        return None
    if f.label.startswith("VAR"):
        computed = (
            f"barqaror (eng katta ildiz moduli {f.p:.4g} < 1)"
            if f.rejected
            else f"barqaror emas (eng katta ildiz moduli {f.p:.4g} ≥ 1)"
        )
        if said_yes and not f.rejected:
            return "barqaror deb yozilgan", computed
        if said_no and f.rejected:
            return "barqaror emas deb yozilgan", computed
        return None
    computed = f"trace testi bo‘yicha rang {int(f.p)}" + (
        "" if f.rejected else " — kointegratsiya aniqlanmadi"
    )
    if said_yes and not f.rejected:
        return "kointegratsiya bor deb yozilgan", computed
    if said_no and f.rejected:
        return "kointegratsiya yo‘q deb yozilgan", computed
    return None


def _segments(sentence: str, facts: list[_Fact]) -> list[tuple[_Fact, str, str]]:
    """The part of a sentence that speaks about each named fact: the whole sentence when it names one fact,
    otherwise from each mention to the next mention of another fact. Each part comes with its tail (from its
    start to the end of the sentence), where a test's conclusion may follow («…H0 rad etilmadi, ya’ni
    gomoskedastiklik va normallik aniqlanmadi» names both tests before either conclusion)."""
    hits = sorted((m.start(), i) for i, f in enumerate(facts) for m in f.mention.finditer(sentence))
    named = list(dict.fromkeys(i for _, i in hits))
    if len(named) == 1:
        return [(facts[named[0]], sentence, sentence)]
    out: list[tuple[_Fact, str, str]] = []
    for k, (start, i) in enumerate(hits):
        if k and hits[k - 1][1] == i:
            continue
        end = next((s for s, j in hits[k + 1 :] if j != i), len(sentence))
        out.append((facts[i], sentence[start:end], sentence[start:]))
    return out


def _inverted_h0(seg: str, h1: re.Pattern[str]) -> bool:
    for m in _H0.finditer(seg):
        after = seg[m.end() : m.end() + H0_WINDOW]
        cut = re.search(r"rad\s+et|\bp\s*[=<>≥]", after)
        if cut:
            after = after[: cut.start()]
        before = seg[max(0, m.start() - H0_WINDOW) : m.start()]
        if h1.search(after) or (_BEFORE_H0.search(before) and h1.search(before)):
            return True
    return False


def _in_h0_text(s: str, pos: int) -> bool:
    """True when `pos` lies in the wording of H0 itself («H0: qoldiqlarda avtokorrelyatsiya yo‘q»)."""
    before = s[max(0, pos - H0_WINDOW) : pos]
    h0 = list(_H0.finditer(before))
    return bool(h0) and not re.search(r"rad\s+et|ya'ni", before[h0[-1].end() :])


def _wrong_finding(f: _Fact, tail: str) -> bool:
    if f.findings is None:
        return False
    pattern = f.findings[1] if f.rejected else f.findings[0]
    for m in pattern.finditer(tail):
        if not _FINDING_HEDGE.search(tail[m.end() :]) and not _in_h0_text(tail, m.start()):
            return True
    return False


def _judge(f: _Fact, seg: str, tail: str) -> tuple[str, str] | None:
    """(claim, computed) when the segment contradicts the fact, else None."""
    if f.kind == "state":
        return _judge_state(f, seg)
    if f.kind == "test":
        kept, rejected = bool(_KEPT.search(seg)), bool(_REJECTED.search(seg))
        if kept != rejected:
            if rejected and not f.rejected:
                return "H0 rad etildi", f"H0 rad etilmadi (p = {f.p:.4g})"
            if kept and f.rejected:
                return "H0 rad etilmadi", f"H0 rad etildi (p = {f.p:.4g})"
        if f.h1 is not None and _inverted_h0(seg, f.h1):
            return INVERTED, "H0 natijadagi «H0: …» izohida"
        if _wrong_finding(f, tail):
            verdict = "H0 rad etildi" if f.rejected else "H0 rad etilmadi"
            return WRONG_FINDING, f"{verdict} (p = {f.p:.4g})"
        return None
    if f.rejected:
        if _INSIGNIFICANT.search(seg):
            return "ahamiyatsiz", f"p = {f.p:.4g} < {ALPHA}: 5% darajada ahamiyatli"
        return None
    significant = any(not _NEGATED_AFTER.match(seg, m.end()) for m in _SIGNIFICANT.finditer(seg))
    if significant and not _INSIGNIFICANT.search(seg):
        return "ahamiyatli", f"p = {f.p:.4g} ≥ {ALPHA}: 5% darajada ahamiyatsiz"
    if _EFFECT.search(seg) and not _HEDGE.search(seg):
        return "ta’sir aniqlangan deb yozilgan", f"p = {f.p:.4g} ≥ {ALPHA}: 5% darajada ahamiyatsiz"
    return None


def _fix(f: _Fact, claim: str, computed: str) -> str:
    """A concrete correction for the rewrite request (N-3): the draft's wrong sentence often survived a
    rewrite that was only told what is wrong (demo panel, 2026-12-24: «Investitsiyalar YHMga ijobiy
    bog‘liqlikni ko‘rsatadi» with p = 0.07385 stayed in the conclusion), so the model is also told what to
    write."""
    if f.kind == "coef":
        if f.rejected:
            return f"«{f.label}» koeffitsiyentini 5% darajada ahamiyatli deb yozing (p = {f.p:.4g})."
        sign = ""
        if f.value is not None and f.value != 0:
            sign = " musbat" if f.value > 0 else " manfiy"
        return (
            f"«{f.label}» haqida ta’sir, bog‘liqlik yoki ahamiyat aniqlangan deb yozmang — yakuniy xulosa "
            f"gapida ham. Masalan: «{f.label} koeffitsiyenti{sign}, lekin 5% darajada ahamiyatsiz "
            f"(p = {f.p:.4g}): ta’sir statistik jihatdan tasdiqlanmadi»."
        )
    if f.kind == "test":
        if claim == INVERTED:
            return "H0 matnini natijadagi «H0: …» izohidan aynan oling."
        verdict = "H0 rad etildi" if f.rejected else "H0 rad etilmadi"
        if f.label == PRE_TREND:
            return f"Oldingi davr trend testi uchun «{verdict} (p = {f.p:.4g})» deb yozing: " + (
                "oldingi davrlarda trendlar farq qiladi — parallel trendlar farazi shubhali, δ ni "
                "ehtiyotkorlik bilan talqin qiling."
                if f.rejected
                else "farqli trend aniqlanmadi, lekin bu parallel trendlarni isbotlamaydi."
            )
        return f"«{f.label}» uchun «{verdict}» deb yozing."
    return f"Hisob natijasidagi holatni yozing: {computed}."


# --- one H0, two verdicts ----------------------------------------------------------------------------------
# Seen on the real model (VAR, 2026-12-24 probe): «ADF p-qiymati 8.8025e-05 bo‘lib, H0: birlik ildiz rad
# etilmadi, bu natija H0 rad etildi degan xulosani beradi». Two opposite verdicts are one contradiction only
# when nothing between them switches to another test, series, rank or form (a number, a column name, a test
# name, «uchun», «esa», «;» …) and they are in one clause or tied by a word that refers back («bu natija»,
# «ya’ni», «demak»). So «r ≤ 0 uchun H0 rad etildi, r ≤ 1 uchun esa rad etilmadi» and «YaIM darajada H0 rad
# etilmadi, inflyatsiyada H0 rad etildi» are not flagged. Conditional sentences (the rule itself: «p < 0.05
# bo‘lsa H0 rad etiladi, aks holda rad etilmaydi») are skipped.
SELF_CONTRADICTION = "bitta H0 uchun ham «rad etildi», ham «rad etilmadi» deb yozilgan"
_REJECTED_ANY = re.compile(_REJECTED.pattern + r"|rad\s+et(?:di|adi)\b")
_SAME_H0 = re.compile(
    r"(?<![\w'])(?:bu|bunda|ya'ni|demak|natija\w*|xulosa\w*|degan|deb|chunki|binobarin)(?![\w'])"
    r"|shuning\s+uchun|shu\s+sababli"
)
_SUBJECT_SWITCH = re.compile(
    r"\d|;|(?<![\w'])[a-z]+_\w+|(?<!shuning\s)(?<!buning\s)(?<![\w'])uchun(?![\w'])"
    r"|(?<![\w'])(?:esa|ammo|lekin|biroq|bo'yicha|holda|noto'g'ri|xato|emas|adf|kpss|trace|max|eigen\w*"
    r"|breusch|jarque|ljung|hausman|granger|johansen|durbin|daraja\w*|farq\w*|test\w*)(?![\w'])"
)
_CONDITIONAL_RULE = re.compile(r"\bagar\b|bo'lsa(?!-?da)\b|aks\s+holda")
_H_TOKEN = re.compile(r"\bh[01]\b|h[₀₁]")
_P_VALUE = re.compile(r"\bp(?:\s*-?\s*qiymat\w*)?\s*[=:]?\s*(\d+(?:[.,]\d+)?(?:e[-+\u2212]?\d+)?)(?![\w.])")


def _self_contradiction(s: str) -> tuple[str, str] | None:
    if _CONDITIONAL_RULE.search(s):
        return None
    verdicts = sorted(
        [(m.start(), m.end(), True) for m in _KEPT.finditer(s)]
        + [(m.start(), m.end(), False) for m in _REJECTED_ANY.finditer(s)]
    )
    for (_, end1, kept1), (start2, _, kept2) in zip(verdicts, verdicts[1:], strict=False):
        if kept1 == kept2:
            continue
        between = _H_TOKEN.sub(" ", s[end1:start2])
        if _SUBJECT_SWITCH.search(between):
            continue
        if re.search(r"[,(]", between) and not _SAME_H0.search(between):
            continue
        ps = {m.group(1) for m in _P_VALUE.finditer(s)}
        if len(ps) == 1:
            tok = ps.pop()
            v = float(tok.replace(",", ".").replace("\u2212", "-"))
            verdict = "< 0.05: H0 rad etiladi" if v < ALPHA else "≥ 0.05: H0 rad etilmaydi"
            return SELF_CONTRADICTION, f"matndagi p = {tok} {verdict}"
        return SELF_CONTRADICTION, "bitta H0 uchun bitta xulosa: p < 0.05 bo‘lsa rad etiladi, aks holda yo‘q"
    return None


# The same H0 with opposite verdicts in two sentences of one paragraph (DiD run, another branch, 2026-12-25:
# «H0: oldingi davrlarda trendlar bir xil, rad etildi» … later «H0 rad etilmadi» for the same pre-trend test).
# Different tests in one paragraph are common (ADF and Granger, trace r ≤ 0 and r ≤ 1, two series), so two
# sentences are tied only when
# - both write the same H0 wording («H0: <at least 3 words>») and name the same variables (identifiers such as
#   imf_PCPIPCH) — or none; or
# - the paragraph has exactly one H0 wording, the later sentence gives a bare verdict («H0 rad etilmadi»)
#   and names nothing else: no test, variable, rank, form, «esa», «teskari» … (p-values are allowed).
SAME_H0_TWICE = "bitta H0 uchun ikki gapda ham «rad etildi», ham «rad etilmadi» deb yozilgan"
_PARAGRAPH = re.compile(r"\n\s*\n")
_H0_WORDING = re.compile(r"(?:\bh0|h₀)\s*(?::|\(|—|-)\s*")
_IDENT = re.compile(r"(?<![\w'])[a-z]+_\w+")
_P_EXPR = re.compile(r"\bp(?:\s*-?\s*qiymat\w*)?\s*(?:=|<|>|≤|≥)?\s*\d+(?:[.,]\d+)?(?:e[-+\u2212]?\d+)?")
_OTHER_SUBJECT = re.compile(r"(?<![\w'])(?:teskari|qarama|boshqa|ikkinchi|keyingi|yo'nalish\w*|ham)(?![\w'])")
MIN_WORDING_WORDS = 3


def _verdict(s: str) -> bool | None:
    """True: H0 kept, False: rejected, None: no verdict or both (both is the one-sentence check's case)."""
    kept, rejected = bool(_KEPT.search(s)), bool(_REJECTED_ANY.search(s))
    return kept if kept != rejected else None


def _wording(s: str) -> str | None:
    """The H0 wording written before the verdict («h0: oldingi davrlarda trendlar bir xil, rad etildi»)."""
    m = _H0_WORDING.search(s)
    if not m:
        return None
    end = min(
        (v.start() for v in (*_KEPT.finditer(s), *_REJECTED_ANY.finditer(s)) if v.start() > m.end()),
        default=None,
    )
    if end is None:
        return None
    words = re.findall(r"[\w'≤≥<>=]+", s[m.end() : end])
    words = [w for w in words if w not in {"degan", "gipoteza", "gipotezasi", "h0", "ni", "esa"}]
    return " ".join(words) if len(words) >= MIN_WORDING_WORDS else None


def _bare(s: str) -> bool:
    rest = _H_TOKEN.sub(" ", _P_EXPR.sub(" ", s))
    return not _SUBJECT_SWITCH.search(rest) and not _OTHER_SUBJECT.search(rest) and not _H0_WORDING.search(s)


def _same_h0_findings(text: str) -> list[dict[str, str]]:
    out = []
    for para in _PARAGRAPH.split(text or ""):
        items = []
        for raw in _SENTENCE.split(para):
            s = _norm(raw.strip())
            if not s or _CONDITIONAL_RULE.search(s):
                continue
            v = _verdict(s)
            if v is not None:
                items.append((s, raw, v, _wording(s), frozenset(_IDENT.findall(s))))
        wordings = {w for _, _, _, w, _ in items if w}
        for i, (_, raw1, v1, w1, id1) in enumerate(items):
            hit = None
            for s2, raw2, v2, w2, id2 in items[i + 1 :]:
                if v2 == v1:
                    continue
                if w1 and w1 == w2 and id1 == id2:
                    hit = raw2
                elif w1 and w2 is None and len(wordings) == 1 and _bare(s2):
                    hit = raw2
                if hit:
                    break
            if hit:
                out.append(
                    {
                        "subject": "H0 xulosasi",
                        "claim": SAME_H0_TWICE,
                        "computed": f"birinchi gap: «{_quote(raw1)}»",
                        "sentence": _quote(hit),
                        "fix": SELF_CONTRADICTION_FIX,
                    }
                )
                break
    return out


SELF_CONTRADICTION_FIX = (
    "Bitta H0 uchun bitta xulosa yozing: p < 0.05 bo‘lsa «H0 rad etildi», aks holda «H0 rad etilmadi». "
    "«H0: …» dan keyin xulosani emas, gipotezaning o‘zini yozing (ADF testida H0: qatorda birlik ildiz bor)."
)


# --- warnings that undermine a conclusion (Johansen) -------------------------------------------------------
# The tool writes these into the notes; the interpretation must not state the conclusion they undermine
# without the warning (2026-12-24 probe: «uzoq muddatli muvozanat mavjud» although inflation is stationary in
# levels, ADF p = 2.32e-09, and the note says «Statsionar qator rangni sun’iy oshiradi»).
_UNDERMINING_NOTES = re.compile(r"darajada\s+statsionar\s+ko'rinadi|i\(2\)|rang\s+qatorlar\s+soniga\s+teng")
# «kointegratsiya vektori mavjud» reports the computed vector table, not the conclusion (2026-12-25 run).
_EQ_SUBJECT = (
    r"(?:kointegrats\w*+(?!\s+vektor)|muvozanat\w*"
    r"|uzoq\s+muddatli\s+(?:munosabat|bog'liqlik|bog'lanish|aloqa)\w*)"
)
_EQ_YES = re.compile(
    _EQ_SUBJECT + r"\s+(?:\S+\s+){0,3}?(?:(?:mavjud|bor|aniqlandi|topildi|tasdiqlandi)(?![\w'])(?!\s+emas)"
    r"|(?:mavjudlig|borlig)\w*\s+(?:\S+\s+){0,2}?(?:ko'rsat|aniqlan|tasdiqlan|bildir|isbotla"
    r"|dalolat)(?!ma)\w*)"
    r"|kointegratsiyalangan(?![\w'])(?!\s+emas)"
)
# («emasligi», «yo'qligi» negate too: «muvozanat mavjud emasligi aniqlandi».)
_EQ_HEDGE = re.compile(
    r"mumkin|ehtimol|shubha|ishonchsiz|ishonchli\s+emas|ehtiyot|sun'iy|emas|yo'q|bo'lmaydi"
    r"|(?<![\w'])(?:agar|aniqlanmadi|topilmadi|tasdiqlanmadi|ko'rsatmaydi)(?![\w'])"
)
_WARN_TOPIC = re.compile(r"statsionar|i\([12]\)|birlik\s+ildiz|(?<![\w'])rang\w*")
_WARN_CAVEAT = re.compile(
    r"sun'iy|ishonchsiz|ishonchli\s+emas|ehtiyot|shubha|oshir|buzil|mos\s+(?:emas|kelmaydi)|bajarilma"
    r"|noto'g'ri|cheklan|yaroqsiz|bo'lmasligi\s+mumkin|tasdiqlamaydi|asoslanmagan|zaif|qiyin"
)
_STATIONARY_MENTION = re.compile(r"statsionar|i\([12]\)|birlik\s+ildiz")
_CONCLUSION_TOPIC = re.compile(r"kointegrats|muvozanat")
WARNING_IGNORED = "uzoq muddatli muvozanat (kointegratsiya) bor deb yozilgan, ogohlantirish eslatilmagan"


def undermining_notes(r: AnalysisResult) -> list[str]:
    """Notes of a Johansen result that undermine the cointegration conclusion (stationary or I(2) levels,
    full rank)."""
    if r.tool != "cointegration":
        return []
    return [n for n in r.notes if _UNDERMINING_NOTES.search(_norm(n))]


# Notes that warn (shown to the model as warnings, ahead of the result); the rest of the notes describe the
# method. Matched on the normalized note text.
_WARNING_NOTE = re.compile(
    r"statsionar\s+ko'rinadi|i\(2\)|statsionar\s+bo'lmasligi\s+mumkin|barqaror\s+emas|tanlanma\s+kichik"
    r"|qator\s+qisqa|ehtiyotkorlik|ishonchsiz|ishonchliligi\s+past|diqqat|boshqa\s+rang"
    r"|rang\s+qatorlar\s+soniga\s+teng|talab\s+qiladi"
)


def warning_notes(r: AnalysisResult) -> list[str]:
    return [n for n in r.notes if _WARNING_NOTE.search(_norm(n))]


def _warning_finding(sentences: list[tuple[str, str]], r: AnalysisResult) -> dict[str, str] | None:
    notes = undermining_notes(r)
    if not notes:
        return None
    if any(_WARN_TOPIC.search(s) and _WARN_CAVEAT.search(s) for s, _ in sentences):
        return None  # the warning is stated as a limit of the conclusion somewhere in the text
    if any(_STATIONARY_MENTION.search(s) for s, _ in sentences) and any(
        _CONCLUSION_TOPIC.search(s) and _WARN_CAVEAT.search(s) for s, _ in sentences
    ):
        # the stationarity is reported and the cointegration conclusion is limited (2026-12-25 draft: «…CPI
        # darajadagi ma'lumotlar statsionar … Shu sababli, kointegratsiya mavjudligi haqida qat'iy xulosa
        # chiqarish imkoniyati cheklangan.»)
        return None
    for s, raw in sentences:
        if _CONDITIONAL.search(s) or _EQ_HEDGE.search(s):
            continue
        if any(not _in_h0_text(s, m.start()) for m in _EQ_YES.finditer(s)):
            warning = " ".join(notes)
            return {
                "subject": "Kointegratsiya (Johansen)",
                "claim": WARNING_IGNORED,
                "computed": "natija ogohlantirishi: " + warning,
                "sentence": _quote(raw),
                "fix": "Kointegratsiya yoki uzoq muddatli muvozanatni qat’iy xulosa qilib yozmang: "
                "ogohlantirishni eslating va xulosani cheklang (masalan: «… darajada statsionar ko‘rinadi, "
                "statsionar qator rangni sun’iy oshiradi, shuning uchun kointegratsiya xulosasi "
                "ishonchsiz»).",
            }
    return None


# --- period unit (annual data described in months or quarters) ----------------------------------------------
# 2026-12-24 probe: IRF on annual IMF data, the text called the steps «oy» (3b) and «chorak» (3a).
_UNIT_WORDS = {
    "oy": re.compile(r"(?<![\w'])oy(?:da|ga|dan|ning|ni|i|lab|lar\w*|lik\w*|dagi|gacha)?(?![\w'])"),
    "chorak": re.compile(
        r"(?<![\w'])(?:chorak(?:da|ga|dan|ning|ni|i|lar\w*|lik\w*|dagi|gacha)?(?![\w'])(?!\s+asr)|kvartal\w*)"
    ),
    "hafta": re.compile(r"(?<![\w'])hafta\w*"),
}
_WRONG_UNITS = {"yil": ("oy", "chorak", "hafta"), "chorak": ("oy", "hafta"), "oy": ("chorak", "hafta")}


def _period_findings(
    sentences: list[tuple[str, str]], period: Period, contexts: Iterable[str]
) -> list[dict[str, str]]:
    context = _norm(" ".join(contexts))
    out = []
    for unit in _WRONG_UNITS.get(period.unit, ()):
        pattern = _UNIT_WORDS[unit]
        if pattern.search(context):  # the question or a column label speaks of it: the text may too
            continue
        hits = [(s, raw, m.group(0)) for s, raw in sentences for m in [pattern.search(s)] if m]
        if not hits:
            continue
        times = f" ({len(hits)} ta gapda)" if len(hits) > 1 else ""
        out.append(
            {
                "subject": "Davr birligi",
                "claim": f"davr «{hits[0][2]}» deb atalgan{times}",
                "computed": period.describe(),
                "sentence": _quote(hits[0][1]),
                "fix": f"Davrlarni «{period.unit}» deb yozing (masalan «1-{period.unit}da», «2 "
                f"{period.unit}dan keyin»); «{unit}» so‘zini ishlatmang.",
            }
        )
    return out


# --- a test the result does not contain ---------------------------------------------------------------------
# Real model: IRF texts with «Breusch–Pagan: H0 rad etilmadi … Jarque–Bera: H0 rad etilmadi …» (3a probe on
# develop; again on 2026-12-25, copied from the prompt's example) although an IRF result has no diagnostics.
# A sentence is judged only when it names the test together with a verdict or finding; advice («… testi bilan
# tekshirish tavsiya etiladi») is not a claim. A test counts as present when its name occurs anywhere in the
# result (tables, columns, summary, notes), so this flags only tests that were not computed at all.
_NAMED_TESTS = {
    "Breusch–Pagan": (r"breusch|(?<![\w'])pagan", r"breusch|pagan"),
    "Jarque–Bera": (r"jarque|(?<![\w'])bera(?![\w'])", r"jarque"),
    "Ljung–Box": (r"ljung", r"ljung"),
    "Durbin–Watson": (r"durbin", r"durbin"),
    "Hausman": (r"hausman", r"hausman"),
    "KPSS": (r"(?<![\w'])kpss(?![\w'])", r"kpss"),
    "ADF": (r"(?<![\w'])adf(?![\w'])|dickey", r"adf|dickey"),
    "Granger": (r"granger", r"granger"),
}
_VERDICT_WORDS = re.compile(
    _KEPT.pattern
    + "|"
    + _REJECTED_ANY.pattern
    + r"|aniqlan|kuzatil|(?<![\w'])p\s*(?:-\s*qiymat\w*)?\s*[=<>≤≥]"
)
_ADVICE = re.compile(r"tavsiya|kerak|lozim|zarur|mumkin|qo'llash|tekshirish|o'tkazish|foydali")
ABSENT_TEST = "natijada yo‘q test xulosasi yozilgan"


def _absent_test_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    dump = _norm(r.model_dump_json())
    out = []
    for name, (mention, present) in _NAMED_TESTS.items():
        if re.search(present, dump):
            continue
        for s, raw in sentences:
            if re.search(mention, s) and _VERDICT_WORDS.search(s) and not _ADVICE.search(s):
                out.append(
                    {
                        "subject": name,
                        "claim": ABSENT_TEST,
                        "computed": f"bu natijada {name} testi hisoblanmagan",
                        "sentence": _quote(raw),
                        "fix": f"{name} haqidagi gapni olib tashlang: bu natijada u hisoblanmagan. Faqat "
                        "natijadagi testlarni eslating.",
                    }
                )
                break
    return out


# --- Johansen rank tests: the verdict for one rank --------------------------------------------------------
# Real model, 2026-12-25 probe on this branch: «Johansen max-eigenvalue testi uchun H0: kointegratsiya rangi
# r = 0 ga p > 0.05 bo‘lganligi sababli H0 rad etilmadi» — the table says r = 0 is rejected (statistic above
# the 5% critical value), and an earlier sentence of the same text said so. A clause is judged only when the
# sentence names one of the two tests and the clause names one rank and gives one verdict.
_JOHANSEN_TESTS = {
    "johansen_trace": ("trace", re.compile(r"(?<![\w'])(?:trace|iz\s+test\w*|iz\s+statistik\w*)")),
    "johansen_maxeig": (
        "max-eigenvalue",
        re.compile(r"(?<![\w'])(?:max\w*|maksimal\w*)(?:[\s-]+(?:eigen\w*|xos\s+qiymat\w*))?"),
    ),
}
_RANK = re.compile(r"(?<![\w'])r\s*(?:<=|=<|≤|=|⩽)\s*(\d+)(?!\d)|rang\w*\s+(\d+)\s+dan\s+oshmaydi")


def _johansen_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    if r.tool != "cointegration":
        return []
    verdicts: dict[str, dict[int, tuple[bool, list[Any]]]] = {}
    for t in r.tables:
        if t.name in _JOHANSEN_TESTS:
            rows = {}
            for row in t.rows:
                m = re.search(r"\d+", str(row[0]))
                if m and row[6] is not None:
                    rows[int(m.group())] = (str(row[6]).startswith("H0 rad etildi"), row)
            verdicts[t.name] = rows
    out: list[dict[str, str]] = []
    for s, raw in sentences:
        named = [name for name, (_, rx) in _JOHANSEN_TESTS.items() if rx.search(s) and name in verdicts]
        ranks = list(_RANK.finditer(s))
        if len(named) != 1 or not ranks:
            continue
        label = _JOHANSEN_TESTS[named[0]][0]
        for i, m in enumerate(ranks):
            clause = s[m.start() : ranks[i + 1].start() if i + 1 < len(ranks) else len(s)]
            said = _verdict(clause)
            rank = int(m.group(1) or m.group(2))
            if said is None or _CONDITIONAL_RULE.search(clause) or rank not in verdicts[named[0]]:
                continue
            rejected, row = verdicts[named[0]][rank]
            if said != rejected:  # said: True = «rad etilmadi»; it agrees when it is the opposite of rejected
                continue
            h0, stat, crit = row[0], row[2], row[4]
            sign = ">" if rejected else "≤"
            conclusion = "H0 rad etildi" if rejected else "H0 rad etilmadi"
            out.append(
                {
                    "subject": f"Johansen {label} ({h0})",
                    "claim": "H0 rad etilmadi deb yozilgan" if said else "H0 rad etildi deb yozilgan",
                    "computed": f"statistika {stat:.4g} {sign} 5% kritik qiymat {crit:.4g}: {conclusion}",
                    "sentence": _quote(raw),
                    "fix": f"{label} testi uchun «H0: {h0}» bo‘yicha «{conclusion}» deb yozing.",
                }
            )
            break
    return out


# --- a p-value written negative or above 1 ------------------------------------------------------------------
IMPOSSIBLE_P = {
    "negative": "p-qiymat manfiy yozilgan",
    "above_one": "p-qiymat 1 dan katta yozilgan",
}


def result_p_values(r: AnalysisResult) -> list[float]:
    """Every p-value of a result: table columns and summary keys named «…p_value…»."""
    out = [float(v) for k, v in r.summary.items() if "p_value" in k and isinstance(v, int | float)]
    for t in r.tables:
        for i, col in enumerate(t.columns):
            if "p_value" in col:
                out += [float(row[i]) for row in t.rows if isinstance(row[i], int | float)]
    return [v for v in out if v == v]


def _probability_findings(text: str, r: AnalysisResult) -> list[dict[str, str]]:
    out = []
    for slip in impossible_probabilities(text, result_p_values(r), result_numbers(r)):
        raw = next((s for s in _SENTENCE.split(text) if slip.token in s), slip.token)
        if slip.reason == "negative":
            computed = "p-qiymat manfiy bo‘lmaydi (0 ≤ p ≤ 1)"
            fix = f"«{slip.token}» o‘rniga «{slip.value:.6g}» deb yozing: p-qiymat minus bilan yozilmaydi."
        else:
            computed = "p-qiymat 0 va 1 orasida bo‘ladi"
            fix = f"«{slip.token}» ni p-qiymat deb yozmang: natijadagi p-qiymatni aynan ko‘chiring."
        out.append(
            {
                "subject": "p-qiymat",
                "claim": IMPOSSIBLE_P[slip.reason],
                "computed": computed,
                "sentence": _quote(raw),
                "fix": fix,
            }
        )
    return out


# --- a fraction (share, R²) written as a percentage (numbers.fractions_as_percent) --------------------------
FRACTION_AS_PERCENT = "kasr (ulush) foiz belgisi bilan yozilgan"
_FRACTION_SUMMARY = re.compile(r"^(?:adj_)?r_squared$|^r2(?:_|$)")
_SHARE_COLUMNS = {"share", "share_first", "share_last"}


def result_fractions(r: AnalysisResult) -> list[float]:
    """Numbers of the result that are fractions by definition: FEVD shares and R² values."""
    out = [
        float(v)
        for k, v in r.summary.items()
        if _FRACTION_SUMMARY.search(k) and isinstance(v, int | float) and not isinstance(v, bool)
    ]
    for t in r.tables:
        if not t.name.startswith("fevd"):
            continue
        for i, col in enumerate(t.columns):
            if col in _SHARE_COLUMNS:
                out += [float(row[i]) for row in t.rows if isinstance(row[i], int | float)]
    return [v for v in out if v == v and 0 < abs(v) <= 1]


def _fraction_percent_findings(text: str, r: AnalysisResult, contexts: Iterable[str]) -> list[dict[str, str]]:
    out = []
    for slip in fractions_as_percent(
        text, result_fractions(r), result_numbers(r), allowed_from_texts(contexts)
    ):
        written = re.compile(r"(?<![\d.,])" + re.escape(slip.token) + r"\s*(?:%|foiz)", re.IGNORECASE)
        raw = next((s for s in _SENTENCE.split(text) if written.search(s)), slip.token)
        f = slip.fraction
        percent = f"{f * 100:.4g}%"
        out.append(
            {
                "subject": "ulush" if r.tool == "fevd" else "R²",
                "claim": FRACTION_AS_PERCENT,
                "computed": f"natijada {f:.6g} — bu kasr (0–1), foizda {percent}",
                "sentence": _quote(raw),
                "fix": f"«{slip.token}%» o‘rniga «{percent}» yoki «{f:.6g} ulush» deb yozing.",
            }
        )
    return out


# --- Engle–Granger: the cointegration verdict ---------------------------------------------------------------
# The tool tests both directions (y ~ x, the main one, and x ~ y). A sentence is judged against one row:
# - the row whose p-value the sentence writes (at the shown rounding); a sentence whose p-value is in neither
#   row speaks of another test (the ADF of the levels) and is left alone;
# - else the row whose direction («ln_yaim ~ ln_istemol») it writes; «teskari»/«ikkinchi yo‘nalish» → x ~ y;
# - else, when both directions agree, either; when they disagree, the sentence is not judged.
# Claims: an H0 verdict (only with the row's p-value or without words about stationarity, whose ADF verdicts
# share the sentence) and an unhedged «kointegratsiya / uzoq muddatli munosabat bor (yo‘q)». No real-model
# text has stated a wrong Engle–Granger verdict yet (2026-12-25: 2 texts, both right); the check is there for
# the case the Johansen texts showed (2026-12-25 coint #2: a verdict opposite to the table).
_EG_MENTION = re.compile(
    r"kointegrats\w*|engle\W{0,3}granger|uzoq\s+muddat\w*\s+(?:munosabat|muvozanat|bog'liqlik|bog'lanish"
    r"|aloqa)"
    r"|birga\s+harakatlan\w*"
)
_EG_NO = re.compile(
    r"(?:kointegrats\w*+(?!\s+vektor)|muvozanat\w*|uzoq\s+muddatli\s+(?:munosabat|bog'liqlik|bog'lanish"
    r"|aloqa)\w*)"
    r"\s+(?:\S+\s+){0,3}?(?:yo'q(?:lig\w*)?|aniqlanmadi|topilmadi|kuzatilmadi|tasdiqlanmadi"
    r"|(?:mavjud|bor)\s+(?:emas|bo'lmag)\w*)(?![\w'])"
    r"|kointegratsiyalanmagan|kointegratsiyalashmagan"
)
_EG_STATIONARITY = re.compile(r"statsionar|birlik\s+ildiz|(?<![\w'])adf(?![\w'])|daraja\w*|farq\w*")
_EG_REVERSE = re.compile(r"teskari|ikkinchi\s+yo'nalish")
_EG_HEDGE = re.compile(r"mumkin|ehtimol|shubha|ishonchsiz|ishonchli\s+emas|(?<![\w'])agar(?![\w'])")


@dataclass
class _EgRow:
    label: str
    stat: float
    p: float
    crit5: float
    rejected: bool

    def computed(self) -> str:
        sign = "<" if self.stat < self.crit5 else "≥"
        verdict = (
            "H0 rad etildi — kointegratsiya aniqlandi"
            if self.rejected
            else ("H0 rad etilmadi — kointegratsiya aniqlanmadi")
        )
        return f"{self.label}: ADF statistika {self.stat:.4g} {sign} 5% kritik qiymat {self.crit5:.4g}, " + (
            f"p = {self.p:.4g}: {verdict}"
        )

    def fix(self) -> str:
        verdict = (
            "H0 rad etildi: kointegratsiya aniqlandi"
            if self.rejected
            else ("H0 rad etilmadi: kointegratsiya aniqlanmadi")
        )
        return f"Engle–Granger ({self.label}) uchun «{verdict} (p = {self.p:.4g})» deb yozing."


def _eg_rows(r: AnalysisResult) -> list[_EgRow]:
    table = next((t for t in r.tables if t.name == "engle_granger"), None)
    rows = []
    for row in table.rows if table else []:
        label, stat, p, crit5 = str(row[0]), row[1], row[2], row[5]
        if all(isinstance(v, int | float) for v in (stat, p, crit5)):
            rows.append(_EgRow(label, float(stat), float(p), float(crit5), float(p) < ALPHA))
    return rows


def _eg_row(s: str, rows: list[_EgRow]) -> tuple[_EgRow | None, bool]:
    """The row a sentence speaks of and whether it named it by its p-value (None: not judged)."""
    ps = [m.group(1) for m in _P_VALUE.finditer(s)]
    if ps:
        hit = {i for i, row in enumerate(rows) for tok in ps if shown_matches(tok, [row.p])}
        return (rows[hit.pop()], True) if len(hit) == 1 else (None, False)
    named = [row for row in rows if _norm(row.label) in s or _norm(row.label).replace(" ", "") in s]
    if len(named) == 1:
        return named[0], False
    if not _EG_MENTION.search(s):
        return None, False
    if _EG_REVERSE.search(s) and len(rows) > 1:
        return rows[1], False
    if len({row.rejected for row in rows}) == 1:
        return rows[0], False
    return None, False


def _engle_granger_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    if r.tool != "engle_granger":
        return []
    rows = _eg_rows(r)
    if not rows:
        return []
    out: list[dict[str, str]] = []
    for s, raw in sentences:
        if _CONDITIONAL_RULE.search(s):
            continue
        row, by_p = _eg_row(s, rows)
        if row is None:
            continue
        claim = None
        said = _verdict(s)
        if said is not None and (by_p or not _EG_STATIONARITY.search(s)) and said == row.rejected:
            claim = "H0 rad etilmadi deb yozilgan" if said else "H0 rad etildi deb yozilgan"
        elif not _EG_HEDGE.search(s):
            # «kointegratsiya mavjud emasligi aniqlandi» (real model, 2026-12-26 before-run, eg1) is a «no»
            yes = any(
                not _in_h0_text(s, m.start()) and not re.search(r"\s(?:emas|yo'q)", m.group(0))
                for m in _EQ_YES.finditer(s)
            )
            no = any(not _in_h0_text(s, m.start()) for m in _EG_NO.finditer(s))
            if yes and not no and not row.rejected:
                claim = "kointegratsiya bor deb yozilgan"
            elif no and not yes and row.rejected:
                claim = "kointegratsiya yo‘q deb yozilgan"
        if claim:
            out.append(
                {
                    "subject": f"Engle–Granger ({row.label})",
                    "claim": claim,
                    "computed": row.computed(),
                    "sentence": _quote(raw),
                    "fix": row.fix(),
                }
            )
    return out


# The cointegrating regression of the Engle–Granger tool has no standard errors (they are invalid there, so
# the tool shows none). Real model, 2026-12-25 (tools branch planner check, run 3): «Ushbu natijalarda
# statistik ahamiyatga ega bo'lgan koeffitsientlar yo'q.» — a significance verdict nothing computed.
_COEF_WORD = r"koeffits\w*"
_SIGNIFICANCE_WORD = _NOT_STATISTICAL + r"(?:ahamiyat\w*|signifikant\w*)"
_COEF_SIGNIFICANCE = re.compile(
    _COEF_WORD
    + r"\s+(?:\S+\s+){0,5}?"
    + _SIGNIFICANCE_WORD
    + r"|"
    + _SIGNIFICANCE_WORD
    + r"\s+(?:\S+\s+){0,4}?"
    + _COEF_WORD
)
_NOT_COMPUTED = re.compile(r"ko'rsatilma|hisoblanma|baholanma|noto'g'ri|berilma|keltirilma|yaramaydi")
NO_COEF_TEST = "koeffitsiyent ahamiyati haqida yozilgan, lekin bu regressiyada u hisoblanmagan"


def _eg_coefficient_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    if r.tool != "engle_granger":
        return []
    for s, raw in sentences:
        if _COEF_SIGNIFICANCE.search(s) and not _NOT_COMPUTED.search(s) and not _ADVICE.search(s):
            return [
                {
                    "subject": "Kointegratsiya regressiyasi",
                    "claim": NO_COEF_TEST,
                    "computed": "koeffitsiyentlarning standart xatosi, t va p-qiymati ko‘rsatilmaydi (bu "
                    "regressiyada noto‘g‘ri)",
                    "sentence": _quote(raw),
                    "fix": "Kointegratsiya regressiyasi koeffitsiyentlarining ahamiyati haqida yozmang: "
                    "ularning "
                    "standart xatolari bu regressiyada noto‘g‘ri, shuning uchun hisoblanmagan. Koeffitsiyent "
                    "qiymatini faqat uzoq muddatli munosabat shakli sifatida keltiring.",
                }
            ]
    return []


# --- difference-in-differences: the effect δ ----------------------------------------------------------------
# Significance claims about δ go through the coefficient check (`_coef_facts`: the DiD term also answers to
# «δ», «ATT», «DiD», «siyosat/islohot ta’siri»). This part adds what that check cannot see:
# - the direction: «… nazorat guruhiga nisbatan oshgan / kamaygan», «δ musbat / manfiy» against the sign of δ
#   (real model, 2026-12-25 run 5: «Siyosatdan keyin tajriba guruhidagi hududlarda bandlik nazorat guruhiga
#   nisbatan oshgan» — right, δ = 1.537; the wrong direction is a constructed test);
# - an unhedged direction for an insignificant δ (an effect stated that was not established);
# - «ta’sir aniqlanmadi / yo‘q» for a significant δ;
# - «ishonch oralig‘i nolni o‘z ichiga oladi / olmaydi» against the interval.
# A sentence is about δ when it names it (aliases above) or compares with the control group («nazorat
# guruhiga nisbatan»); sentences that describe one group's raw change («tajriba guruhida … oshgan») without
# the comparison, or speak of the pre-period, are not judged.
_DID_ALIASES = (
    r"(?<![\w'])(?:δ|did|att)(?![\w'])|(?:siyosat|islohot|dastur|reforma)\w*\s+(?:\S+\s+)?ta'sir\w*"
)
_VS_CONTROL = re.compile(r"nazorat\s+guruh\w*\s+(?:\S+\s+){0,1}?nisbatan")
_GROUP_WORDS = re.compile(r"(?:nazorat|tajriba)\s+guruh\w*")
_PRE_PERIOD = re.compile(r"oldingi\s+davr|parallel\s+trend|siyosatdan\s+oldin|trendlar")
_UP = re.compile(
    r"(?<![\w'])(?:osh(?:gan|di|adi|ganligi\w*)|oshir(?:gan|di|adi)|ort(?:gan|di|adi)|o's(?:gan|di)"
    r"|ko'pay(?:gan|di)|ko'taril(?:gan|di)|ijobiy|musbat)(?![\w'])"
)
_DOWN = re.compile(
    r"(?<![\w'])(?:kamay(?:gan|di|adi|ganligi\w*)|kamaytir(?:gan|di|adi)|pasay(?:gan|di|adi)|tush(?:gan|di)"
    r"|qisqar(?:gan|di)|salbiy|manfiy)(?![\w'])"
)
_RELATIVE = re.compile(r"kamroq|sekinroq|ozroq|pastroq|ko'proq|tezroq|yuqoriroq")
_NO_EFFECT = re.compile(
    r"(?:ta'sir\w*|o'zgarish\w*)\s+(?:\S+\s+){0,2}?(?:aniqlanmadi|kuzatilmadi|topilmadi|yo'q|mavjud\s+emas)"
    r"(?![\w'])|ta'sir\s+(?:qilmagan|qilmadi|ko'rsatmagan|ko'rsatmadi)"
)
# «… sababiy ta’siri ekanligiga dalil yo‘q» is a caveat about causality, not «no effect»
_CAUSAL = re.compile(r"sababiy|sababiyat|dalil|isbot")
_CI = re.compile(r"ishonch\s+oralig\w*|(?<![\w'])ci(?![\w'])")
_CI_ZERO = re.compile(
    r"(?:nol|0)(?:ni|ga|dan)?\s+(?:\S+\s+){0,3}?(?:o'z\s+ichiga\s+ol|qamrab\s+ol|kesib\s+o't)(\w*)"
)


def _did_fact(r: AnalysisResult) -> tuple[float, float, float, float] | None:
    s = r.summary
    vals = [s.get(k) for k in ("did_coef", "did_p_value", "did_ci_low", "did_ci_high")]
    if r.tool != "did" or not all(isinstance(v, int | float) for v in vals):
        return None
    return tuple(float(v) for v in vals)  # type: ignore[return-value]


def _said(pattern: re.Pattern[str], s: str) -> bool:
    return any(not _NEGATED_AFTER.match(s, m.end()) for m in pattern.finditer(s))


def _did_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    fact = _did_fact(r)
    if fact is None:
        return []
    coef, p, lo, hi = fact
    significant = p < ALPHA
    aliases = re.compile(_DID_ALIASES + r"|farqlar[\s_]+farqi\w*")
    sign = "musbat" if coef > 0 else "manfiy"
    direction = "oshgan" if coef > 0 else "kamaygan"
    effect = f"δ = {coef:.4g} ({sign}), p = {p:.4g}" + (
        f" < {ALPHA}: 5% darajada ahamiyatli" if significant else f" ≥ {ALPHA}: 5% darajada ahamiyatsiz"
    )
    hint = (
        f"siyosatdan keyin tajriba guruhida natija nazorat guruhiga nisbatan {direction} (δ = {coef:.4g}"
        + (f", p = {p:.4g})" if significant else f"), lekin 5% darajada ahamiyatsiz (p = {p:.4g})")
    )
    out: list[dict[str, str]] = []

    def add(raw: str, claim: str, computed: str, fix: str) -> None:
        out.append(
            {
                "subject": "Farqlar farqi (δ)",
                "claim": claim,
                "computed": computed,
                "sentence": _quote(raw),
                "fix": fix,
            }
        )

    for s, raw in sentences:
        if _CONDITIONAL_RULE.search(s) or _PRE_PERIOD.search(s):
            continue
        vs_control = bool(_VS_CONTROL.search(s))
        named = bool(aliases.search(s))
        if not vs_control and not (named and not _GROUP_WORDS.search(s)):
            continue
        if _CI.search(s):
            m = _CI_ZERO.search(s)
            if m:
                says_zero = not m.group(1).startswith(("ma", "may"))
                has_zero = lo <= 0 <= hi
                if says_zero != has_zero:
                    add(
                        raw,
                        "ishonch oralig‘i nolni "
                        + ("o‘z ichiga oladi" if says_zero else "o‘z ichiga olmaydi")
                        + " deb yozilgan",
                        f"95% ishonch oralig‘i [{lo:.4g}; {hi:.4g}]",
                        f"«95% ishonch oralig‘i [{lo:.4g}; {hi:.4g}]: nolni "
                        + ("o‘z ichiga oladi»" if has_zero else "o‘z ichiga olmaydi»")
                        + " deb yozing.",
                    )
                    continue
        up, down = _said(_UP, s), _said(_DOWN, s)
        if up != down and not _RELATIVE.search(s):
            if (up and coef < 0) or (down and coef > 0):
                add(
                    raw,
                    "ta’sir yo‘nalishi teskari yozilgan (" + ("oshgan" if up else "kamaygan") + ")",
                    effect,
                    f"Yo‘nalishni to‘g‘ri yozing: {hint}.",
                )
                continue
            if not significant and not _HEDGE.search(s):
                add(
                    raw,
                    "ta’sir aniqlangan deb yozilgan",
                    effect,
                    f"Siyosat ta’sirini aniqlangan deb yozmang. Masalan: «{hint}: ta’sir statistik jihatdan "
                    "tasdiqlanmadi».",
                )
                continue
        if (
            significant
            and named
            and not _CAUSAL.search(s)
            and any(not _in_h0_text(s, m.start()) for m in _NO_EFFECT.finditer(s))
        ):
            add(raw, "ta’sir yo‘q deb yozilgan", effect, f"Ta’sirni to‘g‘ri yozing: {hint}.")
    return out


# --- FEVD: which shock explains the largest share -----------------------------------------------------------
# Judged only when one sentence names the horizon (a number: «10-davrda», «horizon 10»), the shock («X
# zarbasi», «o‘z zarbasi»), the series whose forecast error it explains («Y prognoz xatosi», «Y
# o‘zgarishining») and says «eng katta / asosiy ulush (qism)». Anything less (no horizon, «barcha davrlarda»,
# no series) is left alone, so a sentence the pattern does not fully read cannot be flagged.
_LARGEST = re.compile(
    r"(?:eng\s+(?:katta|ko'p|yuqori)|asosiy|katta|ko'p|ustun)\s+(?:\S+\s+)?(?:ulush|qism|hissa)\w*"
    r"|(?:ulush|qism|hissa)\w*\s+(?:\S+\s+){0,2}?eng\s+(?:katta|yuqori|ko'p)"
)
_HORIZON = re.compile(
    r"(?<![\w.,])(\d+)\s*-?\s*(?:davr|yil|chorak|oy|qadam|gorizont)\w*"
    r"|(?:horizon|gorizont)\w*\s*(?:=|:)?\s*(\d+)(?![\d.,])|(?<![\w'])h\s*=\s*(\d+)(?![\d.,])"
)
_ORDINAL = {
    "birinchi": 1, "ikkinchi": 2, "uchinchi": 3, "tortinchi": 4, "beshinchi": 5,
    "oltinchi": 6, "yettinchi": 7, "sakkizinchi": 8, "toqqizinchi": 9, "oninchi": 10,
}  # fmt: skip
_ORDINAL_HORIZON = re.compile(
    r"(?<![\w])(" + "|".join(_ORDINAL) + r")\s+(?:davr|yil|chorak|oy|qadam)\w*"
)  # matched on text without apostrophes («to‘rtinchi» → «tortinchi»)
_SPAN = re.compile(r"keyin|keyingi|boshlab|gacha|oralig|davomida|barcha|har\s+bir")
# a number is a share when «%», «foiz», «ulush» or «qism» follows it (or «ulush» comes just before it)
_SHARE_AFTER = re.compile(r"\s*(?:%|foiz|ulush|qism)")
_SHARE_BEFORE = re.compile(r"ulush\w*\s*(?:\(|=|:)?\s*$")


def _horizons(plain: str) -> set[int]:
    found = {int(next(g for g in m.groups() if g)) for m in _HORIZON.finditer(plain)}
    return found | {_ORDINAL[m.group(1)] for m in _ORDINAL_HORIZON.finditer(plain)}


def _shares_quoted(raw: str, fractions: bool = False) -> list:
    """Numbers of a sentence written as shares, shown with at least two decimals.

    With `fractions` (the sentence names a shock and a series), a fraction 0 < x ≤ 1 counts without a
    share word: «Investitsiya zarbasi 1-yilda YaIM prognoz xatosini 0.8155 ni tashkil etadi.» (real model,
    2026-12-26 after-run, fevd1 rewrite: 0.8155 is the YaIM shock's share in investment).
    """
    text = normalize_latex(raw)
    out = []
    for n in extract_numbers(text):
        if max(d for _, d in n.candidates) < 2:
            continue
        if fractions and 0 < n.candidates[0][0] <= 1:
            out.append(n)
            continue
        for m in re.finditer(re.escape(n.token), text):
            if _SHARE_AFTER.match(text, m.end()) or _SHARE_BEFORE.search(_norm(text[: m.start()])):
                out.append(n)
                break
    return out


_SHOCK_AFTER = re.compile(r"^\W*(?:\(\S*\)\s*)?(?:ning\s+)?(?:zarba|shok|impuls|innovats)")
_RESPONSE_AFTER = re.compile(
    r"^\W*(?:\(\S*\)\s*)?(?:ning\s+|ni\s+)?(?:\S+\s+)?(?:prognoz|dispersiya|o'?zgarish|tebranish)"
)
_OWN_SHOCK = re.compile(r"(?<![\w])oz(?:ining)?\s+zarba")  # «o‘z zarbasi» without the apostrophe
_FEVD_HEDGE = re.compile(r"mumkin|ehtimol|(?<![\w'])emas(?![\w'])|(?<![\w'])agar(?![\w'])")
FEVD_LARGEST = "eng katta ulushni boshqa zarba tushuntiradi"
# «Investitsiya zarbalari YaIM o‘zgarishining faqat qisman ta’sirini tushuntiradi.» (real model, 2026-12-26
# before-run, fevd2: the investment shock explains 0.77–0.85 of YaIM in every period). A share called small or
# most is judged at the named period, or — without one — only when every period says the opposite; sentences
# with a negation («… bilan bog‘liq bo‘lmagan qismlarda») are left alone.
_MINORITY = re.compile(r"(?<![\w])(?:qisman|kichik\s+qism|oz\s+qism|ozgina|kam\s+qism|yarmidan\s+kam)")
# «eng katta qism» and «asosiy qism» may mean the largest share (`_LARGEST`), not a majority
_MAJORITY = re.compile(r"(?<![\w])(?:aksariyat|(?<!eng\s)kop\s+qism|(?<!eng\s)katta\s+qism|yarmidan\s+kop)")
_NEGATION = re.compile(r"(?<![\w])(?:emas|yoq)(?![\w])|\w+ma(?:gan|ydi|di)(?![\w])")
FEVD_SIZE = "ulush hajmi teskari yozilgan"


def _column_mentions(columns: list[str]) -> dict[str, re.Pattern[str]]:
    """Each column as the text may name it: the name, with spaces for «_», or the stem without ln_/log_ when
    it is long and unique; matched on text without apostrophes («iste'mol» names ln_istemol)."""
    stems = [re.sub(r"^(?:ln|log)_", "", c.lower()).replace("'", "") for c in columns]
    out = {}
    for c, stem in zip(columns, stems, strict=True):
        words = {c.lower(), c.lower().replace("_", " ")}
        if len(stem) >= 4 and stems.count(stem) == 1:
            words |= {stem, stem.replace("_", " ")}
        alts = sorted(
            (re.escape(w.replace("'", "")).replace(r"\ ", r"\s+") for w in words), key=len, reverse=True
        )
        out[c] = re.compile(r"(?<![\w])(?:" + "|".join(alts) + r")\w*")
    return out


_COORDINATED = re.compile(r"\W*(?:\(\S*\)\s*)?(?:,\s*|\s+va\s+|\s+hamda\s+)")


def _classified(plain: str, mentions: dict[str, re.Pattern[str]]) -> list[tuple[int, int, str, str]]:
    """(start, end, column, kind) of each series named in a text, in order: kind «shock» when «zarba» follows,
    «response» when «prognoz xatosi» or «o‘zgarishi» follows, else ""."""
    found = []
    for col, rx in mentions.items():
        for m in rx.finditer(plain):
            after = plain[m.end() : m.end() + 40]
            kind = (
                "shock" if _SHOCK_AFTER.search(after) else "response" if _RESPONSE_AFTER.search(after) else ""
            )
            found.append((m.start(), m.end(), col, kind))
    found.sort()
    # «investitsiya va iste’mol zarbalarining ulushlari 0.05% va 0.19%»: both series are shocks (real model,
    # 2026-12-26 two-shock probe t2 fevd1 — with only «iste’mol» read as the shock, 0.05 was given to it).
    for i in range(len(found) - 2, -1, -1):
        start, end, col, kind = found[i]
        nxt = found[i + 1]
        if not kind and nxt[3] == "shock" and _COORDINATED.fullmatch(plain[end : nxt[0]]):
            found[i] = (start, end, col, "shock")
    return found


def _role_sets(plain: str, mentions: dict[str, re.Pattern[str]]) -> tuple[set[str], set[str]]:
    """(shocks, responses) named in a text; a series without either word is neither."""
    found = _classified(plain, mentions)
    shocks = {col for *_, col, kind in found if kind == "shock"}
    responses = {col for *_, col, kind in found if kind == "response"}
    return shocks, responses


def _fevd_roles(plain: str, mentions: dict[str, re.Pattern[str]]) -> tuple[str, str] | None:
    """(shock, response) when the sentence names exactly one of each («X zarbasi Y o‘zgarishining …», «Y
    prognoz xatosining … o‘z zarbasi»). A series without either word is neither («investitsiya va iste’mol
    zarbasi»: both are shocks, 2026-12-26 before-run)."""
    shocks, responses = _role_sets(plain, mentions)
    if len(responses) != 1:
        return None
    response = next(iter(responses))
    if not shocks and _OWN_SHOCK.search(plain):
        shocks = {response}
    if len(shocks) != 1:
        return None
    return next(iter(shocks)), response


# A share quoted for the wrong pair. Real model, 2026-12-25 (tools branch planner check, run 1): «Investitsiya
# zarbasi YaIM o'zgarishining taxminan 16.74 foizini tushuntiradi.» — 0.1674 is the share of the YaIM shock in
# the investment forecast error (10th period); the investment shock explains 0.77–0.85 of YaIM. A number is
# judged only when it is a share of some other (series, shock) pair and of no period of the named pair; shares
# of 0 or 1 (fixed by the Cholesky order in the 1st period) and numbers shown with fewer than two decimals are
# skipped.
FEVD_WRONG_PAIR = "ulush boshqa zarba va qator juftligiga tegishli"


# Two shocks in one sentence, one series. Real model, 2026-12-26 fraction-percent probe (frac-b fevd2):
# «2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 7.38% ulushini tashkil etadi, YaIM
# zarbasi esa 20.89% ulushini tashkil etadi.» — 7.38% is the YaIM shock's share in investment; the
# investment shock explains 0.79 of YaIM. The sentence is split at «, » and «;»: a clause is judged only
# when it names exactly one shock and that shock comes before the clause's shares, so a share is never
# given to a shock written after it.
_CLAUSE_SPLIT = re.compile(r"[;,]\s+")


def _clause_shocks(plain: str, mentions: dict[str, re.Pattern[str]], response: str) -> list[tuple[str, str]]:
    """(clause after its shock, shock) for each clause that names one shock before its numbers."""
    out = []
    for clause in _CLAUSE_SPLIT.split(plain):
        found = [
            (start, end, col) for start, end, col, kind in _classified(clause, mentions) if kind == "shock"
        ]
        own = _OWN_SHOCK.search(clause)
        if own:
            found.append((own.start(), own.end(), response))
        if len({col for _, _, col in found}) != 1:
            continue
        start, end, shock = min(found)
        if _shares_quoted(clause[:start], fractions=True):
            continue  # a share before the shock: whose share it is cannot be read («2-yilda» is no share)
        out.append((clause[end:], shock))
    return out


def _wrong_pair(
    token: str, x: float, shock: str, response: str, shares: dict[tuple[str, int], dict[str, float]], raw: str
) -> dict[str, str] | None:
    """A finding when the share is no period's share of (shock, response) but some other pair's."""
    pair = [row[shock] for (resp, _), row in shares.items() if resp == response and shock in row]
    if not pair or shown_matches(token, pair):
        return None
    others = {
        (resp, h, imp): v
        for (resp, h), row in shares.items()
        for imp, v in row.items()
        if (resp, imp) != (response, shock) and 0.001 < v < 0.999
    }
    hit = [k for k, v in others.items() if shown_matches(token, [v])]
    if not hit:
        return None
    key = min(hit, key=lambda k: min(abs(others[k] - x), abs(others[k] * 100 - x)))  # nearest period
    resp, h, imp = key
    return {
        "subject": f"FEVD ({shock} → {response})",
        "claim": f"{FEVD_WRONG_PAIR} («{token}»)",
        "computed": f"{token} — {imp} zarbasining {resp} prognoz xatosi dispersiyasidagi ulushi "
        f"({h}-davr); {shock} zarbasining {response} dagi ulushi {min(pair):.4g}–{max(pair):.4g}",
        "sentence": _quote(raw),
        "fix": f"Ulushni to‘g‘ri juftlikka yozing: «{h}-davrda {imp} zarbasi {resp} prognoz xatosi "
        f"dispersiyasining {others[key]:.4g} qismini tushuntiradi».",
    }


def _fevd_size(
    plain: str, shares: dict[tuple[str, int], dict[str, float]], shock: str, response: str
) -> tuple[str, str] | None:
    """(claim, computed) when a share is called small (most) but is above (below) one half."""
    small, most = bool(_MINORITY.search(plain)), bool(_MAJORITY.search(plain))
    if small == most or _NEGATION.search(plain) or _FEVD_HEDGE.search(plain):
        return None
    horizons = _horizons(plain)
    hs = sorted(h for (resp, h) in shares if resp == response and shock in shares[(resp, h)])
    if len(horizons) == 1 and not _SPAN.search(plain):
        hs = [h for h in hs if h in horizons]
    elif horizons:
        return None
    values = [shares[(response, h)][shock] for h in hs]
    if not values:
        return None
    if small and all(v > 0.5 for v in values):
        word = "kichik qism deb yozilgan"
    elif most and all(v < 0.5 for v in values):
        word = "katta qism deb yozilgan"
    else:
        return None
    where = f"{hs[0]}-davrda" if len(hs) == 1 else "barcha davrlarda"
    return word, (
        f"{shock} zarbasi {response} prognoz xatosi dispersiyasining {where} {min(values):.4g}"
        + (f"–{max(values):.4g}" if len(values) > 1 else "")
        + " qismini tushuntiradi"
    )


def _fevd_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    table = next((t for t in r.tables if t.name == "fevd"), None)
    if r.tool != "fevd" or table is None:
        return []
    shares: dict[tuple[str, int], dict[str, float]] = {}
    for resp, h, imp, share in table.rows:
        if isinstance(share, int | float):
            shares.setdefault((str(resp), int(h)), {})[str(imp)] = float(share)
    columns = list(dict.fromkeys(str(row[0]) for row in table.rows))
    mentions = _column_mentions(columns)
    out: list[dict[str, str]] = []
    for s, raw in sentences:
        if _CONDITIONAL_RULE.search(s):
            continue
        plain = s.replace("'", "")
        roles = _fevd_roles(plain, mentions)
        if roles is None:
            shocks, responses = _role_sets(plain, mentions)
            if len(responses) == 1 and (len(shocks) >= 2 or (shocks and _OWN_SHOCK.search(plain))):
                response = next(iter(responses))
                for clause, shock in _clause_shocks(plain, mentions, response):
                    for n in _shares_quoted(clause, fractions=True):
                        found = _wrong_pair(n.token, n.candidates[0][0], shock, response, shares, raw)
                        if found:
                            out.append(found)
                            break
            continue
        shock, response = roles
        for n in _shares_quoted(raw, fractions=True):
            found = _wrong_pair(n.token, n.candidates[0][0], shock, response, shares, raw)
            if found:
                out.append(found)
                break
        size = _fevd_size(plain, shares, shock, response)
        if size is not None:
            out.append(
                {
                    "subject": f"FEVD ({shock} → {response})",
                    "claim": f"{FEVD_SIZE} ({size[0]})",
                    "computed": size[1],
                    "sentence": _quote(raw),
                    "fix": f"Ulushni jadvaldagidek yozing: {size[1]}.",
                }
            )
            continue
        if not _LARGEST.search(s) or _FEVD_HEDGE.search(s):
            continue
        horizons = _horizons(plain)
        if len(horizons) != 1:
            continue
        h = horizons.pop()
        row = shares.get((response, h), {})
        if shock not in row:
            continue
        best = max(row, key=lambda k: row[k])
        if row[shock] >= row[best] - 1e-9:
            continue
        out.append(
            {
                "subject": f"FEVD ({response}, {h}-davr)",
                "claim": f"{FEVD_LARGEST} («{shock}» zarbasi eng katta deb yozilgan)",
                "computed": f"{h}-davrda {response} prognoz xatosi dispersiyasida eng katta ulush — {best} "
                f"zarbasi ({row[best]:.4g}); {shock} zarbasi {row[shock]:.4g}",
                "sentence": _quote(raw),
                "fix": f"«{h}-davrda {response} prognoz xatosi dispersiyasining eng katta ulushi "
                f"({row[best]:.4g}) "
                f"{best} zarbasiga to‘g‘ri keladi» deb yozing.",
            }
        )
    return out


# A share quoted for the wrong period. Real model, 2026-12-26 before-run on develop (fevd1): «Birinchi
# yilda (zarba davri) prognoz xatosi dispersiyasining 3.82% qismi investitsiya va 23.93% qismi iste'mol
# zarbasi bilan tushuntiriladi.» — in the 1st period both shares are 0 (Cholesky order); 0.0382 and 0.2393 are
# the 10th period's shares of YaIM. Judged when the sentence names one period (a number or an ordinal word)
# and no span («… dan keyin», «barcha davrlarda», «va keyingi»), and a share it quotes is a share of no pair
# in that period but of some pair in another period.
FEVD_WRONG_PERIOD = "ulush boshqa davrga tegishli"


def _fevd_period_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    table = next((t for t in r.tables if t.name == "fevd"), None)
    if r.tool != "fevd" or table is None:
        return []
    by_h: dict[int, list[tuple[str, str, float]]] = {}
    every: dict[tuple[int, str, str], float] = {}
    for resp, h, imp, share in table.rows:
        if isinstance(share, int | float):
            every[(int(h), str(resp), str(imp))] = float(share)
            if 0.001 < share < 0.999:
                by_h.setdefault(int(h), []).append((str(resp), str(imp), float(share)))
    out: list[dict[str, str]] = []
    for s, raw in sentences:
        plain = s.replace("'", "")
        horizons = _horizons(plain)
        if len(horizons) != 1 or _SPAN.search(plain):
            continue
        h = horizons.pop()
        if h not in by_h or _CONDITIONAL_RULE.search(s):
            continue
        for n in _shares_quoted(raw):
            if shown_matches(n.token, [v for _, _, v in by_h[h]]):
                continue
            x = n.candidates[0][0]
            hits = [
                (abs(v - x) if x < 1 else abs(v * 100 - x), k, resp, imp, v)
                for k, rows in by_h.items()
                if k != h
                for resp, imp, v in rows
                if shown_matches(n.token, [v])
            ]
            if not hits:
                continue
            _, k, resp, imp, v = min(hits)
            # The same pair's share in the named period: «take the table's share for period 1» alone made the
            # model copy another pair's share (real model, 2026-12-26 after-run, fevd1 rewrite).
            here = every.get((h, resp, imp))
            right = (
                f"{h}-davrda esa {imp} zarbasi {resp} prognoz xatosi dispersiyasining {here:.4g} qismini "
                "tushuntiradi"
                if here is not None
                else f"{h}-davr uchun jadvaldagi ulushni oling"
            )
            out.append(
                {
                    "subject": f"FEVD ({h}-davr)",
                    "claim": f"{FEVD_WRONG_PERIOD} («{n.token}»)",
                    "computed": f"{n.token} — {k}-davrdagi ulush ({imp} zarbasi → {resp}); {h}-davrda bunday "
                    "ulush yo‘q",
                    "sentence": _quote(raw),
                    "fix": f"Ulushni o‘z davri bilan yozing: «{k}-davrda {imp} zarbasi {resp} prognoz xatosi "
                    f"dispersiyasining {v:.4g} qismini tushuntiradi»; {right}.",
                }
            )
            break
    return out


# --- VAR: the significance of one lag coefficient -----------------------------------------------------------
# Real model (2026-12-25 VAR runs, docs/audit/logs/2026-12-25-interpret-checks/after-v2-var-1.json): «GDP
# (imf_NGDP_RPCH) uchun CPI (imf_PCPIPCH) ning 1 yil oldingi qiymati (t-1) 5% darajada ahamiyatsiz.», «CPI
# (imf_PCPIPCH) ning o‘ziga xos oldingi qiymati (t-1) 5% darajada juda ahamiyatli.» — all right in those runs,
# but nothing checked them. A sentence is judged only when it fixes one coefficient: column identifiers as in
# the data, one lag («(t-1)», «1 yil oldingi», «o‘tgan 2 yilgi»), the equation («X uchun», «X tenglamasida»,
# or «o‘zining / o‘ziga xos» with one column named), and one significance verdict. Sentences like «X ning Y
# ning oldingi qiymatiga ta’siri (t-1)» (which is the equation?) are left alone.
_LAG_NUM = {"bir": 1, "ikki": 2, "uch": 3, "to'rt": 4}
_LAG = re.compile(
    r"\(\s*t\s*[-\u2212]\s*(\d+)\s*\)"
    r"|(?<![\w'])(\d+|bir|ikki|uch|to'rt)\s*-?\s*(?:yil|chorak|oy|davr)\w*\s+(?:oldingi|avvalgi|ilgarigi)"
    r"|o'tgan\s+(\d+|bir|ikki|uch|to'rt)\s*-?\s*(?:yil|chorak|oy|davr)\w*"
    r"|(?<![\w'])lag\w*\s*(\d+)(?!\d)"
)
_EQ_AFTER = re.compile(r"\s*\)?\s*(?:\([^()]*\)\s*)*(?:uchun|tenglama\w*)")  # «GDP (imf_NGDP_RPCH) uchun»
_OWN_LAG = re.compile(r"o'zining|o'ziga\s+xos|o'z\s+(?:oldingi|o'tgan|lag)")


def _var_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    table = next((t for t in r.tables if t.name == "var_coefficients"), None)
    if r.tool != "var" or table is None:
        return []
    rows = {(str(row[0]), str(row[1])): row for row in table.rows}
    columns = list(dict.fromkeys(str(row[0]) for row in table.rows))
    idents = {c: re.compile(r"(?<![\w])" + re.escape(c.lower()) + r"(?![\w])") for c in columns}
    out: list[dict[str, str]] = []
    for s, raw in sentences:
        if _CONDITIONAL_RULE.search(s):
            continue
        sig = any(not _NEGATED_AFTER.match(s, m.end()) for m in _SIGNIFICANT.finditer(s))
        insig = bool(_INSIGNIFICANT.search(s))
        if sig == insig:
            continue
        lags = {
            int(_LAG_NUM.get(g, g) if not g.isdigit() else g)
            for m in _LAG.finditer(s)
            for g in m.groups()
            if g
        }
        named = {c: [m.end() for m in rx.finditer(s)] for c, rx in idents.items()}
        named = {c: ends for c, ends in named.items() if ends}
        if len(lags) != 1 or not named or len(named) > 2:
            continue
        eqs = {c for c, ends in named.items() if any(_EQ_AFTER.match(s, e) for e in ends)}
        if len(eqs) == 1:
            eq = next(iter(eqs))
            others = set(named) - eqs
            again = any(not _EQ_AFTER.match(s, e) for e in named[eq])  # «X tenglamasida, X ning (t-1) …»
            reg = next(iter(others)) if len(others) == 1 else (eq if again or _OWN_LAG.search(s) else None)
        elif not eqs and len(named) == 1 and _OWN_LAG.search(s):
            eq = reg = next(iter(named))
        else:
            continue
        lag = lags.pop()
        row = rows.get((eq, f"{reg}(t-{lag})"))
        if reg is None or row is None or not isinstance(row[5], int | float):
            continue
        p = float(row[5])
        if sig == (p < ALPHA):
            continue
        term = f"{reg}(t-{lag})"
        verdict = "5% darajada ahamiyatli" if p < ALPHA else "5% darajada ahamiyatsiz"
        out.append(
            {
                "subject": f"VAR: {eq} tenglamasida {term}",
                "claim": "ahamiyatli" if sig else "ahamiyatsiz",
                "computed": f"p = {p:.4g}: {verdict}",
                "sentence": _quote(raw),
                "fix": f"{eq} tenglamasidagi {term} koeffitsiyentini «{verdict} (p = {p:.4g})» deb yozing.",
            }
        )
    return out


def _quote(raw: str) -> str:
    quote = " ".join(raw.split())
    return quote[:200] + ("…" if len(quote) > 200 else "")


# --- profitability: a product, period or the whole farm called profitable or loss-making against its sign --
PROFIT_VERDICT = "foyda yoki zarar xulosasi natijaga zid"
_LOSS_WORD = re.compile(r"(?<![\w'])zarar(?!siz)[\w']*")  # «zararsizlik nuqtasi» is the break-even point
_GAIN_WORD = re.compile(r"foyda\s+(?:keltir|ko'r|ol)[\w']*|(?<![\w'])(?:foydali|daromadli)(?![\w'])")
# Negated, conditional or advice sentences are not judged («zarar ko'rmagan», «zarar bo'lmasligi uchun»).
_PROFIT_SKIP = re.compile(
    r"(?<![\w'])(?:yo'q|emas|agar|uchun|kerak|mumkin|ehtimol|tavsiya)(?![\w'])|\w+ma(?:gan|ydi|di|slik)\b"
)
_TOTAL_WORD = re.compile(r"(?<![\w'])(?:xo'jalik|korxona|jami|umum)")


def _profit_rows(r: AnalysisResult, name: str, keys: int) -> dict[tuple, float]:
    table = next((t for t in r.tables if t.name == name), None)
    if table is None or "profit" not in table.columns:
        return {}
    k = table.columns.index("profit")
    return {
        tuple(_norm(str(v)) for v in row[:keys]): float(row[k])
        for row in table.rows
        if isinstance(row[k], int | float)
    }


def _mentioned(sentence: str, names: set[str]) -> list[str]:
    def rx(name: str) -> str:
        if name.isdigit():
            return rf"(?<!\d){re.escape(name)}(?!\d)"
        return rf"(?<![\w']){re.escape(name)}[\w']*"

    return [n for n in names if re.search(rx(n), sentence)]


def _profit_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    """A sentence that calls exactly one product (or period, or the whole farm) profitable or loss-making
    against the sign of its computed profit. A sentence with both verdicts, a negation, a condition or advice,
    or two products is not judged."""
    if r.tool != "profitability":
        return []
    items = _profit_rows(r, "profitability_by_group", 1)
    periods = _profit_rows(r, "profitability_by_period", 1)
    pairs = _profit_rows(r, "profitability_by_group_period", 2)
    total = r.summary.get("profit_total")
    out: list[dict[str, str]] = []
    for sentence, raw in sentences:
        loss, gain = bool(_LOSS_WORD.search(sentence)), bool(_GAIN_WORD.search(sentence))
        if loss == gain or _PROFIT_SKIP.search(sentence):
            continue
        item = _mentioned(sentence, {k[0] for k in items})
        when = _mentioned(sentence, {k[0] for k in periods})
        if len(item) > 1 or len(when) > 1:
            continue
        if item and when:
            key, profit = f"«{item[0]}», {when[0]}", pairs.get((item[0], when[0]))
        elif item:
            key, profit = f"«{item[0]}»", items.get((item[0],))
        elif when:
            key, profit = f"{when[0]}-davr", periods.get((when[0],))
        elif _TOTAL_WORD.search(sentence) and isinstance(total, int | float):
            key, profit = "jami", float(total)
        else:
            continue
        if profit is None or profit == 0 or (profit < 0) == loss:
            continue
        said, actual = ("zarar", "foyda") if loss else ("foyda", "zarar")
        value = f"{profit:.6g}"
        out.append(
            {
                "subject": f"foyda (zarar): {key}",
                "claim": PROFIT_VERDICT,
                "computed": f"{key} bo‘yicha natijada {actual}: foyda (zarar) = {value}",
                "sentence": _quote(raw),
                "fix": f"{key} bo‘yicha «{said}» emas, «{actual}» deb yozing (foyda (zarar) = {value}).",
            }
        )
    return out


# Profitability has no statistical test: a test verdict in its text is invented (probe b, p1–p3).
PROFIT_NO_TEST = "natijada statistik test yo‘q"
_TEST_LANGUAGE = re.compile(
    r"(?<![\w'])h0(?![\w'])|(?<![\w'])p\s*(?:=|<|≤)\s*\d|rad\s+etil|p-qiymat|statistik\s+(?:test|ahamiyat)"
)
# Measure words and the result columns they may quote (probe b, p2 and p4: a price quoted as «xarajat», a
# per-tonne value as «1 gektar hisobiga», revenue growth as cost growth).
PROFIT_MEASURE = "raqam boshqa ko‘rsatkichga tegishli"
_MEASURE_WORDS = {
    "xarajat": re.compile(r"xarajat"),
    "daromad": re.compile(r"daromad|tushum"),
    "foyda": re.compile(r"foyda|(?<![\w'])zarar(?!siz)"),
    "narx": re.compile(r"(?<![\w'])narx"),
}
_MEASURE_COLUMNS = {  # column → (measure, per): per = "ha" | "unit" | None
    "costs": ("xarajat", None),
    "costs_per_ha": ("xarajat", "ha"),
    "unit_cost": ("xarajat", "unit"),
    "costs_growth_pct": ("xarajat", None),
    "costs_change_pct": ("xarajat", None),
    "amount": ("xarajat", None),
    "fixed_costs": ("xarajat", None),
    "variable_cost_per_unit": ("xarajat", "unit"),
    "costs_total": ("xarajat", None),
    "revenue": ("daromad", None),
    "revenue_per_ha": ("daromad", "ha"),
    "revenue_growth_pct": ("daromad", None),
    "revenue_change_pct": ("daromad", None),
    "revenue_total": ("daromad", None),
    "profit": ("foyda", None),
    "profit_per_ha": ("foyda", "ha"),
    "profit_per_unit": ("foyda", "unit"),
    "profit_change": ("foyda", None),
    "profit_total": ("foyda", None),
    "price": ("narx", "unit"),
}
_MEASURE_UZ = {
    "costs": "jami xarajat",
    "costs_per_ha": "xarajat 1 ga hisobiga",
    "unit_cost": "tannarx (1 birlik)",
    "costs_growth_pct": "xarajat o‘sishi, %",
    "costs_change_pct": "xarajat o‘zgarishi (birinchi davrdan oxirgisigacha), %",
    "amount": "xarajat moddasi summasi",
    "fixed_costs": "doimiy xarajat",
    "variable_cost_per_unit": "o‘zgaruvchan xarajat (1 birlik)",
    "costs_total": "jami xarajat",
    "revenue": "daromad",
    "revenue_per_ha": "daromad 1 ga hisobiga",
    "revenue_growth_pct": "daromad o‘sishi, %",
    "revenue_change_pct": "daromad o‘zgarishi (birinchi davrdan oxirgisigacha), %",
    "revenue_total": "jami daromad",
    "profit": "foyda (zarar)",
    "profit_per_ha": "foyda 1 ga hisobiga",
    "profit_per_unit": "foyda 1 birlik hisobiga",
    "profit_change": "foyda o‘zgarishi",
    "profit_total": "jami foyda (zarar)",
    "price": "o‘rtacha narx (1 birlik)",
}
_PER_HA = re.compile(r"gektar|(?<![\w'])ga\s+hisob")
_PER_UNIT = re.compile(r"tonna|birlik|(?<![\w'])(?:t|dona)\s+hisob")
_CLAUSE = re.compile(r"[,;:]\s+")
_YEAR = re.compile(r"^(?:19|20)\d\d$")


def _measure_locations(r: AnalysisResult) -> list[tuple[float, str, str | None]]:
    """(value, measure, per) of every number of the result that belongs to a measure; other numbers as
    (value, "", None), so that a number equal to an unrelated value is not judged."""
    out: list[tuple[float, str, str | None]] = []

    def add(column: str, v: object) -> None:
        if isinstance(v, int | float) and not isinstance(v, bool):
            measure, per = _MEASURE_COLUMNS.get(column, ("", None))
            out.append((float(v), measure, per))

    for k, v in r.summary.items():
        add(k, v)
    for t in r.tables:
        for row in t.rows:
            for col, v in zip(t.columns, row, strict=False):
                add(col, v)
    return out


def _profit_measure_findings(sentences: list[tuple[str, str]], r: AnalysisResult) -> list[dict[str, str]]:
    if r.tool != "profitability":
        return []
    out: list[dict[str, str]] = []
    for sentence, raw in sentences:
        if _TEST_LANGUAGE.search(sentence):
            out.append(
                {
                    "subject": "statistik test",
                    "claim": PROFIT_NO_TEST,
                    "computed": "foyda va rentabellik — hisob-kitob: unda H0, p-qiymat yoki test yo‘q",
                    "sentence": _quote(raw),
                    "fix": "Bu gapni olib tashlang: natijada statistik test yo‘q.",
                }
            )
    locations = _measure_locations(r)
    for sentence, raw in sentences:
        per = "ha" if _PER_HA.search(sentence) else "unit" if _PER_UNIT.search(sentence) else None
        if _PER_HA.search(sentence) and _PER_UNIT.search(sentence):
            per = None
        current: str | None = None
        for clause in _CLAUSE.split(sentence):
            if "rentabel" in clause or "ulush" in clause:
                current = None
                continue
            named = [m for m, rx in _MEASURE_WORDS.items() if rx.search(clause)]
            if len(named) == 1:
                current = named[0]
            elif len(named) > 1:
                current = None
            if current is None:
                continue
            for n in extract_numbers(clause):
                token = n.token.lstrip("+-−")
                if _YEAR.match(token) or all(dec == 0 and v <= 10 for v, dec in n.candidates):
                    continue
                hits = [
                    (m, p, v)
                    for v0, dec in n.candidates
                    for v, m, p in locations
                    if _matches(v0, dec, [v]) and not (abs(abs(v0) - abs(v) * 100) < abs(abs(v0) - abs(v)))
                ]
                if not hits or any(m == "" for m, _, _ in hits):
                    continue
                same = [h for h in hits if h[0] == current]
                where = _measure_name(r, hits[0][2])
                if not same:
                    out.append(_measure_finding(raw, n.token, current, where))
                elif per and all(p is not None and p != per for _, p, _ in same):
                    said = "1 gektar" if per == "ha" else "1 birlik"
                    out.append(_measure_finding(raw, n.token, f"{current} ({said} hisobiga)", where))
    return out


def _measure_name(r: AnalysisResult, value: float) -> str:
    for k, v in r.summary.items():
        if isinstance(v, int | float) and v == value and k in _MEASURE_UZ:
            return _MEASURE_UZ[k]
    for t in r.tables:
        for row in t.rows:
            for col, v in zip(t.columns, row, strict=False):
                if isinstance(v, int | float) and v == value and col in _MEASURE_UZ:
                    return f"{_MEASURE_UZ[col]} ({row[0]})"
    return "boshqa ko‘rsatkich"


def _measure_finding(raw: str, token: str, said: str, where: str) -> dict[str, str]:
    return {
        "subject": f"ko‘rsatkich: «{token}»",
        "claim": PROFIT_MEASURE,
        "computed": f"«{token}» natijada — {where}; gapda «{said}» deyilgan",
        "sentence": _quote(raw),
        "fix": f"«{token}» ni «{where}» deb yozing yoki gapdagi ko‘rsatkich uchun jadvaldagi qiymatni oling.",
    }


def check_claims(
    text: str, r: AnalysisResult, *, period: Period | None = None, contexts: Iterable[str] = ()
) -> ClaimCheck:
    """`period`: the time unit of the analysed data (the text must not call annual steps months or quarters);
    `contexts`: the question and labels shown to the model (a unit word used there is not flagged)."""
    contexts = list(contexts)
    facts = _test_facts(r) + _coef_facts(r) + _state_facts(r)
    preferred = r.summary.get("preferred_model")
    chosen = _MODELS.get(str(preferred)) if preferred else None
    others = [rx for name, rx in _MODELS.items() if name != preferred] if chosen else []
    report = ClaimCheck()
    sentences = [(_norm(raw.strip()), raw) for raw in _SENTENCE.split(text or "")]
    sentences = [(s, raw) for s, raw in sentences if s]
    for sentence, raw in sentences:
        segments = _segments(sentence, facts) if facts else []
        twice = _self_contradiction(sentence)
        if not segments and twice is None:
            continue
        report.checked += 1
        if twice is not None:
            report.contradictions.append(
                {
                    "subject": "H0 xulosasi",
                    "claim": twice[0],
                    "computed": twice[1],
                    "sentence": _quote(raw),
                    "fix": SELF_CONTRADICTION_FIX,
                }
            )
        judged: set[tuple[str, str]] = set()
        other_model = (
            chosen is not None and any(rx.search(sentence) for rx in others) and not chosen.search(sentence)
        )
        for f, seg, tail in segments:
            if f.kind == "coef" and other_model:
                continue
            found = _judge(f, seg, tail)
            if found and (f.label, found[0]) not in judged:  # a fact named twice in one sentence counts once
                judged.add((f.label, found[0]))
                report.contradictions.append(
                    {
                        "subject": f.label,
                        "claim": found[0],
                        "computed": found[1],
                        "sentence": _quote(raw),
                        "fix": _fix(f, found[0], found[1]),
                    }
                )
    # One-sentence cases have both verdicts: skipped. When a table verdict already names one sentence of the
    # pair, the table knows which one is wrong: the pair finding (it quotes the later sentence, possibly the
    # right one) is dropped. Real model, 2026-12-26 before-run on develop (did1): the pair rule quoted the
    # right «… rad etilmadi» sentence, the rewrite reworded it and kept the wrong «… rad etildi» (δ's p).
    judged_sentences = {c["sentence"] for c in report.contradictions}
    report.contradictions += [
        c
        for c in _same_h0_findings(text)
        if c["sentence"] not in judged_sentences
        and not any(f"«{q}»" in c["computed"] for q in judged_sentences)
    ]
    report.contradictions += _johansen_findings(sentences, r)
    report.contradictions += _absent_test_findings(sentences, r)
    report.contradictions += _engle_granger_findings(sentences, r)
    report.contradictions += _eg_coefficient_findings(sentences, r)
    report.contradictions += _did_findings(sentences, r)
    report.contradictions += _fevd_findings(sentences, r)
    report.contradictions += _fevd_period_findings(sentences, r)
    report.contradictions += _var_findings(sentences, r)
    report.contradictions += _probability_findings(text or "", r)
    report.contradictions += _fraction_percent_findings(text or "", r, contexts)
    report.contradictions += _profit_findings(sentences, r)
    report.contradictions += _profit_measure_findings(sentences, r)
    warned = _warning_finding(sentences, r)
    if warned is not None:
        report.contradictions.append(warned)
    if period is not None:
        report.contradictions += _period_findings(sentences, period, contexts)
    return report
