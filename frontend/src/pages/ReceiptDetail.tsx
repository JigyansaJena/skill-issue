import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Beaker, ShieldCheck, Wrench } from "lucide-react";
import { api, ApiError, type Diagnosis, type Evidence } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { useProfile } from "../components/Shell";
import { CodeView } from "../components/CodeView";
import { Button, Empty, ErrorState, Loading, Note, Panel, StatusPill, VerdictTag } from "../components/ui";
import { day, label, mmss } from "../lib/format";

function Io({ title, text, tone }: { title: string; text: string | null; tone?: "bad" | "good" }) {
  return (
    <div className="min-w-0">
      <p className="mb-1 font-mono text-[12px] uppercase tracking-[0.12em] text-mute">{title}</p>
      <pre className={`max-h-40 overflow-auto rounded-md border bg-ink px-3 py-2 font-mono text-[13px] ${tone === "bad" ? "border-coral/50 text-coral" : tone === "good" ? "border-lime/40 text-lime" : "border-line text-fg"}`}>{text ?? "—"}</pre>
    </div>
  );
}

function EvidenceBlock({ e }: { e: Evidence }) {
  if (e.kind === "fix_check") {
    return (
      <div className="flex gap-3 border-t border-line pt-4">
        <Wrench size={16} className={e.status === "passed" ? "text-lime" : "text-coral"} aria-hidden />
        <div className="text-[14px]"><span className="font-mono text-[12px] text-mute">localisation · {e.status}</span><p className="mt-0.5 text-dim">{e.detail}</p></div>
      </div>
    );
  }
  if (e.kind === "sanitizer") {
    return (
      <div className="border-t border-line pt-4">
        <p className="flex items-center gap-2 font-mono text-[12px] text-mute"><ShieldCheck size={15} className="text-lime" aria-hidden /> sanitizer · {e.status} · {e.run_meta.build}</p>
        <pre className="mt-2 overflow-auto whitespace-pre-wrap font-mono text-[12.5px] text-coral">{e.detail}</pre>
      </div>
    );
  }
  const failing = e.status === "reproduced" || e.status === "failed";
  return (
    <div className="border-t border-line pt-4">
      <p className="mb-2.5 flex flex-wrap items-center gap-2 font-mono text-[12px] text-mute">
        <Beaker size={14} aria-hidden /> {e.kind} · <span className={failing ? "text-coral" : "text-lime"}>{e.status}</span>
        {e.detail && <span className="text-dim">— {e.detail}</span>}
        <span className="ml-auto">{e.checker} compare{e.run_meta.time_ms != null ? ` · ${e.run_meta.time_ms} ms` : ""}</span>
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Io title="input" text={e.test_input} />
        <Io title="expected (trusted reference)" text={e.expected} tone="good" />
        <Io title="actual (your code)" text={e.actual} tone={failing ? "bad" : undefined} />
      </div>
    </div>
  );
}

function SourceForm({ sid, onDone, publicMode }: { sid: number; onDone: () => void; publicMode: boolean }) {
  const [source, setSource] = useState("");
  const [statement, setStatement] = useState("");
  const [constraints, setConstraints] = useState("");
  const [rights, setRights] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  if (publicMode) return <Note>Source import is disabled on this public deployment. Run skill.issue locally to attach code.</Note>;
  return (
    <form className="space-y-3" onSubmit={async (ev) => {
      ev.preventDefault(); setBusy(true); setErr(null);
      try {
        await api.attachSource(sid, { source, statement: statement || undefined, constraints: constraints || undefined, i_have_rights: rights });
        await api.diagnose(sid, { use_llm: false, allow_third_party: false });
        onDone();
      } catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
    }}>
      <label className="block text-sm">
        <span className="text-dim">C++ source you submitted</span>
        <textarea required value={source} onChange={(e) => setSource(e.target.value)} rows={10} spellCheck={false}
          className="mt-1 w-full rounded-lg border border-line-strong bg-ink p-3 font-mono text-[12.5px] focus:border-lime focus:outline-none" />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm"><span className="text-dim">Problem statement (optional, your own summary)</span>
          <textarea value={statement} onChange={(e) => setStatement(e.target.value)} rows={3} className="mt-1 w-full rounded-lg border border-line-strong bg-ink p-2.5 text-[13px] focus:border-lime focus:outline-none" /></label>
        <label className="block text-sm"><span className="text-dim">Constraints (e.g. 1 ≤ n ≤ 2*10^5)</span>
          <textarea value={constraints} onChange={(e) => setConstraints(e.target.value)} rows={3} className="mt-1 w-full rounded-lg border border-line-strong bg-ink p-2.5 font-mono text-[12.5px] focus:border-lime focus:outline-none" /></label>
      </div>
      <label className="flex items-start gap-2 text-[13px] text-dim">
        <input type="checkbox" checked={rights} onChange={(e) => setRights(e.target.checked)} className="mt-0.5 accent-[#c6f432]" />
        This is my code, and I have the right to use this problem text. It is stored only in the local database.
      </label>
      {err && <ErrorState error={err} />}
      <Button type="submit" variant="primary" disabled={busy || !rights || !source.trim()}>{busy ? "Analysing…" : "Attach and diagnose"}</Button>
    </form>
  );
}

