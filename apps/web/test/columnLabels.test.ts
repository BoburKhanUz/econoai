// Unit tests of the column-meaning helpers (SIAT `siat_<id>` columns): pure functions, no stack, no backend mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/columnLabels.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { columnLabels, columnOption, usedColumns } from "@/lib/columnLabels";

const columns = [
  { name: "hudud", type: "text" },
  { name: "Yil", type: "integer" },
  { name: "siat_1299", type: "numeric" },
  { name: "siat_1326", type: "numeric" },
] as never;

test("columnLabels: name and unit only from the stored source metadata", () => {
  const ds = {
    columns,
    provenance: {
      source: "siat",
      indicator_meta: {
        "1299": {
          column: "siat_1299",
          name: "Yalpi  ichki (hududiy)\nmahsulot",
          unit: "mlrd so‘m",
        },
        "1326": {
          column: "siat_1326",
          name: "Asosiy kapitalga investitsiyalar",
          unit: "",
        },
        "9": { column: "siat_9", name: "Not in the dataset", unit: "x" },
        "10": { column: "Yil", name: "  " },
      },
    },
  };
  assert.deepEqual(columnLabels(ds), {
    siat_1299: "Yalpi ichki (hududiy) mahsulot, mlrd so‘m",
    siat_1326: "Asosiy kapitalga investitsiyalar",
  });
});

test("columnLabels: nothing is guessed without metadata", () => {
  assert.deepEqual(columnLabels(null), {});
  assert.deepEqual(columnLabels({ columns, provenance: null }), {});
  assert.deepEqual(
    columnLabels({ columns, provenance: { source: "worldbank" } }),
    {},
  );
  assert.deepEqual(
    columnLabels({ columns, provenance: { indicator_meta: ["x"] } }),
    {},
  );
});

test("columnLabels: a label is capped at 200 characters", () => {
  const ds = {
    columns,
    provenance: {
      indicator_meta: { a: { column: "siat_1299", name: "a".repeat(300) } },
    },
  };
  assert.equal(columnLabels(ds).siat_1299.length, 200);
});

test("columnOption and usedColumns", () => {
  const labels = { siat_1299: "YaHM, mlrd so‘m" };
  assert.equal(
    columnOption("siat_1299", labels),
    "YaHM, mlrd so‘m (siat_1299)",
  );
  assert.equal(columnOption("Yil", labels), "Yil");
  assert.deepEqual(
    usedColumns({
      y: "siat_1299",
      x: ["siat_1326", "siat_1299"],
      entity: "hudud",
      time: "Yil",
      robust: "HC1",
    }),
    ["siat_1299", "siat_1326", "hudud", "Yil"],
  );
  assert.deepEqual(
    usedColumns({ value: "siat_1299", time: null, columns: [] }),
    ["siat_1299"],
  );
});

test("one indicator of several countries labels each country's column", () => {
  const meta = {
    label_uz: "YaIM",
    unit_uz: "AQSh dollari",
    columns: { yaim_uzb: "YaIM — O‘zbekiston", yaim_kaz: "YaIM — Qozog‘iston", gone: "x" },
  };
  const ds = {
    columns: [{ name: "yaim_uzb" }, { name: "yaim_kaz" }],
    provenance: { indicator_meta: { "NY.GDP.MKTP.CD": meta } },
  } as never;
  assert.deepEqual(columnLabels(ds), {
    yaim_uzb: "YaIM — O‘zbekiston, AQSh dollari",
    yaim_kaz: "YaIM — Qozog‘iston, AQSh dollari",
  });
});

test("the Uzbek name of an indicator the program chose comes first", () => {
  const meta = { column: "yaim", name: "GDP (current US$)", label_uz: "YaIM", unit: "x", unit_uz: "AQSh dollari" };
  const ds = { columns: [{ name: "yaim" }], provenance: { indicator_meta: { "NY.GDP.MKTP.CD": meta } } } as never;
  assert.deepEqual(columnLabels(ds), { yaim: "YaIM, AQSh dollari" });
});
