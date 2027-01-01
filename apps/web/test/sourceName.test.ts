import assert from "node:assert/strict";
import test from "node:test";
import { authorsOf, sourceName } from "@/lib/sourceName";

const collection = { document_title: "Konferensiya to‘plami" };

test("a part of a collection is named by its authors and title, then the collection", () => {
  const article = { title: "RAQAMLI BANK", authors: ["Karimov Anvar", "Usmonova Barno"] };
  assert.equal(
    sourceName({ ...collection, article }),
    "Karimov Anvar, Usmonova Barno. RAQAMLI BANK // Konferensiya to‘plami",
  );
  assert.equal(authorsOf({ title: "X", authors: ["A", "B", "C", "D"] }), "A, B, C va b.");
});

test("any other document keeps its own name, also in answers saved before", () => {
  assert.equal(sourceName(collection), "Konferensiya to‘plami");
  assert.equal(sourceName({ ...collection, article: null }), "Konferensiya to‘plami");
});