function DiagnosisPanel({ d, verdict }: { d: Diagnosis; verdict: string }) {
  const inputs = d.evidence.filter((e) => e.kind === "counterexample" || e.kind === "regression");
  const other = d.evidence.filter((e) => e.kind !== "counterexample" && e.kind !== "regression");
  return (
    <Panel kicker="diagnosis" title={d.category === "no_issue" ? "No mistake found" : d.category === "unknown" ? "Not enough evidence yet." : `${label(d.category)} / ${label(d.subtype)}`}
      actions={<StatusPill status={d.status} />}>
      <div className="grid gap-x-8 gap-y-2 text-[13px] sm:grid-cols-2">
        <p><span className="text-mute">verdict (platform):</span> <VerdictTag verdict={verdict} /></p>
        <p><span className="text-mute">reproduction:</span> <span className="font-mono">{label(d.reproduction_status)}</span></p>
        <p><span className="text-mute">evidence source:</span> <span className="font-mono">{d.evidence_source}</span></p>
        <p><span className="text-mute">context coverage:</span> <span className="font-mono">{label(d.context_coverage)}</span></p>
        {d.lines && <p><span className="text-mute">location:</span> <span className="font-mono">line {d.lines.start}{d.lines.end !== d.lines.start ? `–${d.lines.end}` : ""}</span></p>}
        <p><span className="text-mute">LLM:</span> <span className="font-mono">{label(d.llm_provider_status)}</span></p>
      </div>
      <p className="mt-4 max-w-[75ch] text-[15px] leading-relaxed">{d.rationale}</p>
      {d.suggested_fix && <p className="mt-2 max-w-[75ch] text-[14px] text-dim"><span className="text-lime">Suggested correction:</span> {d.suggested_fix}</p>}

      {inputs.length > 0 && (
        <div className="mt-5 space-y-3">
          <h3 className="font-display text-[15px] font-semibold">Counterexample, expected vs actual</h3>
          {inputs.map((e) => <EvidenceBlock key={e.id} e={e} />)}
        </div>
      )}
      {other.length > 0 && <div className="mt-3 space-y-3">{other.map((e) => <EvidenceBlock key={e.id} e={e} />)}</div>}
      {d.evidence[0] && <div className="mt-3"><Note>{d.evidence[0].provenance}</Note></div>}

      {d.secondary.length > 0 && (
        <details className="mt-5 border-t border-line pt-4">
          <summary className="cursor-pointer text-[13px] text-dim">Other candidates ({d.secondary.length})</summary>
          <ul className="mt-2 space-y-2 text-[13px]">
            {d.secondary.map((c, i) => (
              <li key={i}><span className="font-mono text-mute">[{label(c.role)}]</span> {label(c.category)} / {label(c.subtype)} · L{c.line_start} — <span className="text-dim">{c.rationale}</span>
                {c.elevation_reason && <span className="text-mute"> ({c.elevation_reason})</span>}</li>
            ))}
          </ul>
        </details>
      )}
      {d.limitations.length > 0 && (
        <ul className="mt-5 max-w-[78ch] list-disc space-y-1 pl-5 text-[12.5px] text-mute">{d.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      )}
    </Panel>
  );
}

export default function ReceiptDetail() {
  const sid = Number(useParams().sid);
  const { meta, profile } = useProfile();
  const { data, error, loading, reload } = useAsync(() => api.submission(sid), [sid]);
  const [busy, setBusy] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [consent, setConsent] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  if (loading) return <Loading what="Loading receipt" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const s = data!;
  const d = s.diagnosis_full;
  const llmReady = meta?.llm.status === "configured" && !meta.public_mode;

  async function rerun() {
    setBusy(true); setErr(null);
    try { await api.diagnose(sid, { use_llm: useLlm, allow_third_party: useLlm && consent }); reload(); }
    catch (e) { setErr(e as ApiError); } finally { setBusy(false); }
  }

  return (
    <div className="space-y-5">
      <Link to={`/p/${profile.id}/receipts`} className="inline-flex items-center gap-1.5 text-[13px] text-dim hover:text-lime"><ArrowLeft size={14} aria-hidden /> All receipts</Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-mono text-[12px] text-mute">{s.external_id} · {day(s.created)} · {label(s.context)}{s.relative_s != null && s.context === "contest" ? ` at ${mmss(s.relative_s)}` : ""}</p>
          <h1 className="mt-1 font-display text-[26px] font-semibold tracking-tight">
            <span className="font-mono text-[18px] text-mute">{s.problem.key}</span> {s.problem.name}
          </h1>
          <p className="mt-1 text-[13px] text-dim">{s.problem.rating ?? "unrated"} · {s.problem.tags.join(", ")}{s.problem_context.synthetic ? " · original synthetic problem" : ""}
            {s.problem.url && <> · <a className="underline hover:text-lime" href={s.problem.url} target="_blank" rel="noreferrer">problem page</a></>}</p>
        </div>
        <VerdictTag verdict={s.verdict} />
      </div>

      {d ? <DiagnosisPanel d={d} verdict={s.verdict} /> : (
        <Panel kicker="diagnosis" title="Not diagnosed yet"><Note>{s.source ? "Run the analyser below." : "No source attached, so there is nothing to diagnose. The verdict alone is not evidence of a root cause."}</Note></Panel>
      )}

      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Panel kicker="source" title={s.source ? "Submitted code" : "Attach source"}>
          {s.source ? <CodeView code={s.source} start={d?.lines?.start} end={d?.lines?.end} tone={d?.status === "verified" ? "coral" : "amber"} />
            : <SourceForm sid={sid} onDone={reload} publicMode={!!meta?.public_mode} />}
        </Panel>
        <div className="space-y-5">
          <Panel kicker="problem context" title="Statement and constraints">
            {s.problem_context.statement || s.problem_context.constraints ? (
              <div className="space-y-3 text-[14px]">
                {s.problem_context.statement && <p className="text-dim">{s.problem_context.statement}</p>}
                {s.problem_context.constraints && <p className="font-mono text-[12.5px]">{s.problem_context.constraints}</p>}
                <Note>Output comparison: {s.problem_context.comparison}</Note>
              </div>
            ) : <Empty title="No context supplied">Constraints let the analyser elevate overflow and complexity candidates.</Empty>}
          </Panel>
          {s.source && (
            <Panel kicker="analysis" title="Re-run diagnosis">
              <div className="space-y-3 text-[13.5px]">
                <label className="flex items-center gap-2 text-dim">
                  <input type="checkbox" disabled={!llmReady} checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} className="accent-[#c6f432]" />
                  Also ask the LLM {llmReady ? `(${meta!.llm.model})` : "(not configured)"}
                </label>
                {useLlm && (
                  <label className="flex items-start gap-2 text-dim">
                    <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 accent-[#c6f432]" />
                    Send this code and problem text to the configured third-party provider. Its answer can only ever be "suspected".
                  </label>
                )}
                {err && <ErrorState error={err} />}
                <Button onClick={rerun} disabled={busy || (useLlm && !consent)}>{busy ? "Analysing…" : "Diagnose"}</Button>
                <Note>Diagnosis is static analysis plus stored runner receipts. The web server never compiles or runs your code.</Note>
              </div>
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}
