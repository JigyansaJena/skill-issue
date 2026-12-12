import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { useProfile } from "../components/Shell";
import { Timeline } from "../components/Timeline";
import { Empty, ErrorState, Loading, Note, Panel, Stat } from "../components/ui";
import { day, label, mmss, pct } from "../lib/format";

function ContestAutopsy({ cid }: { cid: number }) {
  const { profile } = useProfile();
  const [failedOnly, setFailedOnly] = useState(false);
  const { data, error, loading, reload } = useAsync(() => api.autopsy(cid, profile.id), [cid, profile.id]);
  if (loading) return <Loading what="Running the autopsy" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const a = data!;
  const c = a.contest;
  const solved = a.lanes.filter((l) => l.state === "solved").length;
  const retries = a.lanes.filter((l) => l.state === "solved").reduce((n, l) => n + (l.failed_before_ac ?? 0), 0);

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-6 rounded-xl border border-line bg-panel p-5 sm:grid-cols-4">
        <Stat value={`${solved}/${a.lanes.length}`} label="problems solved" sub={c.problem_set_known ? "full problem set known" : "problem set unknown"} />
        <Stat value={a.solve_order.join(" → ") || "—"} label="solve order" sub="by first accepted time" />
        <Stat value={retries} label="failed before AC" sub="judged, on solved problems" />
        <Stat value={c.rating_change == null ? "—" : `${c.rating_change > 0 ? "+" : ""}${c.rating_change}`} label="rating change" sub={c.rank ? `rank ${c.rank}` : undefined} />
      </div>

      <Panel kicker={`${day(c.start)} · ${mmss(c.duration_s)} long`} title="Timeline"
        actions={<label className="flex items-center gap-2 text-[13px] text-dim"><input type="checkbox" checked={failedOnly} onChange={(e) => setFailedOnly(e.target.checked)} className="accent-[#c6f432]" /> failed only</label>}>
        {c.duration_s ? <Timeline lanes={a.lanes} duration={c.duration_s} failedOnly={failedOnly} /> : <Empty title="Contest duration unknown" />}
      </Panel>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel kicker="from stored submissions" title="What the record shows">
          {a.insights.length ? (
            <ul className="space-y-2.5 text-[14.5px]">{a.insights.map((t) => <li key={t} className="border-l-2 border-line-strong pl-3">{t}</li>)}</ul>
          ) : <Empty title="Clean contest record." />}
          <div className="mt-4 font-mono text-[12px] text-mute">observed sequence: {a.observed_sequence.join(" ") || "—"} · {a.problem_switches} switches</div>
        </Panel>
        <Panel kicker="this contest" title="Judged submissions by phase">
          <div className="grid grid-cols-3 gap-4">
            {(["early", "middle", "late"] as const).map((p) => (
              <Stat key={p} value={`${a.phase_counts[p].failed}/${a.phase_counts[p].judged}`} label={`${p} failed`} sub={p === "early" ? "< 50%" : p === "middle" ? "50–75%" : "≥ 75%"} />
            ))}
          </div>
          <div className="mt-4"><Note>One contest is too small to compare phases; the matched comparison across contests is below.</Note></div>
        </Panel>
      </div>

      {a.excluded_submissions.length > 0 && (
        <Note>Excluded from official timing: {a.excluded_submissions.map((s) => `${s.external_id} (${label(s.context)})`).join(", ")}.</Note>
      )}
      <ul className="list-disc space-y-1 pl-5 text-[12.5px] text-mute">{a.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
    </div>
  );
}

