// Typed API client. The server owns every calculation; the UI only renders responses.
const BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  constructor(public status: number, public code: string, public detail: string | null) {
    super(detail ?? code);
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError(0, "network_error", "Can't reach the skill.issue API. Is the backend running on port 8000?");
  }
  if (!res.ok) {
    let body: { error?: string; detail?: string | null } = {};
    try { body = await res.json(); } catch { /* non-JSON error */ }
    if (!body.error && res.status >= 500) {
      // Our API always returns {error}; a bare 5xx means a proxy couldn't reach it (e.g. backend not started).
      throw new ApiError(res.status, "backend_unreachable",
        "The skill.issue backend isn't responding. Start it on port 8000 (see README → Quick start), then retry.");
    }
    throw new ApiError(res.status, body.error ?? `http_${res.status}`, body.detail ?? null);
  }
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("json") ? res.json() : res.text()) as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

// ---------- types ----------
export type Origin = "live" | "import" | "demo";
export interface Profile {
  id: number; handle: string; origin: Origin; mode_label: string; fetched_at: string;
  rating: number | null; max_rating: number | null; rank: string | null; scope: Record<string, any>;
}
export interface Meta {
  version: string; analyzer_version: string; public_mode: boolean;
  llm: { provider: string; status: "configured" | "not_configured"; model: string | null };
  runner: string; limits: Record<string, number>;
}
export interface DiagnosisBrief { category: string; subtype: string; status: Status; reproduction_status: string; line: number | null }
export type Status = "verified" | "suspected" | "insufficient_evidence" | "no_issue_found";
export interface SubmissionRow {
  id: number; external_id: string; created: string;
  problem: { id: number; key: string; name: string; rating: number | null; tags: string[]; url: string | null };
  contest: { id: number; name: string } | null; context: string; participant_type: string; verdict: string;
  judged: boolean; language: string; passed_tests: number | null; relative_s: number | null; has_source: boolean;
  diagnosis: DiagnosisBrief | null;
}
export interface Evidence {
  id: number; kind: string; test_input: string | null; expected: string | null; actual: string | null;
  checker: string; status: string; detail: string | null; run_meta: Record<string, any>; provenance: string; executed: boolean;
}
export interface Diagnosis {
  submission_id: number; submission_external_id: string; category: string; subtype: string;
  lines: { start: number; end: number } | null; rationale: string; status: Status; reproduction_status: string;
  evidence_source: string; context_coverage: string; analyzer_version: string; concepts: string[];
  secondary: Array<Record<string, any>>; suggested_fix: string | null; llm_provider_status: string;
  evidence: Evidence[]; limitations: string[];
}
export interface SubmissionDetail extends SubmissionRow {
  source: string | null; source_origin: string | null; profile_id: number;
  problem_context: { statement: string | null; constraints: string | null; comparison: string; synthetic: boolean };
  diagnosis_full: Diagnosis | null;
}
export interface Contest {
  id: number; external_id: number; name: string; start: string | null; duration_s: number | null; phase: string;
  rated: boolean; rank: number | null; old_rating: number | null; new_rating: number | null; rating_change: number | null;
  problem_set_known: boolean;
}
export interface LaneSub { id: number; external_id: string; rel_s: number | null; phase: number | null; verdict: string; judged: boolean; diagnosis: string | null; diagnosis_status: string | null }
export interface Lane {
  index: string; problem_id: number | null; name: string | null; rating: number | null; tags: string[]; state: string;
  failed_before_ac: number | null; judged: number; first_ac_rel_s: number | null; attempt_span_s: number | null; submissions: LaneSub[];
}
export interface Autopsy {
  contest: Contest; lanes: Lane[]; solve_order: string[]; observed_sequence: string[]; problem_switches: number;
  phase_counts: Record<"early" | "middle" | "late", { judged: number; failed: number }>;
  excluded_submissions: { external_id: string; context: string }[]; insights: string[]; limitations: string[];
}
export interface PhaseCell { judged: number; failed: number; fail_rate: number | null }
export interface PhaseComparison {
  rule: string; status: "computed" | "insufficient_evidence"; summary: string; matched_bins: string[];
  table: Array<{ bin: string; early: PhaseCell; middle: PhaseCell; late: PhaseCell }>;
  pooled?: { early: PhaseCell; late: PhaseCell };
}
export interface DifficultyRow {
  context: string; bin: string; attempted: number; solved: number; first_attempt_ok: number; first_attempt_n: number;
  judged: number; failed: number; solve_rate: number | null; first_attempt_rate: number | null; mistake_rate: number | null;
}
export interface Finding {
  category: string; subtypes: string[]; distinct_problems: number; analysed_denominator: number; verified: number;
  suspected: number; recurring: boolean; evidence: { id: number; external_id: string; verdict: string; status: string; subtype: string; line: number | null }[];
}
export interface Overview {
  profile: Profile;
  coverage: { submissions: number; by_context: Record<string, number>; judged: number; excluded_verdicts: number; with_source: number;
    diagnosed: number; diagnosis_status: Record<string, number>; distinct_problems: number; contests: number; first: string | null; last: string | null };
  rating_history: { contest: string; external_id: number; date: string | null; new_rating: number | null; change: number | null; rank: number | null }[];
  top_findings: Finding[]; difficulty: DifficultyRow[]; phase: PhaseComparison;
  practice_vs_contest: { rule: string; status: string; rows: { bin: string; contest: [number, number]; practice: [number, number]; comparable: boolean }[] };
}
export interface PatternProblem {
  problem_id: number; key: string; name: string; rating: number | null; bin: string; tags: string[]; status: Status; subtypes: string[];
  submissions: { id: number; external_id: string; verdict: string; status: string; subtype: string; line: number | null }[];
  contexts: string[]; phases: string[]; first: string; last: string;
}
export interface Pattern {
  rank: number; category: string; distinct_problems: number; verified_problems: number; suspected_problems: number;
  recurring: boolean; submission_count: number; analysed_denominator: number; per_100_analysed: number | null;
  subtypes: { subtype: string; distinct_problems: number; verified_problems: number; suspected_problems: number; recurring: boolean }[];
  tags: Record<string, number>; bins: Record<string, number>; context_split: Record<string, number>; date_range: [string, string];
  problems: PatternProblem[];
}
export interface Dna {
  patterns: Pattern[];
  graph: { nodes: { id: string; label: string; level: number }[]; edges: { from: string; to: string; weight: number }[] };
  coverage: { submissions: number; with_source: number; distinct_problems_total: number; distinct_problems_analysed: number };
  rules: string[];
}
export interface WindowStats { analysed_problems: number; verified: number; suspected: number; per_100: number | null }
export interface Objective {
  id: number; priority: number; category: string; subtypes: string[]; topic: string | null; title: string; target: string;
  rationale: string; baseline: WindowStats; follow_up: WindowStats; follow_up_topic_cohort: WindowStats | null;
  baseline_end: string; status: "needs_work" | "improving" | "target_met" | "insufficient_evidence"; progress: string;
  recommended_practice: string[]; practice_links: { key: string; name: string; rating: number | null; url: string; tags: string[] }[];
  how_to_evaluate: string;
}
export interface Recovery { status: string; split: string | null; split_source?: string; objectives: Objective[]; rules?: string[]; message?: string }

