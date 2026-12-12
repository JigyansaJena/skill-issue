import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Search, X } from "lucide-react";
import { api } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { useProfile } from "../components/Shell";
import { Empty, ErrorState, Loading, StatusPill, VerdictTag } from "../components/ui";
import { day, label } from "../lib/format";

const FILTERS = ["category", "subtype", "status", "verdict", "problem_id", "has_source"] as const;

export default function Receipts() {
  const { profile } = useProfile();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const query = Object.fromEntries([...FILTERS, "q"].map((k) => [k, params.get(k) ?? undefined]));
  const { data, error, loading, reload } = useAsync(() => api.submissions(profile.id, query), [profile.id, params.toString()]);
  const active = FILTERS.filter((k) => params.get(k));

  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    v ? next.set(k, v) : next.delete(k);
    setParams(next, { replace: true });
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="font-display text-[28px] font-semibold tracking-tight">Receipts</h1>
        <p className="mt-1 text-dim">Every submission with its verdict and, separately, its diagnosis. Wrong answer ≠ wrong algorithm.</p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <form className="relative" onSubmit={(e) => { e.preventDefault(); set("q", q.trim() || null); }}>
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-mute" aria-hidden />
          <label htmlFor="q" className="sr-only">Search submissions</label>
          <input id="q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="ID, problem key or name"
            className="h-9 w-64 rounded-lg border border-line-strong bg-panel pl-9 pr-3 text-sm placeholder:text-mute focus:border-lime focus:outline-none" />
        </form>
        <select aria-label="Filter by diagnosis status" value={params.get("status") ?? ""} onChange={(e) => set("status", e.target.value || null)}
          className="h-9 rounded-lg border border-line-strong bg-panel px-2.5 text-sm">
          <option value="">Any status</option>
          {["verified", "suspected", "insufficient_evidence", "no_issue_found"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
        </select>
        <select aria-label="Filter by source" value={params.get("has_source") ?? ""} onChange={(e) => set("has_source", e.target.value || null)}
          className="h-9 rounded-lg border border-line-strong bg-panel px-2.5 text-sm">
          <option value="">With or without source</option>
          <option value="true">Source attached</option>
          <option value="false">No source</option>
        </select>
        {active.filter((k) => k !== "status" && k !== "has_source").map((k) => (
          <button key={k} onClick={() => set(k, null)} className="btn inline-flex items-center gap-1 rounded-full border border-lime/40 bg-lime/10 px-2.5 py-1 font-mono text-[12px] text-lime">
            {k}: {label(params.get(k)!)} <X size={12} aria-label="remove filter" />
          </button>
        ))}
      </div>

      {loading ? <Loading what="Loading submissions" /> : error ? <ErrorState error={error} onRetry={reload} /> : data!.items.length === 0 ? (
        <Empty title="Nothing matches these filters." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full min-w-[760px] text-left text-[13.5px]">
            <caption className="sr-only">Submissions, newest first</caption>
            <thead className="border-b border-line bg-panel font-mono text-[12px] uppercase tracking-[0.1em] text-mute">
              <tr>
                <th className="px-4 py-2.5 font-normal">Submission</th>
                <th className="px-4 py-2.5 font-normal">Problem</th>
                <th className="px-4 py-2.5 font-normal">Context</th>
                <th className="px-4 py-2.5 font-normal">Verdict</th>
                <th className="px-4 py-2.5 font-normal">Diagnosis</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data!.items.map((s) => (
                <tr key={s.id} className="hover:bg-panel/70">
                  <td className="px-4 py-2.5">
                    <Link to={String(s.id)} className="font-mono text-fg hover:text-lime">{s.external_id}</Link>
                    <div className="text-[12px] text-mute">{day(s.created)}</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="font-mono text-[12px] text-mute">{s.problem.key}</span> {s.problem.name}
                    <div className="text-[12px] text-mute">{s.problem.rating ?? "unrated"} · {s.problem.tags.join(", ") || "no tags"}</div>
                  </td>
                  <td className="px-4 py-2.5 text-dim">{label(s.context)}</td>
                  <td className="px-4 py-2.5"><VerdictTag verdict={s.verdict} /></td>
                  <td className="px-4 py-2.5">
                    {s.diagnosis ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusPill status={s.diagnosis.status} />
                        {s.diagnosis.category !== "no_issue" && s.diagnosis.category !== "unknown" && (
                          <span className="font-mono text-[12px] text-dim">{label(s.diagnosis.subtype)}{s.diagnosis.line ? ` · L${s.diagnosis.line}` : ""}</span>
                        )}
                      </div>
                    ) : <span className="text-[12.5px] text-mute">{s.has_source ? "not diagnosed" : "no source"}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <p className="font-mono text-[12px] text-mute">{data.total} shown</p>}
    </div>
  );
}
