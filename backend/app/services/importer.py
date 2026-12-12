"""Normalise imported data (live API, JSON file, demo) into profile-scoped rows."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Contest, ImportRun, Problem, Profile, ReceiptRecord, Submission
from ..schemas import ImportPayload

MODE_LABELS = {"live": "LIVE METADATA", "import": "USER IMPORT", "demo": "DEMO (synthetic)"}


class ImportValidationError(ValueError):
    pass


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_payload(p: ImportPayload) -> list[str]:
    """Cross-record checks. Returns warnings; raises on hard errors."""
    warnings: list[str] = []
    keys = {pr.key for pr in p.problems}
    contests = {c.id: c for c in p.contests}
    seen = set()
    for s in p.submissions:
        if s.id in seen:
            raise ImportValidationError(f"duplicate submission id {s.id}")
        seen.add(s.id)
        if s.problem_key not in keys:
            raise ImportValidationError(f"submission {s.id} references unknown problem {s.problem_key}")
        if s.contest_id is not None and s.contest_id not in contests:
            raise ImportValidationError(f"submission {s.id} references unknown contest {s.contest_id}")
        if s.participant_type == "CONTESTANT" and s.contest_id is not None:
            c = contests[s.contest_id]
            if c.start_ts is None or c.duration_s is None or not (c.start_ts <= s.created_ts < c.start_ts + c.duration_s):
                warnings.append(f"{s.id}: CONTESTANT timestamp outside contest window; excluded from timing analysis")
    return warnings


def _replace_profile(db: Session, handle: str, origin: str) -> Profile:
    existing = db.scalar(select(Profile).where(Profile.handle == handle, Profile.origin == origin))
    if existing:
        db.delete(existing)
        db.flush()
    prof = Profile(handle=handle, origin=origin)
    db.add(prof)
    db.flush()
    return prof


def load_payload(db: Session, payload: ImportPayload, origin: str, scope: dict) -> Profile:
    warnings = validate_payload(payload)
    prof = _replace_profile(db, payload.profile.handle, origin)
    prof.rating, prof.max_rating, prof.rank = payload.profile.rating, payload.profile.max_rating, payload.profile.rank
    prof.fetched_at = datetime.now(timezone.utc)
    contest_rows: dict[int, Contest] = {}
    for c in payload.contests:
        row = Contest(profile_id=prof.id, external_id=c.id, name=c.name, start_ts=c.start_ts, duration_s=c.duration_s,
                      phase=c.phase, rated=c.rated, rank=c.rank, old_rating=c.old_rating, new_rating=c.new_rating,
                      problem_set_known=bool(c.problem_indices), problem_indices=c.problem_indices)
        db.add(row)
        contest_rows[c.id] = row
    prob_rows: dict[str, Problem] = {}
    for pr in payload.problems:
        url = None
        if not pr.synthetic and pr.contest_id is not None and pr.contest_id < 100000:
            url = f"https://codeforces.com/problemset/problem/{pr.contest_id}/{pr.index}"
        row = Problem(profile_id=prof.id, key=pr.key, contest_external_id=pr.contest_id, index=pr.index, name=pr.name,
                      tags=pr.tags, rating=pr.rating, statement=pr.statement, constraints=pr.constraints,
                      comparison=pr.comparison, synthetic=pr.synthetic, url=url)
        db.add(row)
        prob_rows[pr.key] = row
    db.flush()
    with_source = 0
    for s in payload.submissions:
        contest = contest_rows.get(s.contest_id) if s.contest_id is not None else None
        rel = s.relative_s
        if rel is None and contest is not None and contest.start_ts is not None:
            rel = s.created_ts - contest.start_ts
        if s.source:
            with_source += 1
        db.add(Submission(profile_id=prof.id, external_id=s.id, problem_id=prob_rows[s.problem_key].id,
                          contest_id=contest.id if contest else None, created_ts=s.created_ts, relative_s=rel,
                          participant_type=s.participant_type, verdict=s.verdict or "UNKNOWN", language=s.language,
                          passed_tests=s.passed_tests, source=s.source,
                          source_origin=("demo" if origin == "demo" else "json_import") if s.source else None))
    ts_list = [s.created_ts for s in payload.submissions]
    prof.scope = {
        **scope,
        "submissions": len(payload.submissions),
        "contests": len(payload.contests),
        "with_source": with_source,
        "first_ts": min(ts_list) if ts_list else None,
        "last_ts": max(ts_list) if ts_list else None,
        "baseline_end_ts": payload.baseline_end_ts,
        "synthetic": payload.synthetic,
        "warnings": warnings[:50],
    }
    db.flush()
    return prof


def record_run(db: Session, source: str, handle: str | None, ok: bool, profile_id: int | None,
               completeness: dict | None = None, errors: list[str] | None = None) -> ImportRun:
    run = ImportRun(source=source, handle=handle, ok=ok, profile_id=profile_id, completeness=completeness or {},
                    errors=errors or [], finished_at=datetime.now(timezone.utc))
    db.add(run)
    return run


def import_demo(db: Session) -> Profile:
    data = json.loads((settings.demo_dir / "demo_profile.json").read_text(encoding="utf-8"))
    payload = ImportPayload.model_validate(data)
    prof = load_payload(db, payload, "demo", {"source": "demo_data/demo_profile.json", "notice": data.get("notice")})
    receipts_dir = settings.demo_dir / "receipts"
    for f in sorted(receipts_dir.glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        db.add(ReceiptRecord(profile_id=prof.id, submission_external_id=r["submission_id"],
                             source_sha256=r["source_sha256"], payload=r, origin="committed_fixture"))
    record_run(db, "demo", prof.handle, True, prof.id, {"submissions": prof.scope["submissions"]})
    db.commit()
    return prof


def import_json(db: Session, raw: bytes) -> Profile:
    if len(raw) > settings.max_json_import_bytes:
        raise ImportValidationError(f"file exceeds {settings.max_json_import_bytes} bytes")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ImportValidationError("file is not valid UTF-8 JSON") from e
    payload = ImportPayload.model_validate(data)
    if settings.public_mode:
        for s in payload.submissions:
            s.source = None  # public deployments never persist private source
    prof = load_payload(db, payload, "import", {"source": "user JSON file"})
    record_run(db, "json", prof.handle, True, prof.id, {"submissions": prof.scope["submissions"]})
    db.commit()
    return prof


def profile_mode_label(origin: str) -> str:
    return MODE_LABELS.get(origin, origin.upper())
