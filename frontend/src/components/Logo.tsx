import { Link } from "react-router-dom";

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="inline-flex items-center gap-2 font-mono text-[15px] font-semibold tracking-tight" aria-label="skill.issue home">
      <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="7" fill="#1c1f24" />
        <path d="M9 11l5 5-5 5" fill="none" stroke="#c6f432" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        <rect x="16" y="19" width="8" height="3" rx="1.5" fill="#ff6b5a" />
      </svg>
      {!compact && <span>skill<span className="text-lime">.</span>issue</span>}
    </Link>
  );
}
