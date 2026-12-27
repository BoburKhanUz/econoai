// Settings and stack helpers shared by the config, global setup/teardown and the tests.
// The suite drives the REAL running stack (docker compose): no page.route / request mocking (CLAUDE.md rule 6).
import { execFileSync } from "node:child_process";
import path from "node:path";

/** Session cookie of the temporary user, written by global-setup.ts (git-ignored). */
export const STORAGE_STATE = path.join(__dirname, ".auth", "user.json");

/** Directory with docker-compose.yml and .env (repository root by default). */
const COMPOSE_DIR = process.env.E2E_COMPOSE_DIR ?? path.resolve(__dirname, "../../..");

/** `E2E_EXPECT_LLM=1`: a configured local model must answer (CI runs Ollama with a tiny model). */
export const EXPECT_LLM = process.env.E2E_EXPECT_LLM === "1";

/**
 * `E2E_EXPECT_CITATIONS=1` (with E2E_EXPECT_LLM=1): the model must put [n] citations in document answers. Set it for
 * the real demo model; CI leaves it unset (its tiny model with 64 output tokens writes no [n]: smoke `cited=[]`).
 */
export const EXPECT_CITATIONS = EXPECT_LLM && process.env.E2E_EXPECT_CITATIONS === "1";

/**
 * `E2E_EXPECT_PLAN=1` (with E2E_EXPECT_LLM=1): the model must choose a valid analysis tool from the question alone.
 * Set it for the real demo model; CI leaves it unset (its 0.5b model cannot write a valid plan).
 */
export const EXPECT_PLAN = EXPECT_LLM && process.env.E2E_EXPECT_PLAN === "1";

/** Backend messages that are not UI strings (src/i18n/uz.ts); the same texts scripts/smoke_test.py checks. */
export const BACKEND = {
  wrongPassword: "Email yoki parol noto‘g‘ri.",
  /** Cleaning report line of a long-format upload (services/api/app/datasets/parsing.py `to_long`). */
  longFormatReport: "Keng jadval uzun formatga o‘tkazildi",
  /** Refused document uploads (services/api/app/documents/service.py). */
  documentUnsupported: "Faqat PDF va Word (.docx) fayllar qabul qilinadi.",
  documentLegacyDoc: "Eski Word formati (.doc) qabul qilinmaydi. Faylni Word da .docx yoki PDF qilib saqlang.",
  documentEmpty: "Fayl bo‘sh.",
  /** services/api/app/references/service.py `save_doi` */
  invalidDoi: "DOI noto‘g‘ri. Masalan: 10.1016/j.worlddev.2010.10.006",
  /** Reference list heading of the DOCX report (services/api/app/reports/labels.py `REFERENCES`). */
  reportReferences: "Foydalanilgan adabiyotlar",
};

/**
 * `E2E_APP_CLI`: another command prefix for `app.cli`, for a backend that does not run in docker compose
 * (e.g. `uv run --directory <repo>/services/api python -m app.cli`; it inherits DATABASE_URL). Unset in CI.
 */
const APP_CLI = process.env.E2E_APP_CLI?.trim();

/** Runs `python -m app.cli ...` in the api container, like scripts/smoke_test.py does (or `E2E_APP_CLI`). */
export function appCli(args: string[], input = ""): string {
  const [cmd, ...prefix] = APP_CLI ? APP_CLI.split(/\s+/) : ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli"];
  return execFileSync(cmd, [...prefix, ...args], {
    cwd: APP_CLI ? undefined : COMPOSE_DIR,
    input,
    encoding: "utf8",
    timeout: 60_000,
    stdio: ["pipe", "pipe", "pipe"],
  });
}

/** Credentials of the temporary user (set by global-setup.ts in the runner, inherited by the workers). */
export function credentials(): { email: string; password: string } {
  const email = process.env.E2E_EMAIL;
  const password = process.env.E2E_PASSWORD;
  if (!email || !password) throw new Error("E2E_EMAIL / E2E_PASSWORD are not set: global setup did not run");
  return { email, password };
}
