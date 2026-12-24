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
from dataclasses import dataclass, field
from typing import Any

from app.analysis.diagnostics import ALPHA, H1_WORDING, TEST_FINDINGS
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
_NEGATED_AFTER = re.compile(
    r"[^\w,;:]*(?:" + _CLAUSE_WORD + r"\s+){0,6}?(?:qiyin|mushkul|emas\b|yo'q\b|[\w']+ma(?:ydi|gan|di)\b)"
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
    terms = [(str(row[0]), row[4]) for row in table.rows if str(row[0]).lower() not in _INTERCEPT]
    stems = [re.sub(r"^(?:ln|log)_", "", term) for term, _ in terms]
    facts: list[_Fact] = []
    for (term, p), stem in zip(terms, stems, strict=True):
        if p is None:
            continue
        words = [term, term.replace("_", " ")]
        if stem != term and len(stem) >= 5 and stems.count(stem) == 1:
            words.append(stem.replace("_", " "))
        alts = [re.escape(_norm(w)) + r"\w*" for w in dict.fromkeys(words)]
        mention = re.compile(r"(?<![\w])(?:" + "|".join(alts) + r")")
        facts.append(_Fact("coef", term, mention, float(p) < ALPHA, float(p)))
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


def check_claims(text: str, r: AnalysisResult) -> ClaimCheck:
    facts = _test_facts(r) + _coef_facts(r) + _state_facts(r)
    preferred = r.summary.get("preferred_model")
    chosen = _MODELS.get(str(preferred)) if preferred else None
    others = [rx for name, rx in _MODELS.items() if name != preferred] if chosen else []
    report = ClaimCheck()
    if not facts:
        return report
    for raw in _SENTENCE.split(text):
        sentence = _norm(raw.strip())
        if not sentence:
            continue
        segments = _segments(sentence, facts)
        if not segments:
            continue
        report.checked += 1
        judged: set[tuple[str, str]] = set()
        other_model = any(rx.search(sentence) for rx in others) and not chosen.search(sentence)
        for f, seg, tail in segments:
            if f.kind == "coef" and other_model:
                continue
            found = _judge(f, seg, tail)
            if found and (f.label, found[0]) not in judged:  # a fact named twice in one sentence counts once
                judged.add((f.label, found[0]))
                quote = " ".join(raw.split())
                report.contradictions.append(
                    {
                        "subject": f.label,
                        "claim": found[0],
                        "computed": found[1],
                        "sentence": quote[:200] + ("…" if len(quote) > 200 else ""),
                    }
                )
    return report
