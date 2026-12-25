// Unit tests of the password form checks (src/lib/passwordForm.ts): pure functions, no stack, no network.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/passwordForm.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { newPasswordProblem, optionalPasswordProblem } from "@/lib/passwordForm";

test("newPasswordProblem: too short > mismatch > same as current; a valid change passes", () => {
  assert.equal(newPasswordProblem("eski-parol-1", "qisqa", "qisqa"), uz.account.tooShort);
  assert.equal(newPasswordProblem("eski-parol-1", "yangi-parol-1", "yangi-parol-2"), uz.account.mismatch);
  assert.equal(newPasswordProblem("eski-parol-1", "eski-parol-1", "eski-parol-1"), uz.account.same);
  assert.equal(newPasswordProblem("eski-parol-1", "yangi-parol-1", "yangi-parol-1"), null);
  assert.equal(newPasswordProblem("x", "12345678", "12345678"), null); // exactly 8 characters is enough
});

test("optionalPasswordProblem: empty means generate; short is refused", () => {
  assert.equal(optionalPasswordProblem(""), null);
  assert.equal(optionalPasswordProblem("1234567"), uz.account.tooShort);
  assert.equal(optionalPasswordProblem("12345678"), null);
});

test("account and admin texts are Uzbek and complete", () => {
  assert.match(uz.account.done(2), /2 ta seans/);
  assert.equal(uz.account.done(0), "Parol o‘zgartirildi.");
  assert.match(uz.admin.temp.note, /qayta ko‘rsatilmaydi/);
  assert.match(uz.admin.confirmReset("a@b.uz"), /a@b\.uz/);
});