// ---------- calls ----------
export const api = {
  meta: () => req<Meta>("/api/meta"),
  profiles: () => req<Profile[]>("/api/profiles"),
  deleteProfile: (id: number) => req<{ deleted: number }>(`/api/profiles/${id}`, { method: "DELETE" }),
  importDemo: () => req<Profile>("/api/import/demo", { method: "POST" }),
  importCodeforces: (handle: string) => req<Profile>("/api/import/codeforces", json({ handle })),
  importJson: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<Profile>("/api/import/json", { method: "POST", body: fd });
  },
  overview: (pid: number) => req<Overview>(`/api/profiles/${pid}/overview`),
  submissions: (pid: number, params: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]).toString();
    return req<{ items: SubmissionRow[]; total: number }>(`/api/profiles/${pid}/submissions${q ? `?${q}` : ""}`);
  },
  submission: (sid: number) => req<SubmissionDetail>(`/api/submissions/${sid}`),
  attachSource: (sid: number, body: { source: string; statement?: string; constraints?: string; comparison?: string; i_have_rights: boolean }) =>
    req<{ ok: boolean }>(`/api/submissions/${sid}/source`, json(body)),
  diagnose: (sid: number, body: { use_llm: boolean; allow_third_party: boolean }) => req<Diagnosis>(`/api/submissions/${sid}/diagnose`, json(body)),
  contests: (pid: number) => req<Contest[]>(`/api/profiles/${pid}/contests`),
  autopsy: (cid: number, pid: number) => req<Autopsy>(`/api/contests/${cid}/autopsy?profile_id=${pid}`),
  dna: (pid: number) => req<Dna>(`/api/profiles/${pid}/mistake-dna`),
  recovery: (pid: number, regenerate = false) => req<Recovery>(`/api/profiles/${pid}/recovery${regenerate ? "?regenerate=true" : ""}`),
  reportMarkdown: (pid: number) => req<string>(`/api/profiles/${pid}/report?format=md`),
};
