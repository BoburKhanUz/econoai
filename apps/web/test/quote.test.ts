import assert from "node:assert/strict";
import { test } from "node:test";

import { claimAt, claimOf, markClaim } from "@/lib/quote";

// A passage of a real World Bank report (Uzbekistan CCDR, p. 48) and what the local model wrote from it.
const PASSAGE =
  "Low water productivity is among several probable causes of low TFP in agriculture. Agriculture is a major water user. " +
  "Cotton and wheat cover 37 percent of arable land (Table 3.2) but consume 90 percent of water in agriculture, totaling 2.1 percent of GDP in 2016. " +
  "There are other economic links. Hydropower accounts for 10-15 percent of electricity generation.";
const marked = (passage: string, claim: string) =>
  markClaim(passage, claim)
    .filter((p) => p.marked)
    .map((p) => p.text.trim());

test("claimOf: the sentence with the marker, without markers and bold", () => {
  const text = "Kitob suvni tejashni so‘raydi [2]. Paxta va bug‘doy **90 foiz** suvni oladi [1, 3]. Boshqa gap.";
  assert.equal(claimOf(text, 3).trim().replace(/\s+/g, " "), "Paxta va bug‘doy 90 foiz suvni oladi .");
  assert.match(claimOf(text, 2), /suvni tejashni/);
  assert.doesNotMatch(claimOf(text, 2), /90/);
  assert.match(claimOf("Uchala manbada bor [2–4].", 3), /Uchala/); // inside a range
});

test("claimAt: of several sentences in a line, the one the clicked marker closes", () => {
  const line = "O‘lim kamaymoqda [1]. Har yili **600** kishi vafot etadi [1]. Bu YIMning 0.1 foizi [1].";
  assert.match(claimAt(line.slice(0, line.indexOf("etadi [1]") + 9)), /^Har yili 600 kishi vafot etadi/);
  assert.match(claimAt("Bozor ochildi. [2]"), /Bozor ochildi/); // the marker after the full stop
});

test("markClaim: an Uzbek claim finds its English sentence by the numbers", () => {
  const [only, ...rest] = marked(PASSAGE, "Paxta va bug‘doy yerning 37 foizini egallaydi, lekin suvning 90 foizini ishlatadi");
  assert.match(only, /^Cotton and wheat/);
  assert.equal(rest.length, 0);
  assert.match(marked(PASSAGE, "YalMning 2,1 foizi")[0], /2\.1 percent/); // decimal comma
  // one digit is too common to tell sentences apart, one digit of percent is not
  const summary = "Land degradation costs 4 percent of GDP. There are 4 themes. Air pollution costs 6 percent of GDP.";
  assert.deepEqual(marked(summary, "Yer degradatsiyasi YIMning 4 foiziga teng"), ["Land degradation costs 4 percent of GDP."]);
  assert.deepEqual(marked(summary, "Kitobda 4 ta mavzu bor"), []);
  assert.match(marked("Jami 1,200 ta korxona bor. Boshqa gap.", "1 200 ta korxona")[0], /1,200/);
});

test("markClaim: the text itself is never changed", () => {
  for (const claim of ["37 foiz", "hech narsa", ""]) {
    assert.equal(
      markClaim(PASSAGE, claim)
        .map((p) => p.text)
        .join(""),
      PASSAGE,
    );
  }
});

test("markClaim: nothing is marked when it is not clear which sentence was meant", () => {
  assert.deepEqual(marked(PASSAGE, "Suvni tejash ustuvor vazifa"), []); // no number, another language
  assert.deepEqual(marked(PASSAGE, "2016-yilda 3 ta chora ko‘rildi"), []); // a year and a single digit are not enough
  assert.deepEqual(marked("Ulushi 50 foiz. Bu yerda ham 50 foiz. Yana 50 foiz.", "50 foiz"), []);
});

test("markClaim: words decide when both texts are in one language", () => {
  const uz = "Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi. Pul o‘tkazmalari iste’molni barqarorlashtiradi.";
  assert.deepEqual(marked(uz, "Tasodifiy va qat’iy effektlar modelini tanlash uchun Hausman testi kerak"), [
    "Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi.",
  ]);
});
