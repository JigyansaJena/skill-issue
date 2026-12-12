import { useState } from "react";
import { Download, ExternalLink, RefreshCw } from "lucide-react";
import { api, type Objective } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { downloadReport, useProfile } from "../components/Shell";
import { Button, Empty, ErrorState, Loading, Note, Panel } from "../components/ui";
import { day, label } from "../lib/format";

const STATUS: Record<Objective["status"], { text: string; cls: string }> = {
  needs_work: { text: "needs work", cls: "border-coral/40 bg-coral/10 text-coral" },
  improving: { text: "improving", cls: "border-amber/40 bg-amber/10 text-amber" },
  target_met: { text: "target met", cls: "border-lime/40 bg-lime/10 text-lime" },
  insufficient_evidence: { text: "insufficient evidence", cls: "border-line-strong bg-raised text-dim" },
};

function Window({ title, w }: { title: string; w: Objective["baseline"] }) {
  return (
    <div className="border-l-2 border-line-strong py-1 pl-4">
      <p className="font-mono text-[12px] uppercase tracking-[0.12em] text-mute">{title}</p>
      <p className="mt-1.5 font-display text-[22px] font-semibold tabular-nums">
        {w.per_100 == null ? "—" : w.per_100}<span className="ml-1 text-[13px] font-normal text-mute">per 100 analysed</span>
      </p>
      <p className="mt-1 font-mono text-[12px] text-dim">
        <span className="text-lime">{w.verified} verified</span> + <span className="text-amber">{w.suspected} suspected</span> in {w.analysed_problems} problems
      </p>
    </div>
  );
}

function ObjectiveCard({ o }: { o: Objective }) {
  const s = STATUS[o.status];
  return (
    <Panel kicker={`objective ${o.priority} · ${label(o.category)}`} title={o.title}
      actions={<span className={`rounded-full border px-2.5 py-0.5 font-mono text-[12px] ${s.cls}`}>{s.text}</span>}>
      <p className="text-[15px]">{o.target}</p>
      <p className="mt-1 text-[13.5px] text-dim">{o.rationale} Subtypes: {o.subtypes.map(label).join(", ")}.</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <Window title={`baseline · before ${day(o.baseline_end)}`} w={o.baseline} />
        <Window title="follow-up · since then" w={o.follow_up} />
      </div>
      <p className="mt-2 font-mono text-[12px] text-mute">{o.progress}{o.follow_up_topic_cohort && o.topic ? ` · ${o.follow_up_topic_cohort.analysed_problems} of them tagged "${o.topic}"` : ""}</p>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <h3 className="text-[13px] font-semibold">Practice</h3>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[13.5px] text-dim">{o.recommended_practice.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
        <div>
          <h3 className="text-[13px] font-semibold">How it's evaluated</h3>
          <p className="mt-1.5 text-[13.5px] text-dim">{o.how_to_evaluate}</p>
          {o.practice_links.length > 0 ? (
            <ul className="mt-2 space-y-1">{o.practice_links.map((p) => (
              <li key={p.key}><a href={p.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-mono text-[12.5px] text-lime underline">{p.key} {p.name} ({p.rating ?? "?"}) <ExternalLink size={12} aria-hidden /></a></li>
            ))}</ul>
          ) : <p className="mt-2 text-[12.5px] text-mute">No practice links: we only link real problems from your imported Codeforces records, never synthetic or guessed ones.</p>}
        </div>
      </div>
    </Panel>
  );
}

export default function Recovery() {
  const { profile } = useProfile();
  const [regen, setRegen] = useState(0);
  const { data, error, loading, reload } = useAsync(() => api.recovery(profile.id, regen > 0), [profile.id, regen]);
  if (loading) return <Loading what="Checking progress" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const r = data!;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[28px] font-semibold tracking-tight">Recovery</h1>
          <p className="mt-1 text-dim">Less copium. More counterexamples. Targets are measured on new analysed problems, not on vibes.</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setRegen((n) => n + 1)}><RefreshCw size={14} aria-hidden /> Re-baseline</Button>
          <Button variant="primary" onClick={() => downloadReport(profile)}><Download size={14} aria-hidden /> Export report</Button>
        </div>
      </div>
      {r.status !== "computed" ? <Empty title="Not enough evidence yet.">{r.message}</Empty> : r.objectives.length === 0 ? (
        <Empty title="No mistake patterns to work on.">Either nothing went wrong, or there's no source to analyse yet. Missing source is never counted as "no mistake".</Empty>
      ) : (
        <>
          <Note>Baseline ends {day(r.split)} ({r.split_source}). Follow-up counts only problems analysed after that date.</Note>
          {r.objectives.map((o) => <ObjectiveCard key={o.id} o={o} />)}
          <ul className="list-disc space-y-1 pl-5 text-[12.5px] text-mute">{r.rules?.map((x) => <li key={x}>{x}</li>)}</ul>
        </>
      )}
    </div>
  );
}
