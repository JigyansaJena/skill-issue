"""API contract: scoping, errors, imports, source attach, receipts, report, determinism."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_health_and_meta(client):
    assert client.get("/health").json() == {"status": "ok"}
    m = client.get("/api/meta").json()
    assert m["llm"]["status"] == "not_configured" and "never executes" in m["runner"]


def test_demo_import_is_idempotent_and_deterministic(client):
    a = client.post("/api/import/demo").json()
    dna1 = client.get(f"/api/profiles/{a['id']}/mistake-dna").json()
    b = client.post("/api/import/demo").json()
    dna2 = client.get(f"/api/profiles/{b['id']}/mistake-dna").json()
    assert len(client.get("/api/profiles").json()) == 1  # replaced, not duplicated
    strip = lambda d: [(p["category"], p["distinct_problems"], p["verified_problems"], p["suspected_problems"]) for p in d["patterns"]]
    assert strip(dna1) == strip(dna2)
    assert b["mode_label"] == "DEMO (synthetic)"


def test_profile_scoping(client, demo):
    # second profile via JSON import
    payload = {"format": "skill-issue/v1", "profile": {"handle": "other_user"},
               "contests": [{"id": 1, "name": "X", "start_ts": 0, "duration_s": 100, "phase": "FINISHED"}],
               "problems": [{"key": "1:A", "contest_id": 1, "index": "A", "name": "A"}],
               "submissions": [{"id": "o1", "problem_key": "1:A", "contest_id": 1, "created_ts": 5, "participant_type": "CONTESTANT",
                                "verdict": "OK", "source": "int main(){}"}]}
    r = client.post("/api/import/json", files={"file": ("p.json", json.dumps(payload), "application/json")})
    assert r.status_code == 200, r.text
    other = r.json()["id"]
    demo_contests = client.get(f"/api/profiles/{demo}/contests").json()
    # demo contest must not be readable through the other profile
    assert client.get(f"/api/contests/{demo_contests[0]['id']}/autopsy", params={"profile_id": other}).status_code == 404
    assert client.get(f"/api/contests/{demo_contests[0]['id']}/autopsy", params={"profile_id": demo}).status_code == 200
    other_subs = client.get(f"/api/profiles/{other}/submissions").json()["items"]
    assert [s["external_id"] for s in other_subs] == ["o1"]
    report = client.get(f"/api/profiles/{other}/report").text
    assert "demo-10" not in report  # no leakage of demo code/evidence


def test_json_import_rejects_bad_payloads(client):
    r = client.post("/api/import/json", files={"file": ("p.json", b"{not json", "application/json")})
    assert r.status_code == 422 and r.json()["error"] == "invalid_import"
    bad_ref = {"format": "skill-issue/v1", "profile": {"handle": "abc"}, "problems": [],
               "submissions": [{"id": "1", "problem_key": "9:Z", "created_ts": 1}]}
    r = client.post("/api/import/json", files={"file": ("p.json", json.dumps(bad_ref), "application/json")})
    assert r.status_code == 422 and "unknown problem" in r.json()["detail"]


def test_attach_source_then_diagnose(client, demo):
    item = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1005"}).json()["items"][0]
    r = client.post(f"/api/submissions/{item['id']}/source", json={"source": "int main(){ int a, b; long long c = a * b; }",
                                                                   "constraints": "1 <= a, b <= 10^5", "i_have_rights": True})
    assert r.status_code == 200
    d = client.post(f"/api/submissions/{item['id']}/diagnose", json={}).json()
    assert d["category"] == "integer_overflow" and d["status"] == "suspected" and d["evidence"] == []


def test_attach_source_requires_rights_confirmation(client, demo):
    item = client.get(f"/api/profiles/{demo}/submissions").json()["items"][0]
    r = client.post(f"/api/submissions/{item['id']}/source", json={"source": "x", "i_have_rights": False})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"


def test_receipt_import_validates_hash(client, demo):
    item = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1016"}).json()["items"][0]
    receipt = json.loads((ROOT / "demo_data" / "receipts" / "demo-1003.json").read_text())
    r = client.post(f"/api/submissions/{item['id']}/receipt", files={"file": ("r.json", json.dumps(receipt), "application/json")})
    assert r.status_code == 409  # produced for different source
    r = client.post(f"/api/submissions/{item['id']}/receipt", files={"file": ("r.json", b"{}", "application/json")})
    assert r.status_code == 422


def test_report_links_back_to_evidence(client, demo):
    md = client.get(f"/api/profiles/{demo}/report").text
    assert "/receipts/" in md and "Synthetic demo data" in md and "boundary" in md
    js = client.get(f"/api/profiles/{demo}/report", params={"format": "json"}).json()
    assert js["mistake_dna"]["patterns"][0]["category"] == "boundary"


def test_errors_are_consistent_and_do_not_leak(client):
    r = client.get("/api/profiles/999/overview")
    assert r.status_code == 404 and r.json() == {"error": "profile_not_found", "detail": None}
    r = client.post("/api/import/codeforces", json={"handle": "bad handle!"})
    assert r.status_code == 422 and r.json()["error"] == "validation_error"


def test_public_mode_disables_private_source(client, demo, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "public_mode", True)
    item = client.get(f"/api/profiles/{demo}/submissions").json()["items"][0]
    r = client.post(f"/api/submissions/{item['id']}/source", json={"source": "int main(){}", "i_have_rights": True})
    assert r.status_code == 403 and r.json()["error"] == "disabled_in_public_mode"


def test_end_to_end_judge_flow(client, demo):
    """demo import -> overview -> pattern -> receipt -> autopsy -> recovery -> report."""
    ov = client.get(f"/api/profiles/{demo}/overview").json()
    top = ov["top_findings"][0]
    assert top["category"] == "boundary" and top["recurring"]
    ev = top["evidence"][0]
    d = client.get(f"/api/submissions/{ev['id']}/diagnosis").json()
    ce = next(e for e in d["evidence"] if e["kind"] == "counterexample")
    assert ce["expected"] != ce["actual"] and d["status"] == "verified"
    contest = client.get(f"/api/profiles/{demo}/contests").json()[-1]
    a = client.get(f"/api/contests/{contest['id']}/autopsy", params={"profile_id": demo}).json()
    assert a["solve_order"] and a["insights"]
    assert client.get(f"/api/profiles/{demo}/recovery").json()["objectives"]
    assert client.get(f"/api/profiles/{demo}/report").status_code == 200
