import assert from "node:assert/strict";
import { test } from "node:test";

import { reportWarnings, splitNotes } from "@/lib/runNotes";

test("notes: only known method lines may be folded; warnings and unknown lines stay with the result", () => {
  const { caveats, method } = splitNotes([
    "Ishonch oralig‘i: 95%.",
    "Standart xatolar geteroskedastiklikka chidamli (HC1).",
    "Durbin–Watson = 0.30: qoldiqlarda avtokorrelyatsiya bo‘lishi mumkin (vaqt qatorlarida muhim).",
    "Kuzatuvlar soni kam (16); natijalar ishonchliligi cheklangan.",
    "VAR barqaror emas: modul bo‘yicha eng katta ildiz 1.1607.",
    "Keyin qo‘shiladigan noma’lum izoh",
  ]);
  assert.equal(method.length, 2);
  assert.equal(caveats.length, 4);
});

test("cleaning report: lost or repeated values are shown without a click", () => {
  const report = ["16 ta qator, 9 ta ustun olindi.", "«Aholi» ustunida 3 ta qiymat o‘qilmadi va bo‘sh deb olindi."];
  assert.deepEqual(reportWarnings(report), [report[1]]);
});
