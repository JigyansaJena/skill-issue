from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import ANALYZER_VERSION
from ..config import settings
from ..db import get_db
from ..models import Contest, Diagnosis, Profile, ReceiptRecord, Submission
from ..schemas import (CodeforcesImportRequest, DiagnoseRequest, DiagnosisOut, EvidenceOut, ProfileOut,
                       SourceAttachRequest)
from ..services import analytics, diagnosis as diag_svc, llm
from ..services.codeforces import CodeforcesError, fetch_profile
from ..services.importer import (ImportValidationError, import_demo, import_json, load_payload, profile_mode_label,
                                 record_run, sha256)

router = APIRouter()


def err(status: int, code: str, detail: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, "detail": detail})


def get_profile(db: Session, pid: int) -> Profile:
    p = db.get(Profile, pid)
    if not p:
        raise err(404, "profile_not_found")
    return p


def get_submission(db: Session, sid: int) -> Submission:
    s = db.scalar(select(Submission).where(Submission.id == sid).options(
        selectinload(Submission.problem), selectinload(Submission.contest),
        selectinload(Submission.diagnosis).selectinload(Diagnosis.evidence)))
    if not s:
        raise err(404, "submission_not_found")
    return s


def profile_out(p: Profile) -> ProfileOut:
    return ProfileOut(id=p.id, handle=p.handle, origin=p.origin, mode_label=profile_mode_label(p.origin),
                      fetched_at=p.fetched_at.isoformat(timespec="seconds"), rating=p.rating, max_rating=p.max_rating,
                      rank=p.rank, scope=p.scope or {})


def diagnosis_out(s: Submission, d: Diagnosis) -> DiagnosisOut:
    return DiagnosisOut(
        submission_id=s.id, submission_external_id=s.external_id, category=d.category, subtype=d.subtype,
        lines={"start": d.line_start, "end": d.line_end or d.line_start} if d.line_start else None,
        rationale=d.rationale, status=d.status, reproduction_status=d.reproduction_status, evidence_source=d.evidence_source,
        context_coverage=d.context_coverage, analyzer_version=d.analyzer_version, concepts=d.concepts or [],
        secondary=d.secondary or [], suggested_fix=d.suggested_fix, llm_provider_status=d.llm_provider_status,
        evidence=[EvidenceOut(id=e.id, kind=e.kind, test_input=e.test_input, expected=e.expected, actual=e.actual,
                              checker=e.checker, status=e.status, detail=e.detail, run_meta=e.run_meta or {},
                              provenance=e.provenance, executed=e.executed) for e in d.evidence],
        limitations=diag_svc.limitations(d))


def submission_row(s: Submission) -> dict[str, Any]:
    d = s.diagnosis
    return {"id": s.id, "external_id": s.external_id, "created": analytics.iso(s.created_ts),
            "problem": {"id": s.problem.id, "key": s.problem.key, "name": s.problem.name, "rating": s.problem.rating,
                        "tags": s.problem.tags, "url": s.problem.url},
            "contest": {"id": s.contest.id, "name": s.contest.name} if s.contest else None,
            "context": analytics.context_of(s), "participant_type": s.participant_type, "verdict": s.verdict,
            "judged": analytics.is_judged(s.verdict), "language": s.language, "passed_tests": s.passed_tests,
            "relative_s": s.relative_s, "has_source": bool(s.source),
            "diagnosis": {"category": d.category, "subtype": d.subtype, "status": d.status,
                          "reproduction_status": d.reproduction_status, "line": d.line_start} if d else None}


# ---------------- meta ----------------

@router.get("/api/meta")
def meta() -> dict:
    return {"version": "1.0.0", "analyzer_version": ANALYZER_VERSION, "public_mode": settings.public_mode,
            "llm": {"provider": "groq", "status": llm.status(), "model": settings.groq_model if settings.llm_configured else None},
            "runner": "local operator CLI only (runner/run.py); the API never executes code",
            "limits": {"max_submissions": settings.max_submissions, "max_contests": settings.max_contests,
                       "max_source_bytes": settings.max_source_bytes}}


@router.get("/api/profiles")
def list_profiles(db: Session = Depends(get_db)) -> list[ProfileOut]:
    return [profile_out(p) for p in db.scalars(select(Profile).order_by(Profile.fetched_at.desc()))]


@router.delete("/api/profiles/{pid}")
def delete_profile(pid: int, db: Session = Depends(get_db)) -> dict:
    db.delete(get_profile(db, pid))
    db.commit()
    return {"deleted": pid}


# ---------------- import ----------------

