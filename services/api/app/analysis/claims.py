"""Deterministic check of what an AI text says about computed test results and coefficients (N-2, N-5).

The number check (`numbers.py`) proves that every number in a text is real; it cannot see a real number put
into a wrong sentence. This check reads the sentences that name a computed test or coefficient and compares
the claim with the computation:

- test verdict: «H0 rad etildi» / «H0 rad etilmadi» against the computed conclusion (diagnostics table,
  Hausman test);
- inverted H0: the alternative hypothesis written as H0 (seen on the real model: «gomoskedastik emasligi
  haqidagi H0» for Breusch–Pagan, whose H0 is homoskedasticity);
- coefficient significance: a coefficient with p ≥ 0.05 described as an established effect («ijobiy ta’sir
  kuzatiladi») or as «ahamiyatli», and a coefficient with p < 0.05 described as «ahamiyatsiz».

Only sentences that name the test or the variable are judged, and only by fixed word patterns: a sentence the
patterns do not understand is left alone (no finding), so the check can miss a wrong sentence but should not
flag a correct one. Every finding names the sentence, the claim and the computed value.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.analysis.diagnostics import ALPHA, H1_WORDING, TEST_FINDINGS
from app.analysis.periods import Period
from app.analysis.types import AnalysisResult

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
_NEGATED_AFTER = re.compile(
    r"[^\w,;:]*(?:" + _CLAUSE_WORD + r"\s+){0,6}?"
    r"(?:qiyin|mushkul|emas\b|yo'q\b|[\w']+ma(?:ydi|gan|di|sligi\w*|slik\w*)\b)"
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
    r"(?:ta'sir|bog'liqlik|bog'lanish|aloqa)\w*\s+(?:\w+\s+)?(?:(?:kuzatil|aniqlan|ko'rsat|tasdiqlan|isbotlan)(?!ma)|mavjud|bor\b)"
    r"|\b(?:oshiradi|kamaytiradi|ta'sir\s+qiladi|ta'sir\s+ko'rsatadi)\b"
)
# Words that make an effect sentence about an insignificant coefficient a hedged one (not a claim).
_HEDGE = re.compile(
    r"ahamiyatsiz|ahamiyatli\s+emas|ahamiyatga\s+ega\s+emas|tasdiqlanmadi|aniqlanmadi|kuzatilmadi|mumkin"
    r"|ehtimol|taxmin|ishonchli\s+emas|yo'nalish|emas\b|yo'q\b|asos\s+bermaydi|xulosa\s+qilib\s+bo'lmaydi"
    r"|rad\s+etilma|\w+ma(?:ydi|di|gan)\b"
)
# A finding followed by these words is not stated as a finding («avtokorrelyatsiya bor bo‘lishi mumkin»).
_FINDING_HEDGE = re.compile(r"^\W*(?:\w+\s+){0,2}?(?:mumkin|ehtimol|deb\s+(?:aytib|xulosa))")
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
    return facts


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
    r"|(?:mavjudlig|borlig)\w*\s+(?:\S+\s+){0,2}?(?:ko'rsat|aniqlan|tasdiqlan|bildir|isbotla|dalolat)(?!ma)\w*)"
    r"|kointegratsiyalangan(?![\w'])(?!\s+emas)"
)
_EQ_HEDGE = re.compile(
    r"mumkin|ehtimol|shubha|ishonchsiz|ishonchli\s+emas|ehtiyot|sun'iy|emas\b|yo'q\b|bo'lmaydi"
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


def _quote(raw: str) -> str:
    quote = " ".join(raw.split())
    return quote[:200] + ("…" if len(quote) > 200 else "")


def check_claims(
    text: str, r: AnalysisResult, *, period: Period | None = None, contexts: Iterable[str] = ()
) -> ClaimCheck:
    """`period`: the time unit of the analysed data (the text must not call annual steps months or quarters);
    `contexts`: the question and labels shown to the model (a unit word used there is not flagged)."""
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
    report.contradictions += _same_h0_findings(text)  # one-sentence cases have both verdicts: skipped
    report.contradictions += _johansen_findings(sentences, r)
    report.contradictions += _absent_test_findings(sentences, r)
    warned = _warning_finding(sentences, r)
    if warned is not None:
        report.contradictions.append(warned)
    if period is not None:
        report.contradictions += _period_findings(sentences, period, contexts)
    return report
