import { useEffect, useRef } from "react";

/** Read-only C++ viewer with line numbers and a highlighted diagnosis range. Code is rendered as text, never executed. */
export function CodeView({ code, start, end, tone = "coral" }: { code: string; start?: number | null; end?: number | null; tone?: "coral" | "amber" }) {
  const lines = code.replace(/\n$/, "").split("\n");
  const ref = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (!start || !ref.current) return;
    const el = ref.current.children[start - 1] as HTMLElement | undefined;
    el?.scrollIntoView({ block: "nearest" });
  }, [start]);
  const hl = tone === "coral" ? "bg-coral/14 border-coral" : "bg-amber/12 border-amber";
  return (
    <div className="max-h-[460px] overflow-auto rounded-lg border border-line bg-ink" tabIndex={0} aria-label="Submitted source code">
      <ol ref={ref} className="min-w-max py-2 font-mono text-[12.5px] leading-[1.7]">
        {lines.map((ln, i) => {
          const n = i + 1;
          const on = start != null && n >= start && n <= (end ?? start);
          return (
            <li key={n} className={`flex border-l-2 pr-4 ${on ? hl : "border-transparent"}`} aria-current={on ? "true" : undefined}>
              <span className={`w-11 shrink-0 select-none pr-3 text-right tabular-nums ${on ? "text-fg" : "text-mute"}`}>{n}</span>
              <span className="code-line text-[#d6d9de]">{ln || " "}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
