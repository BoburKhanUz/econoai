// Browser-side client. All calls go to same-origin /api/*, proxied to the backend
// by src/app/api/[...path]/route.ts (no CORS, backend URL set at runtime).
// The session lives in an httpOnly cookie: JavaScript never sees the token.

import { uz } from "@/i18n/uz";
import type { AskSource } from "@/lib/askStream";

export type ComponentState = "ok" | "error" | "not_running";

export interface SystemStatus {
  version: string;
  env: string;
  database: { status: ComponentState; detail?: string };
  pgvector?: { status: ComponentState; version?: string; detail?: string };
  worker?: { status: ComponentState; last_seen_seconds_ago?: number; detail?: string };
}

export interface JobInfo {
  id: number;
  type: string;
  status: "queued" | "running" | "succeeded" | "failed";
  attempts: number;
  result: Record<string, unknown> | null;
  error: string | null;
}

export type ProviderState =
  | "ok"
  | "unreachable"
  | "unauthorized"
  | "model_missing"
  | "error"
  | "not_configured"
  | "disabled";

export interface LlmStatus {
  routing: "local_first" | "local_only" | "cloud_first";
  cloud_enabled: boolean;
  providers: {
    name: string;
    locality: "local" | "cloud";
    model: string | null;
    status: ProviderState;
    detail: string | null;
  }[];
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "user" | "admin";
}

export interface AdminUserRow {
  id: number;
  email: string;
  full_name: string;
  role: "user" | "admin";
  is_active: boolean;
  locked: boolean;
  active_sessions: number;
  created_at: string | null;
  last_login_at: string | null;
}

/** Admin panel overview: counts only (no user content). Days are in `activity_time_zone`. */
export interface AdminActivityDay {
  day: string;
  analysis: number;
  chat: number;
  documents: number;
  datasets: number;
  research: number;
}

export interface AdminOverview {
  users: { total: number; active: number; admins: number; logged_in_7d: number };
  sessions: { sessions: number; users: number };
  content: {
    datasets: number;
    analysis_runs: number;
    analysis_runs_7d: number;
    conversations: number;
    questions: number;
    answer_errors: number;
    saved_works: number;
  };
  documents: Record<string, number>;
  research_runs: Record<string, number>;
  jobs: Record<string, number>;
  activity: AdminActivityDay[];
  activity_time_zone: string;
}

