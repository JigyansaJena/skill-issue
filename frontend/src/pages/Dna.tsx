import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, type Dna as DnaT, type Pattern } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { useProfile } from "../components/Shell";
import { Empty, ErrorState, Loading, Note, Panel, StatusPill, VerdictTag } from "../components/ui";
import { day, label } from "../lib/format";

const tooltipStyle = { background: "#1c1f24", border: "1px solid #363a43", borderRadius: 8, fontSize: 12 };

function PatternRow({ p, open, onToggle, pid }: { p: Pattern; open: boolean; onToggle: () => void; pid: number }) {
  return (
    <>
      <tr className={`cursor-pointer hover:bg-panel/70 ${open ? "bg-panel/70" : ""}`} onClick={onToggle}>
        <td className="px-4 py-3 font-mono text-mute">{p.rank}</td>
        <td className="px-4 py-3">
          <button className="flex items-center gap-1.5 text-left font-display text-[15.5px] font-semibold" aria-expanded={open} onClick={(e) => { e.stopPropagation(); onToggle(); }}>
            {open ? <ChevronDown size={15} aria-hidden /> : <ChevronRight size={15} aria-hidden />} {label(p.category)}
          </button>
          <p className="mt-0.5 pl-5 font-mono text-[12px] text-mute">{p.subtypes.map((s) => `${label(s.subtype)} ×${s.distinct_problems}`).join(" · ")}</p>
        </td>
        <td className="px-4 py-3 text-right font-mono">{p.distinct_problems}<span className="text-mute">/{p.analysed_denominator}</span></td>
        <td className="px-4 py-3 text-right font-mono text-lime">{p.verified_problems}</td>
        <td className="px-4 py-3 text-right font-mono text-amber">{p.suspected_problems}</td>
        <td className="px-4 py-3 text-right font-mono text-mute">{p.submission_count}</td>
        <td className="px-4 py-3">{p.recurring ? <span className="font-mono text-[12px] text-coral">recurring</span> : <span className="font-mono text-[12px] text-mute">once</span>}</td>
      </tr>
      {open && (
        <tr className="bg-panel/40">
          <td colSpan={7} className="px-4 pb-5 pt-1">
            <div className="grid gap-x-8 gap-y-1 pl-9 font-mono text-[12px] text-mute sm:grid-cols-2">
              <span>tags: {Object.entries(p.tags).map(([t, n]) => `${t} ${n}`).join(", ")}</span>
              <span>difficulty: {Object.entries(p.bins).map(([b, n]) => `${b} ×${n}`).join(", ")}</span>
              <span>contest/practice: {Object.entries(p.context_split).map(([c, n]) => `${label(c)} ${n}`).join(", ")}</span>
              <span>seen: {day(p.date_range[0])} → {day(p.date_range[1])}</span>
            </div>
            <ul className="mt-4 space-y-2 pl-9">
              {p.problems.map((pr) => (
                <li key={pr.problem_id} className="border-l-2 border-line-strong py-1.5 pl-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[12px] text-mute">{pr.key}</span>
                    <span className="font-medium">{pr.name}</span>
                    <span className="text-[12px] text-mute">{pr.rating ?? "unrated"} · {pr.tags.join(", ")}</span>
                    <span className="ml-auto"><StatusPill status={pr.status} /></span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {pr.submissions.map((s) => (
                      <Link key={s.id} to={`/p/${pid}/receipts/${s.id}`} className="lift inline-flex items-center gap-2 rounded-md border border-line-strong px-2 py-1 font-mono text-[12px] hover:border-lime">
                        {s.external_id} <VerdictTag verdict={s.verdict} /> {label(s.subtype)}{s.line ? ` · L${s.line}` : ""}
                      </Link>
                    ))}
                  </div>
                  {pr.submissions.length > 1 && <p className="mt-1.5 text-[12px] text-mute">{pr.submissions.length} submissions on one problem count as one occurrence.</p>}
                </li>
              ))}
            </ul>
            <div className="mt-3 pl-9">
              <Link to={`/p/${pid}/receipts?category=${p.category}`} className="text-[13px] text-lime underline">Open all {label(p.category)} receipts →</Link>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function Graph({ g }: { g: DnaT["graph"] }) {
  const cols = [0, 1, 2, 3].map((l) => g.nodes.filter((n) => n.level === l));
  const W = 900, colX = [20, 250, 500, 730], rowH = 34;
  const H = Math.max(...cols.map((c) => c.length)) * rowH + 40;
  const pos = new Map<string, { x: number; y: number }>();
  cols.forEach((c, l) => c.forEach((n, i) => pos.set(n.id, { x: colX[l], y: 34 + i * rowH + (H - 40 - c.length * rowH) / 2 })));
  const max = Math.max(1, ...g.edges.map((e) => e.weight));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Pattern graph linking category to subtype, topic tag and contest phase">
      {["category", "subtype", "topic tag", "contest phase"].map((t, i) => (
        <text key={t} x={colX[i]} y={14} className="fill-[#7d838d] font-mono text-[10px] uppercase">{t}</text>
      ))}
      {g.edges.map((e) => {
        const a = pos.get(e.from)!, b = pos.get(e.to)!;
        const mx = (a.x + 150 + b.x) / 2;
        return <path key={`${e.from}-${e.to}`} d={`M${a.x + 150},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x - 6},${b.y}`} fill="none"
          stroke="#c6f432" strokeOpacity={0.18 + 0.5 * (e.weight / max)} strokeWidth={1 + 2 * (e.weight / max)} />;
      })}
      {g.nodes.map((n) => {
        const p = pos.get(n.id)!;
        return (
          <g key={n.id}>
            <circle cx={p.x - 1} cy={p.y} r={3.5} fill={n.level === 0 ? "#ff6b5a" : "#c6f432"} />
            <text x={p.x + 8} y={p.y + 4} className="fill-[#eceef0] font-mono text-[12px]">{label(n.label)}</text>
          </g>
        );
      })}
    </svg>
  );
}

export default function Dna() {
  const { profile } = useProfile();
  const { data, error, loading, reload } = useAsync(() => api.dna(profile.id), [profile.id]);
  const [open, setOpen] = useState<string | null>(null);
  const [showGraph, setShowGraph] = useState(false);
  if (loading) return <Loading what="Sequencing mistakes" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  const d = data!;
  const current = open ?? d.patterns[0]?.category ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="font-display text-[28px] font-semibold tracking-tight">{d.patterns.some((p) => p.recurring) ? "Skill issue located." : "Skill Issue DNA"}</h1>
        <p className="mt-1 text-dim">
          Recurring root causes across distinct problems. Based on {d.coverage.distinct_problems_analysed} analysed of {d.coverage.distinct_problems_total} problems
          ({d.coverage.with_source}/{d.coverage.submissions} submissions have source).
        </p>
      </div>
      {d.patterns.length === 0 ? (
        <Empty title="Not enough evidence yet.">No verified or suspected mistakes. Attach source to failed submissions; problems without source are not counted as clean.</Empty>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full min-w-[720px] text-[14px]">
              <caption className="sr-only">Mistake patterns ranked by verified, then suspected recurrence</caption>
              <thead className="border-b border-line bg-panel font-mono text-[12px] uppercase tracking-[0.1em] text-mute">
                <tr>
                  <th className="px-4 py-2.5 text-left font-normal">#</th>
                  <th className="px-4 py-2.5 text-left font-normal">pattern</th>
                  <th className="px-4 py-2.5 text-right font-normal">problems / analysed</th>
                  <th className="px-4 py-2.5 text-right font-normal">verified</th>
                  <th className="px-4 py-2.5 text-right font-normal">suspected</th>
                  <th className="px-4 py-2.5 text-right font-normal">submissions</th>
                  <th className="px-4 py-2.5 text-left font-normal">recurrence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {d.patterns.map((p) => <PatternRow key={p.category} pid={profile.id} p={p} open={current === p.category} onToggle={() => setOpen(current === p.category ? "" : p.category)} />)}
              </tbody>
            </table>
          </div>
          <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
            <Panel kicker="distinct problems" title="Verified vs suspected">
              <div className="h-60" role="img" aria-label={d.patterns.map((p) => `${p.category}: ${p.verified_problems} verified, ${p.suspected_problems} suspected`).join("; ")}>
                <ResponsiveContainer>
                  <BarChart data={d.patterns.map((p) => ({ name: label(p.category), verified: p.verified_problems, suspected: p.suspected_problems }))} layout="vertical" margin={{ left: 24, right: 12 }}>
                    <CartesianGrid stroke="#272a31" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} />
                    <YAxis type="category" dataKey="name" width={110} tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#ffffff08" }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="verified" stackId="a" fill="#c6f432" isAnimationActive={false} />
                    <Bar dataKey="suspected" stackId="a" fill="#f5b54a" radius={[0, 4, 4, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>
            <Panel kicker="how it's counted" title="Rules">
              <ul className="list-disc space-y-1.5 pl-5 text-[13.5px] text-dim">{d.rules.map((r) => <li key={r}>{r}</li>)}</ul>
            </Panel>
          </div>
          <Panel kicker="category → subtype → topic → phase" title="Pattern graph"
            actions={<button onClick={() => setShowGraph((v) => !v)} className="btn rounded-md border border-line-strong px-2.5 py-1 text-[12.5px] hover:border-dim">{showGraph ? "Hide" : "Show"}</button>}>
            {showGraph ? <Graph g={d.graph} /> : <Note>Links each mistake category to its subtypes, the topic tags of the affected problems, and the contest phase where it showed up. Edge weight = distinct problems.</Note>}
          </Panel>
        </>
      )}
    </div>
  );
}
