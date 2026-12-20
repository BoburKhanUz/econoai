// Creates a temporary user in the running stack and stores its session cookie for the tests.
import { randomBytes } from "node:crypto";
import { mkdirSync } from "node:fs";
import path from "node:path";

import { request, type FullConfig } from "@playwright/test";

import { appCli, STORAGE_STATE } from "./env";

async function waitForStack(baseURL: string, timeoutMs = 60_000): Promise<void> {
  const ctx = await request.newContext({ baseURL });
  const deadline = Date.now() + timeoutMs;
  let last = "";
  try {
    while (Date.now() < deadline) {
      try {
        const r = await ctx.get("/api/health", { timeout: 5_000 });
        if (r.ok()) return;
        last = `HTTP ${r.status()}`;
      } catch (e) {
        last = String(e);
      }
      await new Promise((res) => setTimeout(res, 2_000));
    }
  } finally {
    await ctx.dispose();
  }
  throw new Error(`stack is not reachable at ${baseURL}/api/health (${last}); start it with docker compose up -d --wait`);
}

export default async function globalSetup(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0].use.baseURL ?? "http://localhost:3000";
  await waitForStack(baseURL);

  const email = `e2e-${randomBytes(4).toString("hex")}@example.invalid`;
  const password = randomBytes(18).toString("base64url");
  appCli(["create-user", "--email", email, "--name", "E2E Sinov", "--password-stdin"], `${password}\n`);
  // Read by the tests (workers inherit the runner's environment) and by global-teardown.ts.
  process.env.E2E_EMAIL = email;
  process.env.E2E_PASSWORD = password;

  try {
    const ctx = await request.newContext({ baseURL });
    const r = await ctx.post("/api/auth/login", { data: { email, password } });
    if (r.status() !== 200) throw new Error(`login of the temporary user failed: HTTP ${r.status()} ${await r.text()}`);
    mkdirSync(path.dirname(STORAGE_STATE), { recursive: true });
    await ctx.storageState({ path: STORAGE_STATE });
    await ctx.dispose();
  } catch (e) {
    appCli(["delete-user", "--email", email]);
    throw e;
  }
}
