import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import gsap from "gsap";
import { useGSAP } from "@gsap/react";
import { ArrowRight, FileJson, FlaskConical, Trash2 } from "lucide-react";
import { api, ApiError, type Profile } from "../lib/api";
import { useAsync } from "../lib/useAsync";
import { Button, ErrorState, ModeBadge } from "../components/ui";
import { Logo } from "../components/Logo";
import { day } from "../lib/format";

gsap.registerPlugin(useGSAP);

/** The one special moment: a raw verdict turns into a located, evidenced diagnosis. Values come from demo receipt demo-1003. */
function VerdictToDiagnosis() {
  const root = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const tl = gsap.timeline({ defaults: { ease: "power3.out" }, delay: 0.35 });
      tl.from(".t-line", { autoAlpha: 0, y: 6, duration: 0.4, stagger: 0.07 })
        .from(".t-strike", { scaleX: 0, duration: 0.45, ease: "power2.inOut" }, "+=0.35")
        .to(".t-verdict", { color: "#7d838d", duration: 0.3 }, "<")
        .from(".t-diag", { autoAlpha: 0, x: -8, duration: 0.4, stagger: 0.08 }, "+=0.1")
        .from(".t-hl", { scaleX: 0, transformOrigin: "left center", duration: 0.5 }, "<0.15")
        .from(".t-status", { autoAlpha: 0, scale: 0.94, duration: 0.35 }, "+=0.15");
    });
  }, { scope: root });

  return (
    <div ref={root} className="relative overflow-hidden rounded-2xl border border-line bg-panel shadow-[0_30px_80px_-40px_rgba(198,244,50,0.25)]">
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <span className="font-mono text-[12px] text-mute">receipt · demo-1003 · 9001:B Window Total</span>
        <span className="font-mono text-[12px] tracking-[0.12em] text-amber">DEMO (synthetic)</span>
      </div>
      <dl className="grid grid-cols-[88px_1fr] gap-x-4 gap-y-2.5 px-5 py-5 font-mono text-[13px] leading-snug">
        <dt className="t-line text-mute">verdict</dt>
        <dd className="t-line relative w-fit">
          <span className="t-verdict text-coral">WRONG ANSWER</span>
          <span className="t-strike absolute left-0 right-0 top-1/2 h-[2px] origin-left bg-fg/70" aria-hidden />
        </dd>
        <dt className="t-line text-mute">platform</dt>
        <dd className="t-line text-dim">that's all it tells you.</dd>

        <dt className="t-diag col-span-2 mt-2 border-t border-dashed border-line pt-3 text-[12px] uppercase tracking-[0.14em] text-lime">skill issue located</dt>
        <dt className="t-diag text-mute">cause</dt>
        <dd className="t-diag">boundary <span className="text-mute">/</span> exclusive_upper_bound</dd>
        <dt className="t-diag text-mute">line 10</dt>
        <dd className="t-diag relative w-fit overflow-hidden rounded px-1 -mx-1">
          <span className="t-hl absolute inset-0 bg-coral/18" aria-hidden />
          <span className="relative">for (int i = 0; i &lt; n - 1; i++)</span>
        </dd>
        <dt className="t-diag text-mute">input</dt>
        <dd className="t-diag">3 · 1 2 3</dd>
        <dt className="t-diag text-mute">expected</dt>
        <dd className="t-diag">6 <span className="text-mute">from an independent reference</span></dd>
        <dt className="t-diag text-mute">actual</dt>
        <dd className="t-diag text-coral">3</dd>
        <dt className="t-diag text-mute">status</dt>
        <dd className="t-status w-fit rounded-full border border-lime/40 bg-lime/10 px-2 py-0.5 text-[12px] text-lime">verified · one-line fix passes all tests</dd>
      </dl>
    </div>
  );
}

