"""LaTeX the local model writes despite the prompt (such as an escaped r_squared between dollar signs) as plain
text for the Word report. The same rules as apps/web/src/lib/plainMath.ts, so the report and the screen show the
same text; the number and claim checks read the original."""

import re

_SUPERSCRIPT = str.maketrans("0123456789-+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺")
_NAMES = {
    "approx": "≈",
    "times": "×",
    "cdot": "·",
    "leq": "≤",
    "le": "≤",
    "geq": "≥",
    "ge": "≥",
    "neq": "≠",
    "ne": "≠",
    "pm": "±",
    "to": "→",
    "rightarrow": "→",
    "alpha": "α",
    "beta": "β",
    "varepsilon": "ε",
    "epsilon": "ε",
    "sigma": "σ",
    "chi": "χ",
    "Delta": "Δ",
    "ln": "ln",
    "log": "log",
    "exp": "exp",
}
_NAME = re.compile(rf"\\({'|'.join(_NAMES)})(?![A-Za-z])")
_WRAP = re.compile(r"\\(?:text|textrm|textit|textbf|mathrm|mathit|mathbf|operatorname|rm)\s*\{([^{}]*)\}")
# TeX-style "$...$": no space just inside, not right after a digit, so «100$ dan 200$ gacha» and the World
# Bank's "(current US$)" stay as they are.
_DISPLAY = re.compile(r"\$\$([^$\n]{1,200}?)\$\$")
_INLINE = re.compile(r"(?<![\d$\\])(?<!US)\$(?![\s$])([^$\n]{1,200}?)(?<![\s\\])\$(?!\d)")
_POWER = re.compile(r"\^\{([^{}]{1,8})\}|\^([0-9+-])")


def _power(m: re.Match) -> str:
    s = m.group(1) or m.group(2)
    digits = re.sub(r"\s+", "", s)
    return digits.translate(_SUPERSCRIPT) if re.fullmatch(r"[0-9+-]+", digits) else f"^({s})"


def plain_math(text: str) -> str:
    if not re.search(r"[\\$]|\^\{", text):
        return text
    out = _INLINE.sub(r"\1", _DISPLAY.sub(r"\1", text))
    for _ in range(3):  # up to 3 levels: \text{\textit{..}}
        out = _WRAP.sub(r"\1", out)
    out = re.sub(r"\\([_%&#$])", r"\1", out)
    out = _NAME.sub(lambda m: _NAMES[m.group(1)], out)
    out = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", out)
    out = _POWER.sub(_power, out)
    out = re.sub(r"_\{([^{}]{1,60})\}", r"_\1", out)  # β_{investitsiya} -> β_investitsiya
    out = re.sub(r"\\[,;:! ]", " ", out)
    return out.replace("{,}", ",")
