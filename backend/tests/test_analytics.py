"""Deterministic analytics on small hand-built payloads plus the demo fixture."""
import json
from pathlib import Path

from app.models import Contest
from app.services import analytics
from app.services.importer import load_payload
from app.schemas import ImportPayload

START = 1_000_000


def payload(subs, contests=None, problems=None):
    contests = contests or [{"id": 1, "name": "C1", "start_ts": START, "duration_s": 1000, "phase": "FINISHED",
                             "problem_indices": ["A", "B", "C"]}]
    problems = problems or [{"key": "1:A", "contest_id": 1, "index": "A", "name": "A", "rating": 800},
                            {"key": "1:B", "contest_id": 1, "index": "B", "name": "B", "rating": 1200},
                            {"key": "1:C", "contest_id": 1, "index": "C", "name": "C", "rating": None}]
    return ImportPayload.model_validate({"format": "skill-issue/v1", "profile": {"handle": "tester"},
                                         "contests": contests, "problems": problems, "submissions": subs})


def S(i, key, t, verdict="WRONG_ANSWER", ptype="CONTESTANT", contest=1):
    return {"id": f"s{i}", "problem_key": key, "contest_id": contest, "created_ts": START + t,
            "participant_type": ptype, "verdict": verdict}


def setup(client, subs, **kw):
    db = client.Session()
    prof = load_payload(db, payload(subs, **kw), "import", {})
    db.commit()
    return db, prof


def test_context_separation(client):
    db, prof = setup(client, [S(1, "1:A", 10), S(2, "1:A", 2000), S(3, "1:B", 20, ptype="VIRTUAL"),
                              S(4, "1:B", 30, ptype="OUT_OF_COMPETITION"), S(5, "1:B", 40, ptype="PRACTICE", contest=None)])
    ctx = {s.external_id: analytics.context_of(s) for s in analytics.load(db, prof.id)}
    assert ctx == {"s1": "contest", "s2": "practice", "s3": "virtual", "s4": "out_of_competition", "s5": "practice"}


def test_ongoing_contest_excluded(client):
    contests = [{"id": 1, "name": "C1", "start_ts": START, "duration_s": 1000, "phase": "CODING"}]
    db, prof = setup(client, [S(1, "1:A", 10)], contests=contests)
    assert analytics.context_of(analytics.load(db, prof.id)[0]) == "ongoing"


def test_pending_and_compile_errors_excluded_from_retry_count(client):
    db, prof = setup(client, [S(1, "1:A", 10, "TESTING"), S(2, "1:A", 20, "COMPILATION_ERROR"),
                              S(3, "1:A", 30, "WRONG_ANSWER"), S(4, "1:A", 40, "OK"), S(5, "1:A", 50, "WRONG_ANSWER")])
    [a] = analytics.attempts(analytics.load(db, prof.id))
    assert a.failed_before_ac == 1 and a.solved and a.first_attempt_ok is False
    assert len(a.judged) == 3


def test_autopsy_solve_order_span_and_unattempted(client):
    db, prof = setup(client, [S(1, "1:B", 100), S(2, "1:B", 400, "OK"), S(3, "1:A", 200, "OK")])
    c = db.query(Contest).first()
    a = analytics.autopsy(db, prof.id, c)
    lanes = {l["index"]: l for l in a["lanes"]}
    assert a["solve_order"] == ["A", "B"]
    assert lanes["B"]["attempt_span_s"] == 300 and lanes["B"]["failed_before_ac"] == 1
    assert lanes["A"]["attempt_span_s"] is None  # single submission: no informative span
    assert lanes["C"]["state"] == "unattempted"
    assert a["problem_switches"] == 2  # B, A, B observed sequence


def test_unattempted_requires_known_problem_set(client):
    contests = [{"id": 1, "name": "C1", "start_ts": START, "duration_s": 1000, "phase": "FINISHED", "problem_indices": []}]
    db, prof = setup(client, [S(1, "1:A", 10, "OK")], contests=contests)
    a = analytics.autopsy(db, prof.id, db.query(Contest).first())
    assert all(l["state"] != "unattempted" for l in a["lanes"])
    assert any("unknown" in x.lower() for x in a["limitations"])


def test_phase_normalisation_and_sparse_cohorts(client):
    db, prof = setup(client, [S(1, "1:B", 100), S(2, "1:B", 800)])
    pc = analytics.phase_comparison(analytics.load(db, prof.id))
    row = next(r for r in pc["table"] if r["bin"] == "1200-1399")
    assert row["early"]["judged"] == 1 and row["late"]["judged"] == 1
    assert pc["status"] == "insufficient_evidence"


def test_phase_matched_bins(client):
    subs = [S(i, "1:B", 100 + i, "WRONG_ANSWER" if i % 2 else "OK") for i in range(5)] + \
           [S(10 + i, "1:B", 800 + i, "WRONG_ANSWER") for i in range(5)] + [S(30, "1:A", 900)]
    db, prof = setup(client, subs)
    pc = analytics.phase_comparison(analytics.load(db, prof.id))
    assert pc["status"] == "computed" and pc["matched_bins"] == ["1200-1399"]  # 800 bin excluded (sparse)
    assert pc["pooled"]["late"] == {"judged": 5, "failed": 5, "fail_rate": 1.0}
    assert "not show time pressure caused" in pc["summary"]


def test_unknown_difficulty_grouped_separately(client):
    db, prof = setup(client, [S(1, "1:C", 10, "OK")])
    t = analytics.difficulty_table(analytics.attempts(analytics.load(db, prof.id)))
    assert [r["bin"] for r in t] == ["unknown"]


def test_demo_statistics_match_fixture(client, demo):
    data = json.loads((Path(__file__).resolve().parents[2] / "demo_data" / "demo_profile.json").read_text())
    ov = client.get(f"/api/profiles/{demo}/overview").json()
    assert ov["coverage"]["submissions"] == len(data["submissions"])
    assert ov["coverage"]["with_source"] == sum(1 for s in data["submissions"] if s["source"])
    assert ov["coverage"]["excluded_verdicts"] == sum(1 for s in data["submissions"] if s["verdict"] in ("TESTING", "COMPILATION_ERROR"))