@router.post("/api/import/demo")
def import_demo_route(db: Session = Depends(get_db)) -> ProfileOut:
    prof = import_demo(db)
    diag_svc.diagnose_all(db, prof.id)
    analytics.recovery(db, prof, regenerate=True)
    return profile_out(prof)


@router.post("/api/import/json")
async def import_json_route(file: UploadFile = File(...), db: Session = Depends(get_db)) -> ProfileOut:
    raw = await file.read(settings.max_json_import_bytes + 1)
    try:
        prof = import_json(db, raw)
    except ImportValidationError as e:
        record_run(db, "json", None, False, None, errors=[str(e)]); db.commit()
        raise err(422, "invalid_import", str(e))
    except ValidationError as e:
        record_run(db, "json", None, False, None, errors=["schema validation failed"]); db.commit()
        raise err(422, "invalid_import", "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5]))
    diag_svc.diagnose_all(db, prof.id)
    analytics.recovery(db, prof, regenerate=True)
    return profile_out(prof)


@router.post("/api/import/codeforces")
def import_codeforces(req: CodeforcesImportRequest, db: Session = Depends(get_db)) -> ProfileOut:
    try:
        payload, coverage = fetch_profile(req.handle, min(req.max_submissions, settings.max_submissions),
                                          min(req.max_contests, settings.max_contests))
    except CodeforcesError as e:
        record_run(db, "codeforces", req.handle, False, None, errors=[f"{e.kind}: {e}"]); db.commit()
        status = {"not_found": 404, "rate_limited": 429}.get(e.kind, 502)
        raise err(status, f"codeforces_{e.kind}", f"{e} — no data was imported. You can retry, or explicitly load the demo instead.")
    prof = load_payload(db, payload, "live", {"source": "Codeforces official API", **coverage})
    record_run(db, "codeforces", req.handle, True, prof.id, coverage, coverage.get("errors"))
    db.commit()
    analytics.recovery(db, prof, regenerate=True)
    return profile_out(prof)


# ---------------- profile views ----------------

@router.get("/api/profiles/{pid}/overview")
def get_overview(pid: int, db: Session = Depends(get_db)) -> dict:
    p = get_profile(db, pid)
    return {"profile": profile_out(p).model_dump(), **analytics.overview(db, p)}


@router.get("/api/profiles/{pid}/submissions")
def get_submissions(pid: int, q: str | None = Query(None, max_length=64), verdict: str | None = None,
                    category: str | None = None, subtype: str | None = None, status: str | None = None,
                    problem_id: int | None = None, has_source: bool | None = None,
                    db: Session = Depends(get_db)) -> dict:
    get_profile(db, pid)
    rows = analytics.load(db, pid)
    out = []
    for s in reversed(rows):
        d = s.diagnosis
        if verdict and s.verdict != verdict:
            continue
        if category and (not d or d.category != category):
            continue
        if subtype and (not d or d.subtype != subtype):
            continue
        if status and (not d or d.status != status):
            continue
        if problem_id and s.problem_id != problem_id:
            continue
        if has_source is not None and bool(s.source) != has_source:
            continue
        if q and q.lower() not in f"{s.external_id} {s.problem.key} {s.problem.name}".lower():
            continue
        out.append(submission_row(s))
    return {"items": out, "total": len(out)}


@router.get("/api/submissions/{sid}")
def get_submission_detail(sid: int, db: Session = Depends(get_db)) -> dict:
    s = get_submission(db, sid)
    row = submission_row(s)
    row.update(source=s.source, source_origin=s.source_origin,
               problem_context={"statement": s.problem.statement, "constraints": s.problem.constraints,
                                "comparison": s.problem.comparison, "synthetic": s.problem.synthetic},
               diagnosis_full=diagnosis_out(s, s.diagnosis).model_dump() if s.diagnosis else None,
               profile_id=s.profile_id)
    return row


@router.post("/api/submissions/{sid}/source")
def attach_source(sid: int, req: SourceAttachRequest, db: Session = Depends(get_db)) -> dict:
    if settings.public_mode:
        raise err(403, "disabled_in_public_mode", "Private source import is disabled on public deployments.")
    s = get_submission(db, sid)
    s.source, s.source_origin = req.source, "user_paste"
    if req.statement is not None:
        s.problem.statement = req.statement
    if req.constraints is not None:
        s.problem.constraints = req.constraints
    if req.comparison is not None:
        s.problem.comparison = req.comparison
    s.diagnosis = None  # stale diagnosis is removed; re-run diagnose
    db.commit()
    return {"ok": True, "submission_id": s.id, "source_sha256": sha256(req.source)}


@router.post("/api/submissions/{sid}/diagnose")
def run_diagnosis(sid: int, req: DiagnoseRequest | None = None, db: Session = Depends(get_db)) -> DiagnosisOut:
    req = req or DiagnoseRequest()
    if req.use_llm and settings.public_mode:
        raise err(403, "disabled_in_public_mode", "LLM analysis is disabled on public deployments.")
    s = get_submission(db, sid)
    d = diag_svc.diagnose(db, s, use_llm=req.use_llm, allow_third_party=req.allow_third_party)
    db.commit()
    s = get_submission(db, sid)
    return diagnosis_out(s, s.diagnosis)


@router.get("/api/submissions/{sid}/diagnosis")
def get_diagnosis(sid: int, db: Session = Depends(get_db)) -> DiagnosisOut:
    s = get_submission(db, sid)
    if not s.diagnosis:
        raise err(404, "not_diagnosed", "Run POST /api/submissions/{id}/diagnose first.")
    return diagnosis_out(s, s.diagnosis)


@router.post("/api/submissions/{sid}/receipt")
async def import_receipt(sid: int, file: UploadFile = File(...), db: Session = Depends(get_db)) -> DiagnosisOut:
    """Local-only: import a receipt produced by runner/run.py. Validated against the stored source hash."""
    if settings.public_mode:
        raise err(403, "disabled_in_public_mode")
    s = get_submission(db, sid)
    raw = await file.read(500_001)
    try:
        r = json.loads(raw)
        assert r.get("schema") == "skill-issue-receipt/v1" and r.get("executed") is True
        assert isinstance(r.get("tests"), list) and 0 < len(r["tests"]) <= 8
        for t in r["tests"]:
            assert t["role"] in {"counterexample", "regression"} and isinstance(t["input"], str)
            assert t["status"] in {"reproduced", "not_reproduced", "passed", "failed", "error"}
        assert {"category", "subtype", "line"} <= set(r["claim"])
    except (ValueError, AssertionError, KeyError, TypeError):
        raise err(422, "invalid_receipt", "Not a valid skill-issue-receipt/v1 file.")
    if not s.source or hashlib.sha256(s.source.encode()).hexdigest() != r.get("source_sha256"):
        raise err(409, "receipt_source_mismatch", "The receipt was produced for different source code.")
    db.add(ReceiptRecord(profile_id=s.profile_id, submission_external_id=s.external_id, source_sha256=r["source_sha256"],
                         payload=r, origin="local_runner_import"))
    db.flush()
    diag_svc.diagnose(db, s)
    db.commit()
    s = get_submission(db, sid)
    return diagnosis_out(s, s.diagnosis)


@router.get("/api/profiles/{pid}/contests")
def get_contests(pid: int, db: Session = Depends(get_db)) -> list[dict]:
    get_profile(db, pid)
    rows = db.scalars(select(Contest).where(Contest.profile_id == pid).order_by(Contest.start_ts.desc())).all()
    return [analytics.contest_out(c) for c in rows]


@router.get("/api/contests/{cid}/autopsy")
def get_autopsy(cid: int, profile_id: int = Query(...), db: Session = Depends(get_db)) -> dict:
    c = db.get(Contest, cid)
    if not c or c.profile_id != profile_id:  # profile scoping: never serve another profile's contest
        raise err(404, "contest_not_found")
    if c.phase != "FINISHED":
        raise err(409, "contest_not_completed", "Only completed contests can be analysed.")
    return analytics.autopsy(db, profile_id, c)


@router.get("/api/profiles/{pid}/mistake-dna")
def get_dna(pid: int, db: Session = Depends(get_db)) -> dict:
    get_profile(db, pid)
    return analytics.mistake_dna(db, pid)


@router.get("/api/profiles/{pid}/recovery")
def get_recovery(pid: int, regenerate: bool = False, db: Session = Depends(get_db)) -> dict:
    return analytics.recovery(db, get_profile(db, pid), regenerate=regenerate)


@router.get("/api/profiles/{pid}/report")
def get_report(pid: int, format: str = Query("md", pattern="^(md|json)$"), db: Session = Depends(get_db)):
    p = get_profile(db, pid)
    if format == "json":
        return {"profile": profile_out(p).model_dump(), "overview": analytics.overview(db, p),
                "mistake_dna": analytics.mistake_dna(db, p.id), "recovery": analytics.recovery(db, p)}
    md = analytics.report_markdown(db, p)
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="skill-issue-{p.handle}.md"'})
