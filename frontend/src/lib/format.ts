export const label = (s: string) => s.replace(/_/g, " ");

export const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);

export const frac = (a: number, b: number) => `${a}/${b}`;

export function mmss(s: number | null | undefined) {
  if (s == null) return "—";
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}:${String(m).padStart(2, "0")}` : `0:${String(m).padStart(2, "0")}`;
}

export function day(iso: string | null | undefined) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export const VERDICT_SHORT: Record<string, string> = {
  OK: "AC", WRONG_ANSWER: "WA", TIME_LIMIT_EXCEEDED: "TLE", MEMORY_LIMIT_EXCEEDED: "MLE",
  RUNTIME_ERROR: "RE", COMPILATION_ERROR: "CE", TESTING: "…", IDLENESS_LIMIT_EXCEEDED: "ILE",
};
export const verdictShort = (v: string) => VERDICT_SHORT[v] ?? v.slice(0, 3);
