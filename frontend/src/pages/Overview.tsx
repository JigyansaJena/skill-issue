import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { useProfile } from "../components/Shell";
import { Empty, ErrorState, Loading, Note, Panel, Stat, StatusPill } from "../components/ui";
import { day, label, pct } from "../lib/format";

const tooltipStyle = { background: "#1c1f24", border: "1px solid #363a43", borderRadius: 8, fontSize: 12 };

export default function Overview() {
  const { profile } = useProfile();
  const { data, error, loading, reload } = useAsync(() => api.overview(profile.id), [profile.id]);
  if (loading) return <Loading what="Computing overview" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const o = data!;
  const c = o.coverage;
  const contestBins = o.difficulty.filter((r) => r.context === "contest");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-[28px] font-semibold tracking-tight">{o.top_findings.length ? "The receipts are in." : "Not enough evidence yet."}</h1>
        <p className="mt-1 text-dim">
          {profile.handle}{profile.rating ? ` · rating ${profile.rating}` : ""}{profile.rank ? ` (${profile.rank})` : ""} · observed {day(c.first)} → {day(c.last)}
        </p>
      </div>

      <Panel kicker="data coverage" title="What we actually looked at">
        <div className="grid grid-cols-2 gap-6 sm:grid-cols-4">
          <Stat value={c.submissions} label="submissions" sub={`${c.judged} judged · ${c.excluded_verdicts} pending/CE excluded`} />
          <Stat value={c.distinct_problems} label="distinct problems" sub={`${c.contests} completed contests`} />
          <Stat value={`${c.with_source}`} label="with source attached" sub={`${Math.round((100 * c.with_source) / Math.max(1, c.submissions))}% of submissions`} />
          <Stat value={c.diagnosis_status.verified ?? 0} label="verified diagnoses" sub={`${c.diagnosis_status.suspected ?? 0} suspected · ${c.diagnosis_status.insufficient_evidence ?? 0} insufficient`} />
        </div>
        <div className="mt-5 flex flex-wrap gap-x-5 gap-y-1 font-mono text-[12px] text-mute">
          {Object.entries(c.by_context).map(([k, v]) => <span key={k}>{label(k)} {v}</span>)}
        </div>
        {c.with_source === 0 && (
          <div className="mt-5"><Note>No source attached yet, so no root causes can be diagnosed. Open <Link className="text-lime underline" to={`/p/${profile.id}/receipts`}>Receipts</Link> and paste the C++ for a failed submission.</Note></div>
        )}
      </Panel>

      <Panel kicker="key diagnostic findings" title="What keeps breaking"
        actions={<Link to={`/p/${profile.id}/dna`} className="text-[13px] text-dim hover:text-lime">Full DNA →</Link>}>
        {o.top_findings.length === 0 ? (
          <Empty title="Not enough evidence yet.">Attach source code to failed submissions to diagnose them. Missing source is never counted as "no mistake".</Empty>
        ) : (
          <ol className="divide-y divide-line">
            {o.top_findings.map((f, i) => (
              <li key={f.category} className="grid gap-3 py-4 first:pt-0 last:pb-0 md:grid-cols-[1fr_auto]">
                <div>
                  <p className="font-display text-[18px] font-semibold">
                    <span className="mr-2 font-mono text-[13px] text-mute">#{i + 1}</span>{label(f.category)}
                    {f.recurring && <span className="ml-2 align-middle font-mono text-[12px] text-coral">recurring</span>}
                  </p>
                  <p className="mt-1 text-[14px] text-dim">
                    {f.distinct_problems} distinct problem{f.distinct_problems === 1 ? "" : "s"} out of {f.analysed_denominator} analysed · {f.verified} verified, {f.suspected} suspected · {f.subtypes.map(label).join(", ")}
                  </p>
                </div>
                <div className="flex flex-wrap items-start gap-2">
                  {f.evidence.map((e) => (
                    <Link key={e.id} to={`/p/${profile.id}/receipts/${e.id}`} className="lift inline-flex items-center gap-1.5 rounded-lg border border-line-strong px-2.5 py-1.5 font-mono text-[12px] hover:border-lime">
                      {e.external_id} <StatusPill status={e.status} /> <ArrowUpRight size={13} aria-hidden />
                    </Link>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        )}
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel kicker="context, not diagnosis" title="Rating trajectory">
          {o.rating_history.length < 2 ? <Empty title="Not enough rated contests" /> : (
            <div className="h-56" role="img" aria-label={`Rating after each contest: ${o.rating_history.map((r) => r.new_rating).join(", ")}`}>
              <ResponsiveContainer>
                <LineChart data={o.rating_history} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="#272a31" vertical={false} />
                  <XAxis dataKey="external_id" tickLine={false} axisLine={false} />
                  <YAxis domain={["dataMin - 30", "dataMax + 30"]} tickLine={false} axisLine={false} width={48} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => [v, "rating"]} labelFormatter={(l) => `contest ${l}`} />
                  <Line type="linear" dataKey="new_rating" stroke="#c6f432" strokeWidth={2} dot={{ r: 3, fill: "#c6f432" }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          <Note>Rating history covers rated contests only and is shown as context. It is not used to diagnose anything.</Note>
        </Panel>

        <Panel kicker="contest attempts by difficulty" title="Solve rate per bin">
          {contestBins.length === 0 ? <Empty title="No official contest attempts" /> : (
            <div className="h-56" role="img" aria-label="Contest solve rate per difficulty bin">
              <ResponsiveContainer>
                <BarChart data={contestBins.map((r) => ({ ...r, rate: r.solve_rate ?? 0 }))} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                  <CartesianGrid stroke="#272a31" vertical={false} />
                  <XAxis dataKey="bin" tickLine={false} axisLine={false} />
                  <YAxis tickFormatter={(v) => `${Math.round(v * 100)}%`} domain={[0, 1]} tickLine={false} axisLine={false} width={52} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#ffffff08" }}
                    formatter={(_: number, __: string, p: any) => [`${p.payload.solved}/${p.payload.attempted} distinct attempts`, "solved"]} />
                  <Bar dataKey="rate" fill="#c6f432" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          <Note>Solved distinct attempted problems / distinct attempted problems, official contest submissions only. Unknown ratings are grouped separately.</Note>
        </Panel>
      </div>

      <Panel kicker="time-pressure proxy" title="Early vs late in the contest">
        <p className="text-[15px]">{o.phase.summary}</p>
        {o.phase.pooled && (
          <div className="mt-4 flex flex-wrap gap-8">
            <Stat value={pct(o.phase.pooled.early.fail_rate)} label="early failed rate" sub={`${o.phase.pooled.early.failed}/${o.phase.pooled.early.judged} judged`} />
            <Stat value={pct(o.phase.pooled.late.fail_rate)} label="late failed rate" sub={`${o.phase.pooled.late.failed}/${o.phase.pooled.late.judged} judged`} />
          </div>
        )}
        <div className="mt-4"><Note>{o.phase.rule}. <Link to={`/p/${profile.id}/contests`} className="text-dim underline hover:text-lime">Per-bin table in Contest Autopsy</Link>.</Note></div>
      </Panel>
    </div>
  );
}