export interface AdminUsageRow {
  id: number;
  email: string;
  full_name: string;
  role: "user" | "admin";
  is_active: boolean;
  last_login_at: string | null;
  datasets: number;
  documents: number;
  analysis_runs: number;
  conversations: number;
  questions: number;
  saved_works: number;
  research_runs: number;
  last_activity_at: string | null;
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed";

export interface AdminJob {
  id: number;
  type: string;
  status: JobStatus;
  attempts: number;
  max_attempts: number;
  error: string | null;
  created_at: string | null;
  updated_at: string | null;
  owner_email: string | null;
}

export type AuditAction = "user_created" | "role_changed" | "deactivated" | "activated" | "password_reset";

export interface AdminAuditEntry {
  id: number;
  actor_email: string;
  action: AuditAction;
  target_email: string;
  detail: Record<string, unknown>;
  created_at: string | null;
}

/** Created user or reset password; `temporary_password` is set only when the server generated it (shown once). */
export interface AdminPasswordResult {
  user: AdminUserRow;
  temporary_password: string | null;
}

export interface AdminNewUser {
  email: string;
  full_name: string;
  role: "user" | "admin";
  /** Omitted: the server generates a temporary password. */
  password?: string;
}

export interface Conversation {
  id: string;
  title: string;
  local_only: boolean;
  local_only_reason: "user" | "sensitive_data" | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  status: "complete" | "partial" | "error";
  provider: string | null;
  model: string | null;
  locality: "local" | "cloud" | null;
  route_reason: string | null;
  error_code: string | null;
  privacy_flags: string[];
  latency_ms: number | null;
  /** Analysis turn (chat-first UI): the run the assistant computed; its table and chart come from the run. */
  analysis_run_id?: number | null;
  /** Analysis turn: the dataset the user attached to the question. */
  dataset_id?: string | null;
  /** Filled by GET /api/chat/conversations/{id} (null when the run or the dataset was deleted). */
  analysis_run?: AnalysisRun | null;
  dataset?: { id: string; title: string } | null;
  /** How the answer was made (`/turn`); null or absent: a plain chat answer or an attached-dataset analysis. */
  tool?: Exclude<ChatTool, "chat"> | null;
  /** What the tool found (works, document excerpts, loaded statistics); the same JSON as in the stream. */
  tool_data?: ToolData | null;
  /** User message: the attached documents (deleted ones are left out). */
  documents?: TitledRef[] | null;
  created_at: string;
}

export interface TitledRef {
  id: string;
  title: string;
}

/** Ways the chat can answer a question; the user may force one (`tool` in the `/turn` request). */
export type ChatTool = "chat" | "search" | "documents" | "data" | "market" | "practice";

/** Deterministic check of a finished answer with [n] markers. */
export interface AnswerCheck {
  cited: number[];
  uncited: boolean;
  /** the answer only says that the documents do not hold what was asked (absent in older chats) */
  not_found?: boolean;
  /** markers to sources that were not given (invented citations) */
  invalid_markers: string[];
  numbers: { checked: number; verified: string[]; unverified: string[] };
  /** cited claims compared with their sources by meaning (search answers); null when it could not be done,
   * absent in older chats */
  support?: AnswerSupport | null;
}

export interface AnswerSupport {
  checked: number;
  /** markers moved to the source that says it; the text already has the new ones */
  moved: { claim: string; from: number[]; to: number }[];
  /** claims far from the source they cite */
  weak: { claim: string; cited: number[] }[];
}

/** A found work with the number the answer's [n] markers use. */
/** Parts of the open full text the model was given (ADR-032). */
export interface WorkFullText {
  url: string;
  license: string | null;
  retrieved_at: string;
  n_pages: number;
  passages: { page: number; text: string }[];
  /** the text was read for an earlier question and kept (ADR-043) */
  remembered?: boolean;
}

export type ChatWork = FoundWork & { n: number; fulltext?: WorkFullText };

export interface SearchToolData {
  kind: "search";
  /** the works are articles read before: the databases were not asked (ADR-050) */
  memory?: boolean;
  query: { search_text: string; years_from: number | null };
  /** works of this person: the program compared the lists of authors and wrote the answer (ADR-038) */
  author?: string;
  works: ChatWork[];
  /** only the first `summarized` works (abstracts and passages) were shown to the model */
  summarized: number;
  /** works whose full text was read; null while reading, absent in answers saved before ADR-032 */
  read?: number | null;
  /** those of them read for an earlier question */
  recalled?: number;
  sources: Pick<SourceSummary, "source" | "status" | "detail" | "stale">[];
  check: AnswerCheck | null;
}

/** Articles the program has read and keeps for every question (`GET /api/search/memory`). */
export interface ReadArticles {
  total: number;
  pages: number;
  items: {
    title: string;
    authors: string[];
    year: number | null;
    venue: string | null;
    url: string;
    license: string;
    n_pages: number;
    source: SourceName;
    read_at: string;
  }[];
}

/** A whole passage of a document (`GET /api/documents/{id}/chunks/{chunk_id}`). */
export interface Passage {
  document_title: string;
  article?: { title: string; authors: string[] } | null;
  heading: string;
  page_label: string;
  kind: "text" | "table";
  content: string;
}

export interface DocumentsToolData {
  kind: "documents";
  documents: TitledRef[];
  sources: AskSource[];
  retrieval: "hybrid" | "fulltext";
  notes: string[];
  check: AnswerCheck | null;
  no_sources: boolean;
}

/** An official indicator the program loaded for the question. */
export interface LoadedIndicator {
  source: "siat" | "worldbank" | "imf";
  id: string;
  name: string;
  unit: string | null;
  url: string | null;
}

export interface DataToolData {
  kind: "data";
  dataset: TitledRef;
  indicators: LoadedIndicator[];
  notes: string[];
}

/** A supply and demand problem the program solved itself (ADR-035); `ask`: the formulas are missing. */
export interface MarketToolData {
  kind: "market";
  status: "solved" | "ask";
  question: string;
  demand?: string;
  supply?: string;
  equilibrium?: { price: number; quantity: number }[];
  prices?: { price: number; demand: number; supply: number; gap: number; state: "balance" | "surplus" | "shortage" }[];
  /** points [quantity, price] of both curves; null when they do not cross */
  curves?: { demand: [number, number][]; supply: [number, number][] } | null;
}

/** Practice problems for a class (ADR-041): every solution is computed by the program. */
export interface PracticeToolData {
  kind: "practice";
  /** who wrote the situations and formulas */
  by: "program" | "ai";
  asked: number;
  problems: { title: string }[];
}

/** The analysis assistant asked back instead of computing: a question and ready answers. */
export interface ClarifyData {
  kind: "clarify";
  question: string;
  options: string[];
  /** The dataset the answer will be about; absent while the answer is still streaming. */
  dataset_id?: string;
}

export type ToolData = SearchToolData | DocumentsToolData | DataToolData | MarketToolData | PracticeToolData | ClarifyData;

export type SourceName =
  | "openalex"
  | "openalex_uz"
  | "crossref"
  | "doaj"
  | "openaire"
  | "hal"
  | "worldbank_okr"
  | "ziyonet"
  | "uz_journals"
  | "semantic_scholar"
  | "arxiv"
  | "scopus";

export interface SourceInfo {
  source: SourceName;
  status: "configured" | "not_configured";
  detail: string | null;
}

export interface Work {
  source_id: string;
  title: string;
  authors: { name: string; orcid: string | null }[];
  year: number | null;
  venue: string | null;
  doi: string | null;
  url: string | null;
  abstract: string | null;
  cited_by: number | null;
  open_access_url: string | null;
  type: string | null;
  provenance: { source: SourceName; retrieved_at: string; request_url: string | null; cached: boolean; is_sample: boolean };
}

export interface SourceSummary {
  source: SourceName;
  status: "ok" | "not_configured" | "unauthorized" | "rate_limited" | "unavailable" | "error";
  total: number | null;
  returned: number;
  cached: boolean;
  /** expired cache shown because the live request failed (stale-if-error); `detail` says why */
  stale?: boolean;
  seconds: number | null;
  detail: string | null;
}

/** A search result merged over the sources that returned it. */
export interface FoundWork {
  work: Work;
  sources: SourceName[];
}

export interface SearchResult {
  query: { text: string; year_from: number | null; year_to: number | null; limit: number };
  sources: SourceSummary[];
  works: FoundWork[];
}

export interface BuiltQuery {
  concepts: { name: string; synonyms_en: string[] }[];
  years_from: number | null;
  search_text: string;
  scopus_query: string;
  llm: { provider: string; model: string; locality: "local" | "cloud"; route_reason: string };
  privacy_flags: string[];
  note: string;
}

export interface DocumentInfo {
  id: string;
  title: string;
  filename: string;
  size_bytes: number;
  status: "queued" | "parsing" | "ready" | "failed";
  error: string | null;
  pages: number | null;
  chunks: number | null;
  /** Pages whose text was read by OCR (scanned, ADR-020); 0 = none, null = not parsed yet. */
  ocr_pages: number | null;
  /** Articles told apart in a collection of papers (ADR-048); null = not a collection. */
  articles?: number | null;
  confidential: boolean;
  confidential_reason: "user" | "sensitive_data" | null;
  embedding_model: string | null;
  created_at: string;
  /** Files before this one while the worker is reading another; null = not waiting, or no worker is working. */
  ahead: number | null;
  /** Opened to every user by an admin (the shared library). */
  shared: boolean;
  /** The user's own document; false = a book of the shared library (it can only be read). */
  own: boolean;
}

export type ColumnType = "integer" | "numeric" | "datetime" | "text";

export interface DatasetColumn {
  name: string;
  original: string;
  type: ColumnType;
  missing: number;
  invalid: number;
  note: string | null;
}

export interface DatasetInfo {
  id: string;
  title: string;
  source: "upload" | "worldbank" | "siat" | "imf";
  filename: string | null;
  size_bytes: number | null;
  sheet: string | null;
  rows: number;
  columns: DatasetColumn[];
  report: string[];
  provenance: Record<string, unknown> | null;
  confidential: boolean;
  confidential_reason: "user" | "sensitive_data" | null;
  created_at: string;
  preview?: (string | number | boolean | null)[][];
}

/** SIAT (siat.stat.uz) periodicity of an indicator: annual, quarterly, monthly; null when SIAT gives none. */
export type SiatFrequency = "A" | "Q" | "M";

/** One SIAT catalogue entry (`GET /api/datasets/siat/indicators`, ADR-019). Names are as SIAT publishes them. */
export interface SiatIndicator {
  id: number;
  code: string;
  name: string;
  name_ru: string | null;
  name_en: string | null;
  /** SIAT's own label, e.g. "Yillik" */
  periodicity: string | null;
  frequency: SiatFrequency | null;
  status: string | null;
  updated_at: string | null;
  category: string[];
  page_url: string;
}

export interface SiatCatalogInfo {
  count: number;
  source_url: string;
  retrieved_at: string;
  cached: boolean;
  /** SIAT did not answer: the last saved copy of the catalogue is shown (stale-if-error) */
  stale: boolean;
}

export interface SiatSearchResult {
  query: string;
  total: number;
  items: SiatIndicator[];
  catalog: SiatCatalogInfo;
}

/** What an import of one indicator would contain (`GET /api/datasets/siat/indicators/{id}`). */
export interface SiatIndicatorDetails {
  id: number;
  code: string;
  name: string;
  unit: string | null;
  periodicity: string | null;
  frequency: SiatFrequency | null;
  /** false: items are classifier categories (not regions); such an indicator is imported alone, without regions */
  territorial: boolean;
  first_period: string | null;
  last_period: string | null;
  periods: number;
  /** SOATO codes and names (1700 = the Republic) or classifier items */
  items: { code: string; name: string }[];
  meta: Record<string, string | null>;
  page_url: string;
  request_url: string;
  retrieved_at: string;
  cached: boolean;
  stale: boolean;
  license: string;
  license_url: string;
}

export interface SiatImportBody {
  indicators: number[];
  regions?: string[];
  year_from?: number;
  year_to?: number;
  title?: string;
}

/** One IMF WEO indicator (`GET /api/datasets/imf/indicators`, ADR-021). Name and description as the IMF publishes them. */
export interface ImfIndicator {
  code: string;
  name: string;
  description: string;
  /** the IMF has data for the searched country; null when that could not be checked */
  available: boolean | null;
}

export interface ImfSearchResult {
  query: string;
  country: string;
  total: number;
  items: ImfIndicator[];
  catalog: { count: number; countries: number; source_url: string; retrieved_at: string; cached: boolean; stale: boolean };
  availability: { country: string; count: number; source_url: string; retrieved_at: string; cached: boolean; stale: boolean } | null;
}

/** Per-country coverage of one indicator (`GET /api/datasets/imf/indicators/{code}?countries=`). */
export interface ImfIndicatorDetails {
  code: string;
  name: string;
  unit_code: string | null;
  scale_note: string | null;
  countries: {
    iso3: string;
    name: string;
    first_year: number | null;
    last_year: number | null;
    /** last year that is not an IMF staff projection */
    latest_actual: number | null;
    projection_years: number[];
    values: number;
  }[];
  data_version: string | null;
  request_url: string;
  retrieved_at: string;
  cached: boolean;
  stale: boolean;
  publisher: string;
  title: string;
  url: string;
  license: string;
  license_url: string;
  attribution: string;
}

export interface ImfImportBody {
  indicators: string[];
  countries: string[];
  year_from?: number;
  year_to?: number;
  include_projections?: boolean;
  title?: string;
}

export type ToolName =
  | "describe"
  | "dynamics"
  | "correlation"
  | "ols"
  | "panel"
  | "forecast"
  | "unit_root"
  | "granger"
  | "var"
  | "irf"
  | "cointegration"
  | "fevd"
  | "engle_granger"
  | "did"
  | "profitability";

export interface ResultTable {
  name: string;
  columns: string[];
  rows: (string | number | boolean | null)[][];
}

/** Points of a chart: x labels and one line, with a band for a forecast or an impulse response. */
export interface ResultSeries {
  name: string;
  x: (string | number)[];
  y: (number | null)[];
  lower?: (number | null)[] | null;
  upper?: (number | null)[] | null;
}

export interface AnalysisResult {
  tool: ToolName;
  summary: Record<string, string | number | boolean | null>;
  tables: ResultTable[];
  /** absent in results stored before charts were drawn from it */
  series?: ResultSeries[];
  notes: string[];
  n_obs: number | null;
  dropped_rows: number;
}

export interface ClaimContradiction {
  subject: string;
  claim: string;
  computed: string;
  sentence: string;
}

/** Sentences about computed test verdicts / coefficient significance compared with the result (N-2, N-5). */
export interface ClaimCheck {
  checked: number;
  contradictions: ClaimContradiction[];
}

export interface NumberCheck {
  checked: number;
  verified: string[];
  unverified: string[];
  /** absent in interpretations stored before the claim check */
  claims?: ClaimCheck;
}

export interface AnalysisRun {
  id: number;
  dataset_id: string;
  tool: ToolName;
  params: Record<string, unknown>;
  result: AnalysisResult | null;
  error: string | null;
  origin: "manual" | "assistant" | "hypothesis";
  question: string | null;
  interpretation: string | null;
  interpretation_meta: {
    provider: string | null;
    model: string | null;
    locality: "local" | "cloud" | null;
    check: NumberCheck;
    /** N-3: absent in interpretations stored before the automatic rewrite */
    rewrites?: number;
    rewrite_kept?: boolean | null;
    rewrite_error?: string | null;
  } | null;
  has_chart: boolean;
  created_at: string;
}

export type CitationStyle = "apa" | "gost";

export interface SavedWork {
  id: string;
  doi: string | null;
  title: string;
  year: number | null;
  type: string;
  formatted: { text: string; segments: [string, boolean][] };
  has_abstract: boolean;
  meta_provenance: {
    source: string;
    retrieved_at: string;
    basis: "crossref_doi" | "search_result";
    cached?: boolean;
    enrichment_error?: string;
  };
  work_source: string | null;
  created_at: string;
  created?: boolean;
}

export interface ReviewCheck {
  sources: number;
  cited: number[];
  uncited_sources: number[];
  invalid_markers: string[];
  paragraphs_without_citation: string[];
  numbers: NumberCheck;
  /** only in evidence-based recommendations */
  claims?: ClaimCheck;
  no_citations: boolean;
  ok: boolean;
}

export type ReportSection =
  | { kind: "text"; heading: string; body: string }
  | { kind: "run"; run_id: number; heading: string; include_interpretation: boolean }
  | { kind: "review"; heading: string; text: string; topic: string; work_ids: string[] }
  | { kind: "research"; run_id: string; heading: string };

export interface ReportSpec {
  title: string;
  author: string;
  style: CitationStyle;
  sections: ReportSection[];
  references: string[];
  include_software: boolean;
}

export type Locality = "local" | "cloud";

export interface TrendYear {
  year: number;
  count: number;
  partial: boolean;
}

export interface TopicTrend {
  years: TrendYear[];
  total: number;
  growth: { from_year: number; to_year: number; from_count: number; to_count: number; change_pct: number } | null;
  provenance: { source: string; retrieved_at: string; request_url: string | null; cached: boolean };
}

export interface MethodRef {
  citation: string;
  doi: string;
  url: string;
}

export interface ResearchMethod {
  id: string;
  name: string;
  when: string;
  data: string;
  tool: string | null;
  available: boolean;
  refs: MethodRef[];
  why?: string;
}

/** Hypothesis fields the backend validated against the dataset; sent back as is to test it. */
export interface HypothesisSpec {
  statement: string;
  y: string;
  x_main: string;
  controls: string[];
  expected_sign: "+" | "-";
  tool: "ols" | "panel";
  entity: string | null;
  time: string | null;
  time_effects?: boolean;
}

export interface Hypothesis {
  n: number;
  statement: string;
  h0: string;
  h1: string;
  y: string;
  x_main: string;
  expected_sign: "+" | "-";
  testable: boolean;
  tool: "ols" | "panel" | null;
  params: Record<string, unknown> | null;
  corrections?: string[];
  spec: HypothesisSpec | null;
}

export interface MethodologyResult {
  methods: ResearchMethod[];
  research_questions: string[];
  hypotheses: Hypothesis[];
  dropped: string[];
  check: NumberCheck;
  dataset: { id: string; title: string } | null;
  local_only: boolean;
  privacy_findings: string[];
  llm: { provider: string; model: string; locality: Locality; attempts: number };
}

export type VerdictStatus = "supported" | "opposite" | "not_significant" | "not_estimated";

export interface HypothesisTestResult {
  run: AnalysisRun;
  h0: string;
  h1: string;
  corrections: string[];
  verdict: {
    status: VerdictStatus;
    label: string;
    coef: number | null;
    p_value: number | null;
    model: string | null;
    model_reason: string | null;
    alpha: number;
    term: string;
    expected_sign: "+" | "-";
    explanation: string;
  };
}

/** Error carrying the backend's Uzbek `detail` message and HTTP status. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
  }
}

const AFTER_LOGIN = "/chat";
// Placeholder origin for parsing `next`; .invalid never resolves (RFC 2606).
const NEXT_BASE = "http://next.invalid";

/**
 * Same-origin path to open after logging in (`/login?next=...`); anything else falls back to /chat.
 * Guards against open redirects: only a relative path with a single leading "/" is accepted. Backslashes and
 * control characters are refused outright because URL parsers turn "/\\host" and "/<TAB>/host" into "//host".
 */
export function safeNext(next: string | null): string {
  if (!next || next.length > 2048 || !next.startsWith("/") || next.startsWith("//")) return AFTER_LOGIN;
  if (/[\\\u0000-\u001f\u007f]/.test(next)) return AFTER_LOGIN;
  let url: URL;
  try {
    url = new URL(next, NEXT_BASE);
  } catch {
    return AFTER_LOGIN;
  }
  if (url.origin !== NEXT_BASE) return AFTER_LOGIN;
  if (url.pathname === "/login" || url.pathname === "/register") return AFTER_LOGIN;
  return `${url.pathname}${url.search}${url.hash}`;
}

/**
 * Login form URL that returns to `next` afterwards. `expired`: the session ended while a page was open
 * (the form says «Seans tugagan»); otherwise a protected page was opened without a session («avval kiring»).
 */
export function loginUrl(next: string, expired = false): string {
  const target = safeNext(next);
  if (target === AFTER_LOGIN && next !== AFTER_LOGIN) return expired ? "/login?expired=1" : "/login";
  return `/login?next=${encodeURIComponent(target)}${expired ? "&expired=1" : ""}`;
}

/** Path, query and hash of the open page (browser only). */
export function currentPath(): string {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

/**
 * A 401 from a protected endpoint means the session ended (expired, logged out elsewhere, user deactivated):
 * send the browser to the login form and come back afterwards. /api/auth/* is excluded because the login form
 * and the public home page handle their own 401 (wrong password, no session yet).
 */
function onUnauthorized(res: Response) {
  if (typeof window === "undefined") return;
  let path = "";
  try {
    path = new URL(res.url, window.location.origin).pathname;
  } catch {
    // keep "" (treated as protected)
  }
  if (path.startsWith("/api/auth/")) return;
  const here = window.location.pathname;
  if (here === "/login" || here === "/register") return;
  // A full navigation on purpose: this runs outside React (any fetch helper), and it drops all page state.
  window.location.assign(loginUrl(currentPath(), true));
}

/**
 * FastAPI 422 item: our own validators raise Uzbek ValueErrors ("Value error, <uz text>"); Pydantic's built-in
 * messages are English, so only the field name is shown with an Uzbek sentence.
 */
function validationText(item: { msg: string; loc?: unknown[] }): string {
  const own = /^Value error, ([\s\S]+)$/.exec(item.msg);
  if (own) return own[1];
  const field = Array.isArray(item.loc) ? item.loc.filter((x) => x !== "body").join(".") : "";
  return uz.errors.validation(field);
}

async function errorFrom(res: Response): Promise<ApiError> {
  let detail = uz.errors.http(res.status);
  let code: string | undefined;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail) && typeof body.detail[0]?.msg === "string") detail = validationText(body.detail[0]);
    code = body.code;
  } catch {
    // non-JSON error body (e.g. an HTML error page from a proxy): keep the Uzbek fallback
  }
  if (res.status === 401) onUnauthorized(res);
  return new ApiError(res.status, detail, code);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    cache: "no-store",
    credentials: "same-origin",
    ...init,
    headers: init?.body ? { "content-type": "application/json", ...init.headers } : init?.headers,
  });
  if (!res.ok) throw await errorFrom(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  adminUsers: () => request<AdminUserRow[]>("/api/admin/users"),
  adminOverview: () => request<AdminOverview>("/api/admin/overview"),
  adminUsage: () => request<AdminUsageRow[]>("/api/admin/usage"),
  adminJobs: (status?: JobStatus) =>
    request<AdminJob[]>(status ? `/api/admin/jobs?status=${status}` : "/api/admin/jobs"),
  adminAudit: () => request<AdminAuditEntry[]>("/api/admin/audit"),
  updateAdminUser: (id: number, patch: { is_active?: boolean; role?: "user" | "admin" }) =>
    request<AdminUserRow>(`/api/admin/users/${id}`, json("PATCH", patch)),
  createAdminUser: (body: AdminNewUser) => request<AdminPasswordResult>("/api/admin/users", json("POST", body)),
  resetAdminPassword: (id: number, password?: string) =>
    request<AdminPasswordResult>(`/api/admin/users/${id}/password`, json("POST", password ? { password } : {})),
  /** Self-service; keeps this session, ends the user's other sessions. */
  changePassword: (current_password: string, new_password: string) =>
    request<{ ended_sessions: number }>("/api/auth/password", json("POST", { current_password, new_password })),
  health: () => request<{ status: string }>("/api/health"),
  status: () => request<SystemStatus>("/api/system/status"),
  llmStatus: () => request<LlmStatus>("/api/system/llm"),
  workerCheck: () => request<{ job_id: number }>("/api/system/worker-check", { method: "POST" }),
  job: (id: number) => request<JobInfo>(`/api/jobs/${id}`),

  authConfig: () => request<{ registration_open: boolean }>("/api/auth/config"),
  me: () => request<User>("/api/auth/me"),
  /** The user's own name; the server trims it. */
  updateMe: (full_name: string) => request<User>("/api/auth/me", json("PATCH", { full_name })),
  login: (email: string, password: string) => request<User>("/api/auth/login", json("POST", { email, password })),
  register: (body: { email: string; password: string; full_name: string; invite_code: string }) =>
    request<User>("/api/auth/register", json("POST", body)),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),

  conversations: () => request<Conversation[]>("/api/chat/conversations"),
  createConversation: (local_only: boolean) =>
    request<Conversation>("/api/chat/conversations", json("POST", { local_only })),
  conversation: (id: string) =>
    request<Conversation & { messages: ChatMessage[] }>(`/api/chat/conversations/${id}`),
  updateConversation: (id: string, patch: { title?: string; local_only?: boolean }) =>
    request<Conversation>(`/api/chat/conversations/${id}`, json("PATCH", patch)),
  deleteConversation: (id: string) => request<void>(`/api/chat/conversations/${id}`, { method: "DELETE" }),

  searchSources: () => request<SourceInfo[]>("/api/search/sources"),
  search: (body: { text: string; year_from?: number; year_to?: number; limit?: number; sources?: SourceName[] }) =>
    request<SearchResult>("/api/search", json("POST", body)),
  queryBuilder: (question: string) => request<BuiltQuery>("/api/search/query-builder", json("POST", { question })),

  documents: () => request<DocumentInfo[]>("/api/documents"),
  document: (id: string) => request<DocumentInfo>(`/api/documents/${id}`),
  /** The PDF is sent as the raw request body (no multipart). */
  uploadDocument: (file: File, confidential: boolean) => {
    const q = new URLSearchParams({ filename: file.name, confidential: String(confidential) });
    return request<DocumentInfo>(`/api/documents?${q}`, {
      method: "POST",
      body: file,
      // The server detects PDF or DOCX from the content, not from this header.
      headers: { "content-type": file.type || "application/octet-stream" },
    });
  },
  updateDocument: (id: string, patch: { title?: string; confidential?: boolean; shared?: boolean }) =>
    request<DocumentInfo>(`/api/documents/${id}`, json("PATCH", patch)),
  /** Headings of the main sections, for example questions. */
  documentSections: (id: string) => request<string[]>(`/api/documents/${id}/sections`),
  passage: (id: string, chunk: number) => request<Passage>(`/api/documents/${id}/chunks/${chunk}`),
  deleteDocument: (id: string) => request<void>(`/api/documents/${id}`, { method: "DELETE" }),

  datasets: () => request<DatasetInfo[]>("/api/datasets"),
  dataset: (id: string) => request<DatasetInfo>(`/api/datasets/${id}`),
  /** The CSV/XLSX file is sent as the raw request body (no multipart). */
  /** `longFormat` (D-03): a years-as-columns table (SIAT export) is stored as one row per object and year. */
  uploadDataset: (file: File, confidential: boolean, longFormat = false) => {
    const q = new URLSearchParams({ filename: file.name, confidential: String(confidential) });
    if (longFormat) q.set("long_format", "true");
    return request<DatasetInfo>(`/api/datasets?${q}`, {
      method: "POST",
      body: file,
      headers: { "content-type": "application/octet-stream" },
    });
  },
  importWorldBank: (body: { indicators: string[]; countries: string[]; year_from: number; year_to: number }) =>
    request<DatasetInfo>("/api/datasets/worldbank", json("POST", body)),
  siatSearch: (q: string, limit = 20, signal?: AbortSignal) =>
    request<SiatSearchResult>(`/api/datasets/siat/indicators?${new URLSearchParams({ q, limit: String(limit) })}`, { signal }),
  siatIndicator: (id: number, signal?: AbortSignal) => request<SiatIndicatorDetails>(`/api/datasets/siat/indicators/${id}`, { signal }),
  importSiat: (body: SiatImportBody) => request<DatasetInfo>("/api/datasets/siat", json("POST", body)),
  imfSearch: (q: string, country = "UZB", limit = 20, signal?: AbortSignal) =>
    request<ImfSearchResult>(`/api/datasets/imf/indicators?${new URLSearchParams({ q, country, limit: String(limit) })}`, { signal }),
  imfIndicator: (code: string, countries: string[], signal?: AbortSignal) =>
    request<ImfIndicatorDetails>(
      `/api/datasets/imf/indicators/${encodeURIComponent(code)}?${new URLSearchParams({ countries: countries.join(",") })}`,
      { signal },
    ),
  importImf: (body: ImfImportBody) => request<DatasetInfo>("/api/datasets/imf", json("POST", body)),
  updateDataset: (id: string, patch: { title?: string; confidential?: boolean }) =>
    request<DatasetInfo>(`/api/datasets/${id}`, json("PATCH", patch)),
  deleteDataset: (id: string) => request<void>(`/api/datasets/${id}`, { method: "DELETE" }),

  runs: (datasetId: string) => request<AnalysisRun[]>(`/api/analysis/runs?dataset_id=${datasetId}`),
  runTool: (dataset_id: string, tool: ToolName, params: Record<string, unknown>) =>
    request<AnalysisRun>("/api/analysis/runs", json("POST", { dataset_id, tool, params })),
  deleteRun: (id: number) => request<void>(`/api/analysis/runs/${id}`, { method: "DELETE" }),
  chartUrl: (id: number) => `/api/analysis/runs/${id}/chart.svg`,
  allRuns: () => request<AnalysisRun[]>("/api/analysis/runs"),

  researchMethods: () => request<ResearchMethod[]>("/api/research/methods"),
  testHypothesis: (spec: HypothesisSpec, dataset_id: string, alpha: number, signal?: AbortSignal) =>
    request<HypothesisTestResult>("/api/research/hypotheses/test", { ...json("POST", { ...spec, dataset_id, alpha }), signal }),

  readArticles: () => request<ReadArticles>("/api/search/memory"),
  library: (style: CitationStyle) => request<{ style: CitationStyle; items: SavedWork[] }>(`/api/library?style=${style}`),
  saveWork: (work: Work, style: CitationStyle = "apa") =>
    request<SavedWork>(`/api/library?style=${style}`, json("POST", { work })),
  saveDoi: (doi: string, style: CitationStyle) => request<SavedWork>(`/api/library/doi?style=${style}`, json("POST", { doi })),
  deleteSaved: (id: string) => request<void>(`/api/library/${id}`, { method: "DELETE" }),

  /** Builds the report on the server and returns the .docx file with its suggested name. */
  reportDocx: (spec: ReportSpec) => postForFile("/api/reports/docx", spec),
  /** A whole chat conversation, or one answer of it with its question, as a .docx report. */
  conversationDocx: (id: string, messageId?: number) =>
    postForFile(`/api/reports/conversations/${id}`, messageId === undefined ? {} : { message_id: messageId }),
};

async function postForFile(url: string, body: unknown): Promise<{ blob: Blob; filename: string }> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    credentials: "same-origin",
    cache: "no-store",
  });
  if (!res.ok) throw await errorFrom(res);
  const disposition = res.headers.get("content-disposition") ?? "";
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plain = /filename="([^"]+)"/i.exec(disposition);
  const filename = star ? decodeURIComponent(star[1]) : plain ? plain[1] : "hisobot.docx";
  return { blob: await res.blob(), filename };
}

export { errorFrom };