function CrossContest() {
  const { profile } = useProfile();
  const { data, error, loading } = useAsync(() => api.overview(profile.id), [profile.id]);
  if (loading) return <Loading what="Comparing phases" />;
  if (error) return <ErrorState error={error} />;
  const ph = data!.phase;
  const pvc = data!.practice_vs_contest;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel kicker="all completed contests" title="Difficulty-matched phase comparison">
        <p className="text-[14.5px]">{ph.summary}</p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-[13px]">
            <caption className="sr-only">Failed judged submissions per difficulty bin and contest phase</caption>
            <thead className="font-mono text-[12px] uppercase tracking-[0.08em] text-mute">
              <tr><th className="py-1.5 text-left font-normal">bin</th><th className="text-right font-normal">early</th><th className="text-right font-normal">middle</th><th className="text-right font-normal">late</th></tr>
            </thead>
            <tbody className="divide-y divide-line font-mono">
              {ph.table.map((r) => (
                <tr key={r.bin} className={ph.matched_bins.includes(r.bin) ? "text-fg" : "text-mute"}>
                  <td className="py-1.5">{r.bin}{ph.matched_bins.includes(r.bin) && <span className="ml-1.5 text-lime">●</span>}</td>
                  {(["early", "middle", "late"] as const).map((p) => <td key={p} className="text-right">{r[p].failed}/{r[p].judged}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3"><Note>● = bin used in the comparison. {ph.rule}.</Note></div>
      </Panel>
      <Panel kicker="observed first-attempt acceptance" title="Practice vs contest">
        <table className="w-full text-[13px]">
          <caption className="sr-only">First-attempt acceptance by difficulty bin and context</caption>
          <thead className="font-mono text-[12px] uppercase tracking-[0.08em] text-mute">
            <tr><th className="py-1.5 text-left font-normal">bin</th><th className="text-right font-normal">contest</th><th className="text-right font-normal">practice</th><th className="text-right font-normal">compared</th></tr>
          </thead>
          <tbody className="divide-y divide-line font-mono">
            {pvc.rows.map((r) => (
              <tr key={r.bin} className={r.comparable ? "" : "text-mute"}>
                <td className="py-1.5">{r.bin}</td>
                <td className="text-right">{r.contest[0]}/{r.contest[1]} <span className="text-mute">{pct(r.contest[1] ? r.contest[0] / r.contest[1] : null)}</span></td>
                <td className="text-right">{r.practice[0]}/{r.practice[1]} <span className="text-mute">{pct(r.practice[1] ? r.practice[0] / r.practice[1] : null)}</span></td>
                <td className="text-right">{r.comparable ? "yes" : "too few"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-3"><Note>{pvc.rule}. Observed only: imported history may omit earlier submissions. Small samples support no strong conclusion.</Note></div>
      </Panel>
    </div>
  );
}

export default function Autopsy() {
  const { profile } = useProfile();
  const cidParam = useParams().cid;
  const nav = useNavigate();
  const contests = useAsync(() => api.contests(profile.id), [profile.id]);
  if (contests.loading) return <Loading what="Loading contests" />;
  if (contests.error) return <ErrorState error={contests.error} onRetry={contests.reload} />;
  const list = contests.data!.filter((c) => c.phase === "FINISHED");
  const cid = cidParam ? Number(cidParam) : list[0]?.id;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[28px] font-semibold tracking-tight">Contest Autopsy</h1>
          <p className="mt-1 text-dim">Official contest submissions only. Upsolving counts as practice.</p>
        </div>
        {list.length > 0 && (
          <label className="text-sm"><span className="sr-only">Contest</span>
            <select value={cid} onChange={(e) => nav(`/p/${profile.id}/contests/${e.target.value}`)}
              className="h-9 rounded-lg border border-line-strong bg-panel px-2.5 text-sm">
              {list.map((c) => <option key={c.id} value={c.id}>{c.name} · {day(c.start)}</option>)}
            </select>
          </label>
        )}
      </div>
      {list.length === 0 ? (
        <Empty title="No completed contests in this import.">Rated contests come from the Codeforces rating history. <Link to={`/p/${profile.id}/receipts`} className="underline">See all submissions</Link>.</Empty>
      ) : <ContestAutopsy cid={cid!} />}
      {list.length > 0 && <CrossContest />}
    </div>
  );
}
