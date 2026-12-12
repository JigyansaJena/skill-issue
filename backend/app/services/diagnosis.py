"""Root-cause diagnosis + evidence (Receipts).

Status rules (never relaxed):
- verified: an executed counterexample reproduces the failure AND localisation evidence supports
  this exact diagnosis (a controlled one-change fix passes every test, or a sanitizer flags the diagnosed line).
- suspected: plausible source-based reasoning (elevated static candidate, or validated LLM output) without confirmation.
- insufficient_evidence: no source / no supported candidate.
- no_issue_found: accepted submission where no rule fired (clean control).
LLM output can never produce "verified".
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ANALYZER_VERSION
from ..models import Diagnosis, Evidence, ReceiptRecord, Submission
from . import llm
from .importer import sha256
from .static_analysis import analyze

VERIFIED_LIMITS = [
    "Verified means a failing case was reproduced and the diagnosed line was localised; it does not prove this was the only bug.",
]


def _coverage(sub: Submission) -> str:
    if not sub.source:
        return "none"
    p = sub.problem
    if p.statement and p.constraints:
        return "full"
    if p.statement or p.constraints:
        return "partial"
    return "source_only"


def _matching_receipt(db: Session, sub: Submission) -> ReceiptRecord | None:
    if not sub.source:
        return None
    h = sha256(sub.source)
    return db.scalar(select(ReceiptRecord).where(ReceiptRecord.profile_id == sub.profile_id,
                                                 ReceiptRecord.source_sha256 == h))


def _evidence_from_receipt(rec: ReceiptRecord, diag: Diagnosis) -> tuple[list[Evidence], bool, str]:
    r = rec.payload
    runner = r.get("runner", {})
    prov = (f"Executed by the local isolated runner ({runner.get('version')}, image {runner.get('image')}, "
            f"network {runner.get('network')}) at {runner.get('executed_at')}. Expected output from an independent "
            f"trusted reference solution. Stored receipt ({rec.origin}); not a live rerun.")
    meta = {"runner": runner, "comparison": r.get("comparison"), "receipt_submission": r.get("submission_id")}
    out: list[Evidence] = []
    reproduced = False
    for t in r.get("tests", []):
        kind = "counterexample" if t["role"] == "counterexample" else "regression"
        if kind == "counterexample" and t["status"] == "reproduced":
            reproduced = True
        out.append(Evidence(kind=kind, test_input=t["input"], expected=t["expected"], actual=t.get("actual"),
                            checker=r.get("comparison", "whitespace"), status=t["status"],
                            detail=t.get("note"), run_meta={**meta, "exit_code": t.get("exit_code"), "time_ms": t.get("time_ms")},
                            provenance=prov, executed=True))
    fix_ok = bool(r.get("fix_compiled")) and all(t.get("fixed_matches") for t in r.get("tests", []))
    if r.get("fix_description"):
        out.append(Evidence(kind="fix_check", test_input=None, expected=None, actual=None, checker=r.get("comparison", "whitespace"),
                            status="passed" if fix_ok else "failed",
                            detail=f"Controlled one-change fix: {r['fix_description']}. "
                                   f"{'Passes every stored test (counterexample + regression).' if fix_ok else 'Did not pass every test.'}",
                            run_meta=meta, provenance=prov, executed=True))
    san_ok = False
    san = r.get("sanitizer")
    if san:
        line = diag.line_start
        san_ok = bool(san.get("finding")) and line is not None and f":{line}:" in (san.get("report") or "")
        out.append(Evidence(kind="sanitizer", test_input=r["tests"][0]["input"] if r.get("tests") else None,
                            expected=None, actual=None, checker="sanitizer", status="finding" if san.get("finding") else "no_finding",
                            detail=(san.get("report") or "")[:1500], run_meta={**meta, "build": san.get("build")},
                            provenance=prov, executed=True))
    claim = r.get("claim", {})
    claim_matches = (claim.get("category") == diag.category and claim.get("subtype") == diag.subtype
                     and diag.line_start is not None and diag.line_start <= claim.get("line", -1) <= (diag.line_end or diag.line_start))
    verified = reproduced and claim_matches and (fix_ok or san_ok)
    repro = "reproduced" if reproduced else "not_reproduced"
    return out, verified, repro


def diagnose(db: Session, sub: Submission, *, use_llm: bool = False, allow_third_party: bool = False) -> Diagnosis:
    if sub.diagnosis is not None:
        sub.diagnosis = None  # delete-orphan cascade removes the old row and its evidence
        db.flush()
    p = sub.problem
    coverage = _coverage(sub)
    d = Diagnosis(submission_id=sub.id, analyzer_version=ANALYZER_VERSION, context_coverage=coverage,
                  reproduction_status="unavailable", secondary=[], concepts=[])
    if not sub.source:
        d.category, d.subtype, d.status = "unknown", "missing_source", "insufficient_evidence"
        d.rationale = ("No source code is attached. The verdict alone cannot tell us the root cause "
                       "(wrong answer ≠ wrong algorithm). Attach the C++ source and problem context to analyse it.")
        d.evidence_source = "none"
        sub.diagnosis = d
        db.flush()
        return d

    cands = analyze(sub.source, statement=p.statement, constraints=p.constraints)
    elevated = [c for c in cands if c.elevated]
    d.secondary = [{**c.as_dict(), "role": "secondary" if c.elevated else "candidate_only"} for c in cands[1:]] if elevated else \
        [{**c.as_dict(), "role": "candidate_only"} for c in cands]
    if elevated:
        c = elevated[0]
        d.category, d.subtype, d.status = c.category, c.subtype, "suspected"
        d.line_start, d.line_end = c.line_start, c.line_end
        d.rationale = f"{c.rationale} Elevated because {c.elevation_reason}."
        d.concepts, d.suggested_fix, d.evidence_source = c.concepts, c.suggested_fix, "static"
        if sub.verdict == "OK":
            d.rationale += " The submission was accepted, so this is a latent risk rather than the cause of a failure."
    else:
        d.evidence_source = "static"
        if sub.verdict == "OK":
            d.category, d.subtype, d.status = "no_issue", "clean", "no_issue_found"
            d.rationale = "Accepted, and no static rule fired. Counted as an analysed problem with no recorded mistake."
        else:
            d.category, d.subtype, d.status = "unknown", "no_supported_candidate", "insufficient_evidence"
            d.rationale = ("No candidate is supported by the code and the supplied context, so we do not guess. "
                           "Wrong answer ≠ wrong algorithm." + (" Unelevated candidates are listed below." if cands else ""))

    d.llm_provider_status = "not_requested"
    if use_llm:
        if not allow_third_party:
            d.llm_provider_status = "consent_not_given"
        else:
            res, st = llm.diagnose(sub.source, sub.verdict, p.statement, p.constraints)
            d.llm_provider_status = st
            if res is not None and d.status == "insufficient_evidence" and res.category != "unknown":
                d.category, d.subtype, d.status = res.category, res.subtype, "suspected"
                d.line_start, d.line_end = res.line_start, res.line_end
                d.rationale = f"[LLM, unconfirmed] {res.rationale}"
                d.suggested_fix, d.concepts, d.evidence_source = res.suggested_fix, res.concepts[:5], "llm"
            elif res is not None:
                d.secondary = d.secondary + [{"category": res.category, "subtype": res.subtype, "line_start": res.line_start,
                                              "line_end": res.line_end, "rationale": res.rationale, "role": "llm_opinion"}]
    sub.diagnosis = d
    db.flush()

    rec = _matching_receipt(db, sub)
    if rec is not None and d.category not in ("no_issue",):
        evidence, verified, repro = _evidence_from_receipt(rec, d)
        d.evidence.extend(evidence)
        d.reproduction_status = repro
        if verified and d.evidence_source == "static":
            d.status = "verified"
            d.evidence_source = "static+receipt"
    db.flush()
    return d


def limitations(d: Diagnosis) -> list[str]:
    out = []
    if d.status == "verified":
        out += VERIFIED_LIMITS
    if d.status == "suspected":
        out.append("Suspected: plausible from the code and context, but no executed counterexample localises it yet.")
    if d.category == "complexity":
        out.append("A TLE verdict alone is not evidence of asymptotic complexity; this relies on the stated constraints.")
    if d.category == "integer_overflow":
        out.append("Signed overflow is undefined behaviour: the wrong value observed is one possible outcome, not a guarantee.")
    if d.context_coverage in ("source_only", "partial"):
        out.append("Problem statement/constraints are incomplete, so some rules could not be applied.")
    if d.evidence_source == "llm":
        out.append("This label came from an LLM and was validated for format only, not for correctness.")
    if any(e.executed for e in d.evidence):
        out.append("Evidence shown is a stored receipt from the local runner, not a live rerun.")
    return out


def diagnose_all(db: Session, profile_id: int) -> int:
    subs = db.scalars(select(Submission).where(Submission.profile_id == profile_id)).all()
    for s in subs:
        if s.source:
            diagnose(db, s)
    db.commit()
    return len(subs)
