import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import type { Lane, LaneSub } from "../lib/api";
import { label, mmss, verdictShort } from "../lib/format";

const STATE: Record<string, string> = { solved: "solved", attempted_unsolved: "unsolved", unattempted: "not tried", no_judged_attempt: "not judged", unknown: "?" };
const W = 900, LANE = 44, LEFT = 112, RIGHT = 20, TOP = 26;

/** Per-problem lanes over elapsed contest time. Markers are links to the receipt. */
export function Timeline({ lanes, duration, failedOnly }: { lanes: Lane[]; duration: number; failedOnly: boolean }) {
  const nav = useNavigate();
  const pid = useParams().pid;
  const [hover, setHover] = useState<{ s: LaneSub; x: number; y: number; lane: Lane } | null>(null);
  const H = TOP + lanes.length * LANE + 24;
  const x = (t: number) => LEFT + (t / duration) * (W - LEFT - RIGHT);
  const ticks: number[] = [];
  for (let t = 0; t <= duration; t += duration > 4 * 3600 ? 3600 : 1800) ticks.push(t);

  return (
    <div className="relative">
      <div className="-mx-5 overflow-x-auto px-5 sm:mx-0 sm:px-0">
      <div className="relative min-w-[720px]">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="group" aria-label="Contest timeline: one lane per problem, markers are submissions">
        {/* phase bands: early < 50%, late >= 75% */}
        <rect x={x(duration * 0.75)} y={TOP - 8} width={x(duration) - x(duration * 0.75)} height={lanes.length * LANE + 8} fill="#ff6b5a" opacity={0.05} />
        <text x={x(duration * 0.75) + 6} y={TOP - 12} className="fill-[#7d838d] font-mono text-[10px]">late phase (≥75%)</text>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={TOP - 8} y2={TOP + lanes.length * LANE} stroke="#272a31" />
            <text x={x(t)} y={H - 6} textAnchor="middle" className="fill-[#7d838d] font-mono text-[10px]">{mmss(t)}</text>
          </g>
        ))}
        {lanes.map((l, i) => {
          const cy = TOP + i * LANE + LANE / 2;
          const subs = l.submissions.filter((s) => s.rel_s != null && (!failedOnly || (s.judged && s.verdict !== "OK")));
          const first = l.submissions[0]?.rel_s, last = l.submissions[l.submissions.length - 1]?.rel_s;
          return (
            <g key={l.index}>
              <text x={8} y={cy - 3} className="fill-[#eceef0] font-mono text-[13px]">{l.index}</text>
              <text x={8} y={cy + 12} className="fill-[#7d838d] font-mono text-[10px]">{l.rating ?? "?"} · {STATE[l.state] ?? label(l.state)}</text>
              <line x1={LEFT} x2={W - RIGHT} y1={cy} y2={cy} stroke="#1c1f24" strokeWidth={LANE - 14} strokeLinecap="round" />
              {first != null && last != null && last > first && (
                <line x1={x(first)} x2={x(last)} y1={cy} y2={cy} stroke={l.state === "solved" ? "#c6f43255" : "#ff6b5a55"} strokeWidth={2} />
              )}
              {subs.map((s) => {
                const cx = x(s.rel_s!);
                const ok = s.verdict === "OK";
                const color = !s.judged ? "#7d838d" : ok ? "#c6f432" : "#ff6b5a";
                const name = `${s.external_id}: ${label(s.verdict)} at ${mmss(s.rel_s)}${s.diagnosis_status ? `, diagnosis ${label(s.diagnosis_status)}` : ""}`;
                return (
                  <a key={s.id} href="#" aria-label={name} onClick={(e) => { e.preventDefault(); nav(`/p/${pid}/receipts/${s.id}`); }}
                    onMouseEnter={() => setHover({ s, x: cx, y: cy, lane: l })} onMouseLeave={() => setHover(null)}
                    onFocus={() => setHover({ s, x: cx, y: cy, lane: l })} onBlur={() => setHover(null)} className="cursor-pointer outline-none">
                    <circle cx={cx} cy={cy} r={14} fill="transparent" />
                    {ok ? <circle cx={cx} cy={cy} r={7} fill={color} />
                      : <rect x={cx - 6} y={cy - 6} width={12} height={12} transform={`rotate(45 ${cx} ${cy})`} fill={s.judged ? color : "none"} stroke={color} strokeWidth={1.5} />}
                    {s.diagnosis_status === "verified" && <circle cx={cx} cy={cy} r={11} fill="none" stroke="#c6f432" strokeWidth={1.2} strokeDasharray="2 2" />}
                    {hover?.s.id === s.id && <circle cx={cx} cy={cy} r={13} fill="none" stroke="#eceef0" strokeWidth={1.5} />}
                  </a>
                );
              })}
            </g>
          );
        })}
      </svg>
      {hover && (
        <div className="pointer-events-none absolute z-10 w-56 -translate-x-1/2 rounded-lg border border-line-strong bg-raised px-3 py-2 text-[12px] shadow-xl"
          style={{ left: `${(hover.x / W) * 100}%`, top: `calc(${(hover.y / H) * 100}% + 18px)` }}>
          <p className="font-mono">{hover.s.external_id} · {verdictShort(hover.s.verdict)} · {mmss(hover.s.rel_s)}</p>
          <p className="text-mute">{hover.lane.index} {hover.lane.name} · phase {hover.s.phase != null ? `${Math.round(hover.s.phase * 100)}%` : "—"}</p>
          {hover.s.diagnosis && <p className="mt-1 text-dim">{label(hover.s.diagnosis)} · {label(hover.s.diagnosis_status ?? "")}</p>}
          <p className="mt-1 text-mute">Click to open the receipt</p>
        </div>
      )}
      </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-4 font-mono text-[12px] text-mute">
        <span className="flex items-center gap-1.5"><span className="inline-block size-2.5 rounded-full bg-lime" /> accepted</span>
        <span className="flex items-center gap-1.5"><span className="inline-block size-2.5 rotate-45 bg-coral" /> failed judged</span>
        <span className="flex items-center gap-1.5"><span className="inline-block size-2.5 rotate-45 border border-mute" /> not judged</span>
        <span className="flex items-center gap-1.5"><span className="inline-block size-3 rounded-full border border-dashed border-lime" /> verified diagnosis</span>
      </div>
    </div>
  );
}
