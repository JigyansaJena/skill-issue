"""Deterministic analytics. The API owns every number; the frontend only renders it.

Definitions (also in docs/ARCHITECTURE.md):
- judged submission: verdict not in EXCLUDED_VERDICTS (pending, compilation error, skipped, ...).
- context: contest (CONTESTANT, completed contest, timestamp inside the window) | practice | virtual |
  out_of_competition | ongoing | uncertain | unknown. Upsolving after the end is practice.
- attempt: one (profile, problem, context[, contest]) group of submissions; retries are not new attempts.
- observed first-attempt acceptance: first judged submission of an attempt is OK (history may be truncated).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Contest, Diagnosis, Objective, Problem, Profile, Submission

EXCLUDED_VERDICTS = {"TESTING", "SUBMITTED", "COMPILATION_ERROR", "SKIPPED", "REJECTED", "UNKNOWN", None}
MIN_PHASE_SAMPLES = 5      # judged submissions per (phase, difficulty bin) group
MIN_COHORT_ATTEMPTS = 3    # distinct attempts per (context, bin) for practice-vs-contest
MIN_FOLLOWUP = 3           # analysed problems before any recovery status other than insufficient
RECURRING_MIN = 2          # distinct problems
MISTAKE_STATUSES = ("verified", "suspected")
NON_MISTAKE = {"no_issue", "unknown"}


def is_judged(v: str | None) -> bool:
    return v not in EXCLUDED_VERDICTS


def bin_of(rating: int | None) -> str:
    if rating is None:
        return "unknown"
    lo = (rating // 200) * 200
    return f"{lo}-{lo + 199}"


def bin_key(b: str) -> tuple:
    return (1, 0) if b == "unknown" else (0, int(b.split("-")[0]))


def iso(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds") if ts is not None else None


def context_of(s: Submission) -> str:
    pt = s.participant_type
    c = s.contest
    if pt == "CONTESTANT":
        if c is None or c.start_ts is None or c.duration_s is None:
            return "uncertain"
        if c.phase != "FINISHED":
            return "ongoing"
        if c.start_ts <= s.created_ts < c.start_ts + c.duration_s:
            return "contest"
        return "practice" if s.created_ts >= c.start_ts + c.duration_s else "uncertain"
    return {"PRACTICE": "practice", "VIRTUAL": "virtual", "OUT_OF_COMPETITION": "out_of_competition"}.get(pt, "unknown")


def load(db: Session, profile_id: int) -> list[Submission]:
    q = (select(Submission).where(Submission.profile_id == profile_id)
         .options(selectinload(Submission.problem), selectinload(Submission.contest),
                  selectinload(Submission.diagnosis).selectinload(Diagnosis.evidence))
         .order_by(Submission.created_ts, Submission.external_id))
    return list(db.scalars(q).all())


@dataclass
class Attempt:
    problem: Problem
    context: str
    contest_id: int | None
    subs: list[Submission]

    @property
    def judged(self) -> list[Submission]:
        return [s for s in self.subs if is_judged(s.verdict)]

    @property
    def solved(self) -> bool:
        return any(s.verdict == "OK" for s in self.subs)

    @property
    def first_ac(self) -> Submission | None:
        return next((s for s in self.subs if s.verdict == "OK"), None)

    @property
    def failed_before_ac(self) -> int:
        n = 0
        for s in self.judged:
            if s.verdict == "OK":
                break
            n += 1
        return n

    @property
    def first_attempt_ok(self) -> bool | None:
        j = self.judged
        return None if not j else j[0].verdict == "OK"


def attempts(subs: list[Submission]) -> list[Attempt]:
    groups: dict[tuple, list[Submission]] = defaultdict(list)
    for s in subs:
        ctx = context_of(s)
        groups[(s.problem_id, ctx, s.contest_id if ctx == "contest" else None)].append(s)
    out = []
    for (pid, ctx, cid), lst in groups.items():
        lst.sort(key=lambda s: (s.created_ts, s.external_id))
        out.append(Attempt(lst[0].problem, ctx, cid, lst))
    out.sort(key=lambda a: (a.subs[0].created_ts, a.problem.key))
    return out


# ---------------- Contest Autopsy ----------------

def autopsy(db: Session, profile_id: int, contest: Contest) -> dict:
    subs = [s for s in load(db, profile_id) if s.contest_id == contest.id]
    official = [s for s in subs if context_of(s) == "contest"]
    excluded = [s for s in subs if context_of(s) != "contest"]
    dur = contest.duration_s or 0
    problems = {s.problem.index: s.problem for s in subs}
    if contest.problem_set_known:
        for p in db.scalars(select(Problem).where(Problem.profile_id == profile_id,
                                                  Problem.contest_external_id == contest.external_id)):
            problems.setdefault(p.index, p)
    lanes = []
    by_problem: dict[str, list[Submission]] = defaultdict(list)
    for s in official:
        by_problem[s.problem.index].append(s)
    for idx in sorted(set(problems) | set(contest.problem_indices or [])):
        p = problems.get(idx)
        lst = sorted(by_problem.get(idx, []), key=lambda s: s.created_ts)
        judged = [s for s in lst if is_judged(s.verdict)]
        first_ac = next((s for s in lst if s.verdict == "OK"), None)
        failed_before = 0
        for s in judged:
            if s.verdict == "OK":
                break
            failed_before += 1
        if lst:
            state = "solved" if first_ac else ("attempted_unsolved" if judged else "no_judged_attempt")
        else:
            state = "unattempted" if contest.problem_set_known else "unknown"
        span = (lst[-1].relative_s - lst[0].relative_s) if len(lst) >= 2 else None
        lanes.append({
            "index": idx, "problem_id": p.id if p else None, "name": p.name if p else None,
            "rating": p.rating if p else None, "tags": p.tags if p else [], "state": state,
            "failed_before_ac": failed_before if lst else None, "judged": len(judged),
            "first_ac_rel_s": first_ac.relative_s if first_ac else None,
            "attempt_span_s": span,
            "submissions": [{"id": s.id, "external_id": s.external_id, "rel_s": s.relative_s,
                             "phase": round(s.relative_s / dur, 4) if dur and s.relative_s is not None else None,
                             "verdict": s.verdict, "judged": is_judged(s.verdict),
                             "diagnosis": (s.diagnosis.category if s.diagnosis else None),
                             "diagnosis_status": (s.diagnosis.status if s.diagnosis else None)} for s in lst],
        })
    solved = sorted([l for l in lanes if l["state"] == "solved"], key=lambda l: l["first_ac_rel_s"])
    # observed submission sequence (not time allocation)
    seq = [s.problem.index for s in sorted(official, key=lambda s: s.created_ts)]
    switches = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    phase_counts = {"early": [0, 0], "middle": [0, 0], "late": [0, 0]}  # [judged, failed]
    for s in official:
        if not is_judged(s.verdict) or not dur or s.relative_s is None:
            continue
        ph = phase_name(s.relative_s / dur)
        phase_counts[ph][0] += 1
        phase_counts[ph][1] += s.verdict != "OK"
    insights = []
    for l in lanes:
        if l["state"] == "solved" and l["failed_before_ac"]:
            ids = ", ".join(x["external_id"] for x in l["submissions"] if x["judged"] and x["verdict"] != "OK")
            span = f" across a {round(l['attempt_span_s'] / 60)}-minute observed attempt span" if l["attempt_span_s"] else ""
            n = l["failed_before_ac"]
            insights.append(f"{n} failed judged submission{'s' if n != 1 else ''} on {l['index']} before acceptance{span} ({ids}).")
        if l["state"] == "attempted_unsolved":
            insights.append(f"{l['index']} remained unsolved after {l['judged']} judged submission{'s' if l['judged'] != 1 else ''}.")
    rated_solved = [l["rating"] for l in solved if l["rating"]]
    for l in lanes:
        if l["state"] == "unattempted" and l["rating"] and rated_solved and l["rating"] < max(rated_solved):
            insights.append(f"{l['index']} ({l['rating']}) was not attempted although a harder problem was solved: "
                            "possibly a missed opportunity, not a guaranteed solve or the cause of any rating change.")
    return {
        "contest": contest_out(contest),
        "lanes": lanes,
        "solve_order": [l["index"] for l in solved],
        "observed_sequence": seq,
        "problem_switches": switches,
        "phase_counts": {k: {"judged": v[0], "failed": v[1]} for k, v in phase_counts.items()},
        "excluded_submissions": [{"external_id": s.external_id, "context": context_of(s)} for s in excluded],
        "insights": insights,
        "limitations": [
            "Attempt span = last minus first observed submission; it is not thinking or coding time.",
            "Switches are the observed submission sequence, not how time was actually allocated or why a problem was left.",
            "Only official CONTESTANT submissions inside the contest window are counted; upsolving is practice.",
        ] + ([] if contest.problem_set_known else ["Full problem set unknown: unattempted problems cannot be listed."]),
    }


def phase_name(x: float) -> str:
    return "early" if x < 0.5 else ("middle" if x < 0.75 else "late")


def contest_out(c: Contest) -> dict:
    return {"id": c.id, "external_id": c.external_id, "name": c.name, "start": iso(c.start_ts), "duration_s": c.duration_s,
            "phase": c.phase, "rated": c.rated, "rank": c.rank, "old_rating": c.old_rating, "new_rating": c.new_rating,
            "rating_change": (c.new_rating - c.old_rating) if c.new_rating is not None and c.old_rating is not None else None,
            "problem_set_known": c.problem_set_known}


# ---------------- Difficulty & phase ----------------

def difficulty_table(atts: list[Attempt]) -> list[dict]:
    rows: dict[tuple, dict] = {}
    for a in atts:
        if a.context not in ("contest", "practice"):
            continue
        k = (a.context, bin_of(a.problem.rating))
        r = rows.setdefault(k, {"context": a.context, "bin": k[1], "attempted": 0, "solved": 0,
                                "first_attempt_ok": 0, "first_attempt_n": 0, "judged": 0, "failed": 0})
        r["attempted"] += 1
        r["solved"] += a.solved
        fa = a.first_attempt_ok
        if fa is not None:
            r["first_attempt_n"] += 1
            r["first_attempt_ok"] += fa
        r["judged"] += len(a.judged)
        r["failed"] += sum(1 for s in a.judged if s.verdict != "OK")
    out = sorted(rows.values(), key=lambda r: (r["context"], bin_key(r["bin"])))
    for r in out:
        r["solve_rate"] = _rate(r["solved"], r["attempted"])
        r["first_attempt_rate"] = _rate(r["first_attempt_ok"], r["first_attempt_n"])
        r["mistake_rate"] = _rate(r["failed"], r["judged"])
    return out


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def phase_comparison(subs: list[Submission]) -> dict:
    cells: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for s in subs:
        if context_of(s) != "contest" or not is_judged(s.verdict) or s.relative_s is None or not s.contest.duration_s:
            continue
        ph = phase_name(s.relative_s / s.contest.duration_s)
        c = cells[(bin_of(s.problem.rating), ph)]
        c[0] += 1
        c[1] += s.verdict != "OK"
    bins = sorted({b for b, _ in cells}, key=bin_key)
    table = [{"bin": b, **{ph: {"judged": cells[(b, ph)][0], "failed": cells[(b, ph)][1],
                                "fail_rate": _rate(cells[(b, ph)][1], cells[(b, ph)][0])}
                           for ph in ("early", "middle", "late")}} for b in bins]
    matched = [b for b in bins if b != "unknown" and cells[(b, "early")][0] >= MIN_PHASE_SAMPLES
               and cells[(b, "late")][0] >= MIN_PHASE_SAMPLES]
    result = {"rule": f"phase = elapsed / duration; early < 0.5, middle 0.5-0.75, late >= 0.75; a bin is compared only "
                      f"when both early and late have >= {MIN_PHASE_SAMPLES} judged contest submissions",
              "table": table, "matched_bins": matched}
    if not matched:
        result.update(status="insufficient_evidence",
                      summary="Not enough evidence yet: no difficulty bin has enough early and late judged submissions.")
        return result
    e = [sum(cells[(b, "early")][i] for b in matched) for i in (0, 1)]
    l = [sum(cells[(b, "late")][i] for b in matched) for i in (0, 1)]
    er, lr = e[1] / e[0], l[1] / l[0]
    result.update(status="computed", pooled={"early": {"judged": e[0], "failed": e[1], "fail_rate": round(er, 4)},
                                             "late": {"judged": l[0], "failed": l[1], "fail_rate": round(lr, 4)}},
                  summary=(f"In matched bins {', '.join(matched)}: late-phase failed rate {l[1]}/{l[0]} vs early {e[1]}/{e[0]}. "
                           "Association only: timing and difficulty can be confounded; this does not show time pressure caused failures."))
    return result


def practice_vs_contest(table: list[dict]) -> dict:
    by = defaultdict(dict)
    for r in table:
        by[r["bin"]][r["context"]] = r
    rows = []
    for b, d in sorted(by.items(), key=lambda kv: bin_key(kv[0])):
        if b == "unknown" or "contest" not in d or "practice" not in d:
            continue
        c, p = d["contest"], d["practice"]
        ok = c["first_attempt_n"] >= MIN_COHORT_ATTEMPTS and p["first_attempt_n"] >= MIN_COHORT_ATTEMPTS
        rows.append({"bin": b, "contest": [c["first_attempt_ok"], c["first_attempt_n"]],
                     "practice": [p["first_attempt_ok"], p["first_attempt_n"]], "comparable": ok})
    comparable = [r for r in rows if r["comparable"]]
    return {"rule": f"observed first-attempt acceptance per difficulty bin; compared only with >= {MIN_COHORT_ATTEMPTS} attempts in both contexts",
            "rows": rows, "status": "computed" if comparable else "insufficient_evidence"}


# ---------------- Skill Issue DNA ----------------

def mistake_dna(db: Session, profile_id: int) -> dict:
    """Fingerprints are controlled (category, subtype) labels, rolled up to category-level patterns.
    Every count is distinct problems; retries on one problem count once."""
    subs = load(db, profile_id)
    analysed_problems = {s.problem_id for s in subs if s.diagnosis and s.diagnosis.context_coverage != "none"}
    cats: dict[str, dict] = {}
    for s in subs:
        d = s.diagnosis
        if not d or d.status not in MISTAKE_STATUSES or d.category in NON_MISTAKE:
            continue
        cat = cats.setdefault(d.category, {"category": d.category, "problems": {}})
        pr = cat["problems"].setdefault(s.problem_id, {
            "problem_id": s.problem_id, "key": s.problem.key, "name": s.problem.name, "rating": s.problem.rating,
            "bin": bin_of(s.problem.rating), "tags": s.problem.tags, "status": "suspected", "subtypes": set(),
            "submissions": [], "contexts": set(), "phases": set(), "first_ts": s.created_ts, "last_ts": s.created_ts})
        if d.status == "verified":
            pr["status"] = "verified"
        pr["subtypes"].add(d.subtype)
        ctx = context_of(s)
        pr["contexts"].add(ctx)
        if ctx == "contest" and s.relative_s is not None and s.contest.duration_s:
            pr["phases"].add(phase_name(s.relative_s / s.contest.duration_s))
        pr["submissions"].append({"id": s.id, "external_id": s.external_id, "verdict": s.verdict, "status": d.status,
                                  "subtype": d.subtype, "line": d.line_start})
        pr["first_ts"], pr["last_ts"] = min(pr["first_ts"], s.created_ts), max(pr["last_ts"], s.created_ts)
    out = []
    for cat_name, cat in cats.items():
        probs = list(cat["problems"].values())
        sub_rows: dict[str, dict] = {}
        for p in probs:
            for st in p["subtypes"]:
                r = sub_rows.setdefault(st, {"subtype": st, "distinct_problems": 0, "verified_problems": 0, "suspected_problems": 0})
                r["distinct_problems"] += 1
                if p["status"] == "verified":
                    r["verified_problems"] += 1
                else:
                    r["suspected_problems"] += 1
        for r in sub_rows.values():
            r["recurring"] = r["distinct_problems"] >= RECURRING_MIN
        verified = sum(1 for p in probs if p["status"] == "verified")
        tags = Counter(t for p in probs for t in p["tags"])
        ctx = Counter(c for p in probs for c in p["contexts"])
        for p in probs:
            p["contexts"], p["phases"], p["subtypes"] = sorted(p["contexts"]), sorted(p["phases"]), sorted(p["subtypes"])
            p["first"], p["last"] = iso(p.pop("first_ts")), iso(p.pop("last_ts"))
        out.append({
            "category": cat_name, "distinct_problems": len(probs), "verified_problems": verified,
            "suspected_problems": len(probs) - verified, "recurring": len(probs) >= RECURRING_MIN,
            "submission_count": sum(len(p["submissions"]) for p in probs),
            "analysed_denominator": len(analysed_problems),
            "per_100_analysed": round(100 * len(probs) / len(analysed_problems), 1) if analysed_problems else None,
            "subtypes": sorted(sub_rows.values(), key=lambda r: (-r["verified_problems"], -r["distinct_problems"], r["subtype"])),
            "tags": dict(tags.most_common()), "bins": dict(sorted(Counter(p["bin"] for p in probs).items(), key=lambda kv: bin_key(kv[0]))),
            "context_split": dict(ctx),
            "date_range": [min(p["first"] for p in probs), max(p["last"] for p in probs)],
            "problems": sorted(probs, key=lambda p: (p["status"] != "verified", p["first"])),
        })
    out.sort(key=lambda r: (-r["verified_problems"], -r["suspected_problems"], r["category"]))
    for i, r in enumerate(out):
        r["rank"] = i + 1
    with_source = sum(1 for s in subs if s.source)
    return {"patterns": out, "graph": _graph(out),
            "coverage": {"submissions": len(subs), "with_source": with_source,
                         "distinct_problems_total": len({s.problem_id for s in subs}),
                         "distinct_problems_analysed": len(analysed_problems)},
            "rules": [f"A pattern is recurring after >= {RECURRING_MIN} distinct problems.",
                      "Each diagnosis is fingerprinted by a controlled category + subtype (never raw LLM wording), then rolled up by category.",
                      "Counts are distinct problems, not submissions: retries on one problem count once.",
                      "Ranked by verified recurrence, then suspected recurrence. No weakness scores.",
                      "Problems without source are not counted as mistake-free; see coverage."]}


def _graph(patterns: list[dict]) -> dict:
    nodes, edges = {}, Counter()
    for r in patterns:
        c = f"cat:{r['category']}"
        nodes[c] = {"id": c, "label": r["category"], "level": 0}
        for p in r["problems"]:
            for st in p["subtypes"]:
                sn = f"sub:{r['category']}/{st}"
                nodes[sn] = {"id": sn, "label": st, "level": 1}
                edges[(c, sn)] += 1
                for t in p["tags"]:
                    tn = f"tag:{t}"
                    nodes[tn] = {"id": tn, "label": t, "level": 2}
                    edges[(sn, tn)] += 1
                    for ph in p["phases"] or ["outside_contest"]:
                        pn = f"phase:{ph}"
                        nodes[pn] = {"id": pn, "label": ph, "level": 3}
                        edges[(tn, pn)] += 1
    return {"nodes": sorted(nodes.values(), key=lambda n: (n["level"], n["id"])),
            "edges": [{"from": a, "to": b, "weight": w} for (a, b), w in sorted(edges.items())]}


# ---------------- Recovery ----------------

def _split_ts(prof: Profile, subs: list[Submission]) -> int | None:
    if prof.scope.get("baseline_end_ts"):
        return int(prof.scope["baseline_end_ts"])
    ts = [s.created_ts for s in subs if s.diagnosis and s.diagnosis.context_coverage != "none"]
    return int(median(ts)) if len(ts) >= 2 else None


def _window_stats(subs: list[Submission], cat: str, sub: str | None, topic: str | None) -> dict:
    analysed: dict[int, Submission] = {}
    hits: dict[int, str] = {}
    for s in subs:
        d = s.diagnosis
        if not d or d.context_coverage == "none":
            continue
        if topic and topic not in (s.problem.tags or []):
            continue
        analysed.setdefault(s.problem_id, s)
        if d.category == cat and (sub is None or d.subtype == sub) and d.status in MISTAKE_STATUSES:
            if hits.get(s.problem_id) != "verified":
                hits[s.problem_id] = d.status
    n = len(analysed)
    v = sum(1 for x in hits.values() if x == "verified")
    su = len(hits) - v
    return {"analysed_problems": n, "verified": v, "suspected": su,
            "per_100": round(100 * (v + su) / n, 1) if n else None,
            "problem_ids": sorted(analysed)}


def recovery(db: Session, prof: Profile, regenerate: bool = False) -> dict:
    subs = load(db, prof.id)
    split = _split_ts(prof, subs)
    dna = mistake_dna(db, prof.id)
    if split is None:
        return {"status": "insufficient_evidence", "split": None, "objectives": [],
                "message": "Not enough evidence yet: attach source to at least two submissions to create a baseline."}
    base = [s for s in subs if s.created_ts < split]
    follow = [s for s in subs if s.created_ts >= split]
    existing = db.scalars(select(Objective).where(Objective.profile_id == prof.id).order_by(Objective.priority)).all()
    if regenerate or not existing:
        for o in existing:
            db.delete(o)
        db.flush()
        candidates = [p for p in dna["patterns"] if p["recurring"]] + [p for p in dna["patterns"] if not p["recurring"]]
        for i, p in enumerate(candidates[:3]):
            topic = next(iter(p["tags"]), None)
            snap = _window_stats(base, p["category"], None, None)
            db.add(Objective(profile_id=prof.id, priority=i + 1, category=p["category"], subtype="any", payload={
                "subtypes": [r["subtype"] for r in p["subtypes"]],
                "topic": topic, "baseline": snap, "baseline_end": iso(split), "window": 10, "allowed_verified": 1,
                "pattern_rank": p["rank"], "verified_problems": p["verified_problems"], "suspected_problems": p["suspected_problems"]}))
        db.commit()
        existing = db.scalars(select(Objective).where(Objective.profile_id == prof.id).order_by(Objective.priority)).all()
    objectives = []
    for o in existing:
        pl = o.payload
        fu = _window_stats(follow, o.category, None, None)
        fu_topic = _window_stats(follow, o.category, None, pl["topic"]) if pl["topic"] else None
        b = pl["baseline"]
        if fu["analysed_problems"] < MIN_FOLLOWUP:
            status = "insufficient_evidence"
        elif fu["analysed_problems"] >= pl["window"] and fu["verified"] <= pl["allowed_verified"]:
            status = "target_met"
        elif b["per_100"] is not None and fu["per_100"] is not None and fu["per_100"] < b["per_100"]:
            status = "improving"
        else:
            status = "needs_work"
        objectives.append({
            "id": o.id, "priority": o.priority, "category": o.category, "subtypes": pl.get("subtypes", []), "topic": pl["topic"],
            "title": _objective_title(o.category),
            "target": f"On the next {pl['window']} analysed problems, at most {pl['allowed_verified']} verified "
                      f"{o.category.replace('_', ' ')} failure.",
            "rationale": f"Ranked #{pl['pattern_rank']} in Skill Issue DNA: {pl['verified_problems']} verified and "
                         f"{pl['suspected_problems']} suspected distinct problems.",
            "baseline": b, "follow_up": fu, "follow_up_topic_cohort": fu_topic,
            "baseline_end": pl["baseline_end"], "status": status,
            "progress": f"{fu['analysed_problems']}/{pl['window']} analysed problems in the follow-up window",
            "recommended_practice": _practice(o.category, o.subtype),
            "practice_links": _practice_links(db, prof, pl["topic"], subs),
            "how_to_evaluate": "Attach source for each new attempt and run diagnosis; the count updates from stored records.",
        })
    return {"status": "computed", "split": iso(split),
            "split_source": "demo fixture baseline_end_ts" if prof.scope.get("baseline_end_ts") else "median timestamp of analysed submissions",
            "objectives": objectives,
            "rules": [f"Status needs >= {MIN_FOLLOWUP} analysed follow-up problems; 'target met' needs the full window.",
                      "Missing source is not counted as 'no mistake'.",
                      "A few clean problems do not mean a mistake is permanently gone."]}


def _objective_title(cat: str) -> str:
    return {"boundary": "Boundaries that hold at the first and last element",
            "integer_overflow": "Widen before you multiply",
            "implementation": "Indexes that stay inside the container",
            "complexity": "Complexity that fits the constraints",
            "incorrect_assumption": "Check the assumptions the statement doesn't promise",
            "algorithmic_logic": "Prove the approach before coding it"}.get(cat, cat.replace("_", " ").capitalize())


def _practice(cat: str, sub: str) -> list[str]:
    if cat == "boundary":
        return ["Before submitting, test n = 1, the largest index and an empty/full range by hand.",
                "Write the loop invariant (closed [lo, hi] or half-open [lo, hi)) as a comment and keep updates consistent.",
                "Compare against a brute force on random small inputs."]
    if cat == "integer_overflow":
        return ["Multiply the maximum values from the constraints before choosing int or long long.",
                "Build once with -fsanitize=undefined on the max test."]
    if cat == "complexity":
        return ["Estimate operations from the constraints before coding (n²/2 at n = 2·10⁵ is 2·10¹⁰).",
                "Practise sort + two pointers and binary-search counting."]
    if cat == "implementation":
        return ["Decide 0- or 1-indexing once and size containers to match.", "Compile with -D_GLIBCXX_ASSERTIONS locally."]
    return ["Re-derive the approach on paper and test against a brute force."]


def _practice_links(db: Session, prof: Profile, topic: str | None, subs: list[Submission]) -> list[dict]:
    """Only real, previously imported problem records with a known URL (never synthetic, never guessed)."""
    if not topic:
        return []
    solved = {s.problem_id for s in subs if s.verdict == "OK"}
    rows = db.scalars(select(Problem).where(Problem.profile_id == prof.id, Problem.url.is_not(None))).all()
    picks = [p for p in rows if topic in (p.tags or []) and p.id not in solved]
    return [{"key": p.key, "name": p.name, "rating": p.rating, "url": p.url, "tags": p.tags} for p in picks[:5]]


# ---------------- Overview & report ----------------

def overview(db: Session, prof: Profile) -> dict:
    subs = load(db, prof.id)
    atts = attempts(subs)
    ctx = Counter(context_of(s) for s in subs)
    diag_status = Counter(s.diagnosis.status for s in subs if s.diagnosis)
    dna = mistake_dna(db, prof.id)
    contests = db.scalars(select(Contest).where(Contest.profile_id == prof.id).order_by(Contest.start_ts)).all()
    table = difficulty_table(atts)
    return {
        "coverage": {
            "submissions": len(subs), "by_context": dict(ctx),
            "judged": sum(1 for s in subs if is_judged(s.verdict)),
            "excluded_verdicts": sum(1 for s in subs if not is_judged(s.verdict)),
            "with_source": sum(1 for s in subs if s.source),
            "diagnosed": sum(1 for s in subs if s.diagnosis),
            "diagnosis_status": dict(diag_status),
            "distinct_problems": len({s.problem_id for s in subs}),
            "contests": len(contests),
            "first": iso(prof.scope.get("first_ts")), "last": iso(prof.scope.get("last_ts")),
        },
        "rating_history": [{"contest": c.name, "external_id": c.external_id, "date": iso(c.start_ts),
                            "new_rating": c.new_rating, "change": (c.new_rating - c.old_rating) if c.new_rating is not None and c.old_rating is not None else None,
                            "rank": c.rank} for c in contests],
        "top_findings": [{"category": p["category"], "subtypes": [r["subtype"] for r in p["subtypes"]],
                          "distinct_problems": p["distinct_problems"], "analysed_denominator": p["analysed_denominator"],
                          "verified": p["verified_problems"], "suspected": p["suspected_problems"], "recurring": p["recurring"],
                          "evidence": [s for pr in p["problems"][:3] for s in pr["submissions"][:1]]}
                         for p in dna["patterns"][:3]],
        "difficulty": table,
        "phase": phase_comparison(subs),
        "practice_vs_contest": practice_vs_contest(table),
    }


def report_markdown(db: Session, prof: Profile, base_url: str = "") -> str:
    ov = overview(db, prof)
    dna = mistake_dna(db, prof.id)
    rec = recovery(db, prof)
    from .importer import profile_mode_label
    L = [f"# skill.issue report — {prof.handle}", "",
         f"Mode: **{profile_mode_label(prof.origin)}** · generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}", ""]
    if prof.scope.get("synthetic"):
        L += ["> Synthetic demo data. Not a real user's history.", ""]
    cv = ov["coverage"]
    L += ["## Data coverage", "",
          f"- Submissions: {cv['submissions']} ({cv['judged']} judged), contexts: " + ", ".join(f"{k} {v}" for k, v in cv["by_context"].items()),
          f"- With source: {cv['with_source']}; diagnosed: {cv['diagnosed']} ({', '.join(f'{k} {v}' for k, v in cv['diagnosis_status'].items())})",
          f"- Window: {cv['first']} → {cv['last']}", ""]
    L += ["## Skill Issue DNA", "", "| # | Pattern | Verified | Suspected | Analysed denominator | Evidence |", "|---|---|---|---|---|---|"]
    for p in dna["patterns"]:
        ev = ", ".join(f"[{s['external_id']}]({base_url}/receipts/{s['id']})" for pr in p["problems"] for s in pr["submissions"][:1])
        L.append(f"| {p['rank']} | {p['category']} ({', '.join(r['subtype'] for r in p['subtypes'])}){' — recurring' if p['recurring'] else ''} | "
                 f"{p['verified_problems']} | {p['suspected_problems']} | {p['analysed_denominator']} | {ev} |")
    L += ["", "## Contest-phase comparison", "", ov["phase"]["summary"], ""]
    L += ["## Learning objectives", ""]
    for o in rec.get("objectives", []):
        b, f = o["baseline"], o["follow_up"]
        L += [f"### {o['priority']}. {o['title']}  — status: `{o['status']}`", "",
              f"- Target: {o['target']}", f"- Why: {o['rationale']}",
              f"- Baseline (before {o['baseline_end']}): {b['verified']} verified + {b['suspected']} suspected in {b['analysed_problems']} analysed problems",
              f"- Follow-up: {f['verified']} verified + {f['suspected']} suspected in {f['analysed_problems']} analysed problems",
              "- Practice: " + " ".join(o["recommended_practice"]), ""]
    L += ["## Limitations", "", "- Verified = reproduced counterexample + localisation; suspected = unconfirmed reasoning.",
          "- Missing source is never treated as 'no mistake'. Timing comparisons are associations, not causes.", ""]
    return "\n".join(L)
