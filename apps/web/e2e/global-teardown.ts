// Deletes the temporary user; its conversations, datasets, runs, library items and deep research runs
// are removed with it (ON DELETE CASCADE). The tests also delete what they create.
import { rmSync } from "node:fs";

import { appCli, STORAGE_STATE } from "./env";

export default async function globalTeardown(): Promise<void> {
  rmSync(STORAGE_STATE, { force: true });
  const email = process.env.E2E_EMAIL;
  if (email) appCli(["delete-user", "--email", email]);
}
