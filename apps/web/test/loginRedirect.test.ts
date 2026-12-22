// Unit tests of the login return path (FE-5): safeNext() is the open-redirect guard of /login?next=...,
// loginUrl() builds the redirect used by protected pages (useRequireUser) and by an ended session (api.ts).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/loginRedirect.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { loginUrl, safeNext } from "@/lib/api";

test("safeNext: same-origin paths keep their query and hash", () => {
  for (const ok of ["/analysis", "/research#chuqur", "/analysis?dataset=1#run-2", "/documents/", "/"]) {
    assert.equal(safeNext(ok), ok);
  }
  // Dot segments are resolved, still on this site.
  assert.equal(safeNext("/a/../reports"), "/reports");
  assert.equal(safeNext("/%2e%2e/search"), "/search");
});

test("safeNext: other hosts, schemes and parser tricks fall back to /chat", () => {
  const bad = [
    null,
    "",
    "analysis",
    "https://evil.example",
    "http:/evil.example",
    "//evil.example",
    "//evil.example/analysis",
    "/\\evil.example",
    "/\\/evil.example",
    "\\\\evil.example",
    "/\t/evil.example",
    "/\n/evil.example",
    "/\r\n/evil.example",
    " /analysis",
    "javascript:alert(1)",
    "/x".padEnd(3000, "x"),
  ];
  for (const b of bad) assert.equal(safeNext(b), "/chat", JSON.stringify(b));
});

test("safeNext: the login and register forms are not a return target", () => {
  for (const loop of ["/login", "/login?next=%2Fanalysis", "/register", "/register#x"]) {
    assert.equal(safeNext(loop), "/chat");
  }
});

test("loginUrl: protected page without a session → /login?next=<path>", () => {
  assert.equal(loginUrl("/analysis"), "/login?next=%2Fanalysis");
  assert.equal(loginUrl("/research#chuqur"), "/login?next=%2Fresearch%23chuqur");
  assert.equal(loginUrl("/analysis?dataset=1#run-2"), "/login?next=%2Fanalysis%3Fdataset%3D1%23run-2");
  assert.equal(loginUrl("/chat"), "/login?next=%2Fchat");
});

test("loginUrl: an ended session adds expired=1; an unsafe path is dropped", () => {
  assert.equal(loginUrl("/search", true), "/login?next=%2Fsearch&expired=1");
  assert.equal(loginUrl("//evil.example"), "/login");
  assert.equal(loginUrl("/login", true), "/login?expired=1");
});

test("loginUrl round trip: the login form reads back exactly the path that is opened afterwards", () => {
  for (const path of ["/analysis", "/research#chuqur", "/analysis?dataset=1#run-2"]) {
    const next = new URL(loginUrl(path), "http://localhost").searchParams.get("next");
    assert.equal(safeNext(next), path);
  }
});
