import type { ReactNode } from "react";
import { AlertTriangle, CircleDashed, CircleCheck, CircleHelp, CircleDot, Loader2 } from "lucide-react";
import { label } from "../lib/format";
import type { ApiError, Status } from "../lib/api";

export function Panel({ title, kicker, actions, children, className = "" }: {
  title?: ReactNode; kicker?: string; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`min-w-0 rounded-xl border border-line bg-panel ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line px-5 py-3.5">
          <div>
            {kicker && <p className="font-mono text-[12px] uppercase tracking-[0.14em] text-mute">{kicker}</p>}
            {title && <h2 className="font-display text-[17px] font-semibold tracking-tight">{title}</h2>}
          </div>
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

const STATUS_STYLE: Record<string, string> = {
  verified: "border-lime/40 bg-lime/10 text-lime",
  suspected: "border-amber/40 bg-amber/10 text-amber",
  insufficient_evidence: "border-line-strong bg-raised text-dim",
  no_issue_found: "border-sky/30 bg-sky/10 text-sky",
};
const STATUS_ICON: Record<string, typeof CircleCheck> = {
  verified: CircleCheck, suspected: CircleDot, insufficient_evidence: CircleDashed, no_issue_found: CircleHelp,
};

export function StatusPill({ status }: { status: Status | string }) {
  const Icon = STATUS_ICON[status] ?? CircleDashed;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[12px] ${STATUS_STYLE[status] ?? STATUS_STYLE.insufficient_evidence}`}>
      <Icon size={12} aria-hidden /> {status === "no_issue_found" ? "no issue found" : label(status)}
    </span>
  );
}

export function VerdictTag({ verdict }: { verdict: string }) {
  const ok = verdict === "OK";
  const pending = verdict === "TESTING" || verdict === "COMPILATION_ERROR";
  return (
    <span className={`inline-block rounded px-1.5 py-0.5 font-mono text-[12px] ${ok ? "bg-lime/12 text-lime" : pending ? "bg-raised text-mute" : "bg-coral/12 text-coral"}`}>
      {verdict === "OK" ? "ACCEPTED" : label(verdict)}
    </span>
  );
}

export function ModeBadge({ mode }: { mode: string }) {
  const demo = mode.startsWith("DEMO");
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[12px] tracking-[0.12em] ${demo ? "border-amber/40 text-amber" : "border-lime/40 text-lime"}`}>
      {mode}
    </span>
  );
}

export function Stat({ value, label: l, sub }: { value: ReactNode; label: string; sub?: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="font-display text-[28px] font-semibold leading-none tabular-nums">{value}</div>
      <div className="mt-1.5 text-[13px] text-dim">{l}</div>
      {sub && <div className="mt-0.5 font-mono text-[12px] text-mute">{sub}</div>}
    </div>
  );
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-10 text-dim">
      <Loader2 size={16} className="animate-spin motion-reduce:animate-none" aria-hidden /> {what}…
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-lg border border-coral/40 bg-coral/8 p-4">
      <p className="flex items-center gap-2 font-medium text-coral"><AlertTriangle size={16} aria-hidden /> {label(error.code)}</p>
      {error.detail && <p className="mt-1 text-sm text-dim">{error.detail}</p>}
      {onRetry && <button onClick={onRetry} className="btn mt-3 rounded-md border border-line-strong px-3 py-1.5 text-sm hover:border-fg">Retry</button>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line-strong px-5 py-8 text-center">
      <p className="font-display text-[15px] font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-md text-sm text-dim">{children}</div>}
    </div>
  );
}

export function Note({ children }: { children: ReactNode }) {
  return <p className="max-w-[78ch] text-[12.5px] leading-relaxed text-mute">{children}</p>;
}

export function Button({ children, variant = "ghost", ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const cls = variant === "primary"
    ? "bg-lime text-ink hover:bg-[#d4ff4a] font-semibold"
    : "border border-line-strong text-fg hover:border-dim";
  return <button {...rest} className={`btn inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm disabled:opacity-50 ${cls} ${rest.className ?? ""}`}>{children}</button>;
}