export default function Landing() {
  const nav = useNavigate();
  const [handle, setHandle] = useState("");
  const [busy, setBusy] = useState<null | "live" | "demo" | "json">(null);
  const [error, setError] = useState<ApiError | null>(null);
  const profiles = useAsync(() => api.profiles(), []);
  const hero = useRef<HTMLDivElement>(null);

  useGSAP(() => {
    gsap.matchMedia().add("(prefers-reduced-motion: no-preference)", () => {
      gsap.from("[data-enter]", { autoAlpha: 0, y: 14, duration: 0.6, ease: "power3.out", stagger: 0.06 });
    });
  }, { scope: hero });

  async function run(kind: "live" | "demo" | "json", file?: File) {
    setBusy(kind);
    setError(null);
    try {
      const p: Profile = kind === "demo" ? await api.importDemo() : kind === "json" ? await api.importJson(file!) : await api.importCodeforces(handle.trim());
      nav(`/p/${p.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "error", String(e)));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
        <Logo />
        <a href="#how" className="text-sm text-dim hover:text-fg">How evidence works</a>
      </header>

      <main ref={hero} className="mx-auto grid max-w-6xl items-center gap-12 px-5 pb-16 pt-6 sm:px-8 lg:min-h-[calc(100dvh-84px)] lg:grid-cols-[1.05fr_1fr] lg:pb-24">
        <div>
          <h1 data-enter className="font-display text-[clamp(2.3rem,5.4vw,4.1rem)] font-semibold leading-[1.02] tracking-[-0.025em]">
            Everyone says it's a skill issue. <span className="text-lime">We tell you which one.</span>
          </h1>
          <p data-enter className="mt-5 max-w-[56ch] text-[17px] leading-relaxed text-dim">
            A competitive programming diagnostic. Import your Codeforces history, attach the C++ you submitted, and get the mistake you keep making: the line,
            the input that breaks it, and whether it keeps showing up across different problems.
          </p>

          <form data-enter className="mt-8 flex max-w-xl flex-col gap-2.5 sm:flex-row" onSubmit={(e) => { e.preventDefault(); if (handle.trim()) run("live"); }}>
            <label htmlFor="handle" className="sr-only">Codeforces handle</label>
            <input id="handle" value={handle} onChange={(e) => setHandle(e.target.value)} placeholder="Codeforces handle"
              autoComplete="off" spellCheck={false} pattern="[A-Za-z0-9_.\-]{3,24}"
              className="h-11 w-full min-w-0 rounded-lg sm:flex-1 border border-line-strong bg-panel px-3.5 font-mono text-[15px] placeholder:text-mute focus:border-lime focus:outline-none" />
            <Button type="submit" variant="primary" className="h-11 px-5" disabled={!handle.trim() || busy !== null}>
              {busy === "live" ? "Fetching… (~30 s)" : <>Analyze <ArrowRight size={16} aria-hidden /></>}
            </Button>
          </form>
          <div data-enter className="mt-3 flex flex-wrap items-center gap-2.5">
            <Button onClick={() => run("demo")} disabled={busy !== null}>
              <FlaskConical size={15} aria-hidden /> {busy === "demo" ? "Loading demo…" : "Try demo (synthetic)"}
            </Button>
            <label className={`btn inline-flex cursor-pointer items-center gap-2 rounded-lg border border-line-strong px-3.5 py-2 text-sm hover:border-dim ${busy ? "pointer-events-none opacity-50" : ""}`}>
              <FileJson size={15} aria-hidden /> Import JSON
              <input type="file" accept="application/json,.json" className="sr-only" onChange={(e) => e.target.files?.[0] && run("json", e.target.files[0])} />
            </label>
          </div>
          <p data-enter className="mt-4 max-w-[64ch] text-[13px] leading-relaxed text-mute">
            The public API only shares submission metadata, never source code. A live import shows verdicts, contests and timing;
            diagnoses need the C++ you attach yourself. We never ask for your Codeforces password.
          </p>
          {error && <div className="mt-4 max-w-xl"><ErrorState error={error} /></div>}
        </div>
        <div data-enter><VerdictToDiagnosis /></div>
      </main>

      <section id="how" className="border-t border-line bg-panel/40">
        <div className="mx-auto grid max-w-6xl gap-12 px-5 py-16 sm:px-8 lg:grid-cols-[0.9fr_1.1fr]">
          <div>
            <h2 className="font-display text-3xl font-semibold tracking-tight">Wrong answer ≠ wrong algorithm.</h2>
            <p className="mt-3 max-w-[52ch] text-dim">
              A verdict tells you something failed. A diagnosis has to say what, where, and how sure we are.
              Every finding carries one of three labels, and none of them is a probability we made up.
            </p>
          </div>
          <dl className="divide-y divide-line border-y border-line">
            {[
              ["verified", "text-lime", "We reproduced the failure on a concrete input in an isolated runner and localised it: a one-line fix passes every test, or a sanitizer flags that exact line."],
              ["suspected", "text-amber", "The code and the problem constraints support it, but nothing has been executed to confirm it yet."],
              ["insufficient evidence", "text-dim", "No source, no context, or nothing the rules can stand behind. We say so instead of guessing."],
            ].map(([k, c, d]) => (
              <div key={k} className="grid gap-1 py-4 sm:grid-cols-[170px_1fr] sm:gap-6">
                <dt className={`font-mono text-sm ${c}`}>{k}</dt>
                <dd className="text-[15px] leading-relaxed text-dim">{d}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {profiles.error ? (
        <div className="mx-auto max-w-6xl px-5 py-10 sm:px-8"><ErrorState error={profiles.error} onRetry={profiles.reload} /></div>
      ) : profiles.data && profiles.data.length > 0 ? (
        <section className="mx-auto max-w-6xl px-5 py-12 sm:px-8">
          <h2 className="font-display text-lg font-semibold">Profiles on this machine</h2>
          <ul className="mt-4 divide-y divide-line rounded-xl border border-line">
            {profiles.data.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Link to={`/p/${p.id}`} className="font-mono text-[15px] hover:text-lime">{p.handle}</Link>
                <ModeBadge mode={p.mode_label} />
                <span className="text-sm text-mute">fetched {day(p.fetched_at)}</span>
                <button aria-label={`Delete ${p.handle}`} onClick={async () => { await api.deleteProfile(p.id); profiles.reload(); }}
                  className="btn ml-auto rounded-md p-1.5 text-mute hover:text-coral"><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-2 px-5 py-6 text-[12.5px] text-mute sm:px-8">
          <span>skill.issue · hackathon prototype · runs locally, your code stays on your machine</span>
          <span>Data: Codeforces official API (metadata only) · demo data is synthetic</span>
        </div>
      </footer>
    </div>
  );
}
