// Unit tests of src/lib/plainMath.ts (display-only cleanup of LaTeX the local model writes).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/plainMath.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { plainMath } from "@/lib/plainMath";

test("plainMath: sentences the real model wrote (N-1, N-2/N-5 probes) become plain text", () => {
  assert.equal(
    plainMath("$\\text{ln\\_Investitsiya}$ koeffitsiyenti $0.8564$ ni tashkil etadi va $p$ qiymati $1.25e-06$"),
    "ln_Investitsiya koeffitsiyenti 0.8564 ni tashkil etadi va p qiymati 1.25e-06",
  );
  assert.equal(plainMath("Umumiy natijada $R$ kvadrati $0.9916$ ga teng"), "Umumiy natijada R kvadrati 0.9916 ga teng");
  assert.equal(plainMath("bu $\\mathrm{R}^2$ qiymati 0.9916"), "bu R² qiymati 0.9916");
  assert.equal(plainMath("$p$-qiymati $1.18\\text{e-}16$ bo'lib"), "p-qiymati 1.18e-16 bo'lib");
  assert.equal(plainMath("Multikollinearlik (VIF $\\approx 11.9$)"), "Multikollinearlik (VIF ≈ 11.9)");
  assert.equal(plainMath("($\\text{Durbin–Watson} = 1.15$)"), "(Durbin–Watson = 1.15)");
  assert.equal(plainMath("$p = 3.50124\\mathrm{e}-24 < 0.05$"), "p = 3.50124e-24 < 0.05");
});

test("plainMath: powers, symbols and spacing", () => {
  assert.equal(plainMath("$3.5 \\times 10^{-24}$"), "3.5 × 10⁻²⁴");
  assert.equal(plainMath("$x^{ab}$"), "x^(ab)");
  assert.equal(plainMath("$\\alpha = 0.05$, $\\beta_1 \\geq 0$"), "α = 0.05, β_1 ≥ 0");
  assert.equal(plainMath("H0: $\\beta_{\\text{investitsiya}} = 0$"), "H0: β_investitsiya = 0");
  assert.equal(plainMath("$3{,}5$ va $12\\,345$"), "3,5 va 12 345");
  assert.equal(plainMath("$\\frac{a}{b}$"), "(a)/(b)");
  assert.equal(plainMath("$\\ln Y$"), "ln Y");
  assert.equal(plainMath("o‘sish 5\\% ga"), "o‘sish 5% ga");
});

test("plainMath: text without math and dollar amounts in prose are unchanged", () => {
  for (const s of [
    "Oddiy matn [1] va p = 0.05.",
    "Narx 100$ dan 200$ gacha oshdi.",
    "Eksport $100 mln va $200 mln bo‘ldi.",
    "**Qalin** va *kursiv* matn",
    "",
  ]) {
    assert.equal(plainMath(s), s);
  }
});
