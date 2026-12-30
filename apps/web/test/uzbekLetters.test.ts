// Unit tests of src/lib/uzbekLetters.ts (the same cases as services/api/tests/unit/test_plain_math.py).
import assert from "node:assert/strict";
import { test } from "node:test";

import { uzbekLetters } from "@/lib/uzbekLetters";

test("uzbekLetters: o', g' and the tutuq belgisi as the orthography writes them", () => {
  assert.equal(uzbekLetters("Qishloq xo'jaligiga ta'sir qiladi, to`g`ri"), "Qishloq xo‘jaligiga ta’sir qiladi, to‘g‘ri");
  assert.equal(uzbekLetters("O'zbekiston, O’zbekiston, Oʻzbekiston"), "O‘zbekiston, O‘zbekiston, O‘zbekiston");
  assert.equal(uzbekLetters("bo‘lsa, ma’lumot"), "bo‘lsa, ma’lumot");
  // quotes and codes stay
  assert.equal(uzbekLetters("'narx' ustuni, 5' va x' = 2"), "'narx' ustuni, 5' va x' = 2");
});
