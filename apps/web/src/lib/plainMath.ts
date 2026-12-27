// LaTeX the local model writes despite the prompt ("$R^2$", "$\text{ln\_Investitsiya}$", "$1.18\text{e-}16$",
// "VIF $\approx 11.9$"). The web UI has no math renderer, so it would show the raw markup. This turns the common
// pieces into plain text for display only: the backend checks (numbers, claims) still read the original text.

const SUPERSCRIPT: Record<string, string> = {
  "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "-": "⁻", "+": "⁺",
};

const SYMBOLS: [RegExp, string | ((m: string) => string)][] = [
  [/\\approx(?![A-Za-z])/g, "≈"],
  [/\\times(?![A-Za-z])/g, "×"],
  [/\\cdot(?![A-Za-z])/g, "·"],
  [/\\(?:leq|le)(?![A-Za-z])/g, "≤"],
  [/\\(?:geq|ge)(?![A-Za-z])/g, "≥"],
  [/\\(?:neq|ne)(?![A-Za-z])/g, "≠"],
  [/\\pm(?![A-Za-z])/g, "±"],
  [/\\to(?![A-Za-z])|\\rightarrow(?![A-Za-z])/g, "→"],
  [/\\(?:alpha)(?![A-Za-z])/g, "α"],
  [/\\(?:beta)(?![A-Za-z])/g, "β"],
  [/\\(?:varepsilon|epsilon)(?![A-Za-z])/g, "ε"],
  [/\\(?:sigma)(?![A-Za-z])/g, "σ"],
  [/\\(?:chi)(?![A-Za-z])/g, "χ"],
  [/\\(?:Delta)(?![A-Za-z])/g, "Δ"],
  [/\\(?:ln|log|exp)(?![A-Za-z])/g, (m) => m.slice(1)],
];

const WRAP = /\\(?:text|textrm|textit|textbf|mathrm|mathit|mathbf|operatorname|rm)\s*\{([^{}]*)\}/g;

function superscript(s: string): string | null {
  const chars = [...s];
  return chars.every((c) => c in SUPERSCRIPT) ? chars.map((c) => SUPERSCRIPT[c]).join("") : null;
}

/** Plain-text form of the LaTeX math in `text`; text without a backslash, `$` or `^{` is returned unchanged. */
export function plainMath(text: string): string {
  if (!/[\\$]|\^\{/.test(text)) return text;
  let out = text;
  // "$$...$$" and TeX-style "$...$" (no space just inside the delimiters, not right after a digit), so dollar
  // amounts in prose ("100$ dan 200$ gacha", "$100 va $200") and the World Bank's
  // "(current US$)" are left alone.
  out = out.replace(/\$\$([^$\n]{1,200}?)\$\$/g, "$1");
  out = out.replace(/(?<![\d$\\]|US)\$(?![\s$])([^$\n]{1,200}?)(?<![\s\\])\$(?!\d)/g, "$1");
  for (let i = 0; i < 3; i++) out = out.replace(WRAP, "$1"); // up to 3 levels: \text{\textit{..}}
  out = out.replace(/\\([_%&#$])/g, "$1"); // \_ \% \& \# \$
  for (const [re, rep] of SYMBOLS) out = typeof rep === "string" ? out.replace(re, rep) : out.replace(re, rep);
  out = out.replace(/\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, "($1)/($2)");
  // x^2, x^{-24}, 10^{-3} → superscripts when every character has one; otherwise "^(...)"
  out = out.replace(/\^\{([^{}]{1,8})\}|\^([0-9+-])/g, (m, braced: string | undefined, single: string | undefined) => {
    const s = braced ?? single ?? "";
    return superscript(s.replace(/\s+/g, "")) ?? `^(${s})`;
  });
  out = out.replace(/_\{([^{}]{1,60})\}/g, "_$1"); // β_{investitsiya} → β_investitsiya
  out = out.replace(/\\[,;:! ]/g, " "); // LaTeX spacing commands
  out = out.replace(/\{,\}/g, ","); // 3{,}5 → 3,5
  return out;
}
