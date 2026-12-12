"""Static rules, evidence status rules, LLM validation/fallback, recurrence and recovery."""
import json
from pathlib import Path

import httpx
import pytest

from app.services import llm
from app.services.static_analysis import analyze, constraint_max

ROOT = Path(__file__).resolve().parents[2]


def test_constraint_parser():
    assert constraint_max("1 <= n <= 2*10^5; |a_i| <= 10^9", "n") == 200000
    assert constraint_max("1 <= a, b <= 10^5", "b") == 100000
    assert constraint_max(None, "n") is None


def test_overflow_rule_needs_support():
    src = "int main(){ int a, b; cin >> a >> b; long long x = a * b; }"
    [c] = analyze(src)
    assert c.category == "integer_overflow" and c.elevated
    src2 = "int main(){ int a, b; cin >> a >> b; int x = a * b; }"
    [c2] = analyze(src2)
    assert not c2.elevated  # no wide target and no constraints: candidate only
    [c3] = analyze(src2, constraints="1 <= a, b <= 10^5")
    assert c3.elevated
    assert analyze("int main(){ int a, b; long long x = 1LL * a * b; }") == []


def test_pairwise_loop_is_not_flagged():
    src = "int main(){int n; vector<int> a(n); for (int i = 0; i < n - 1; i++) { if (a[i] > a[i + 1]) {} } }"
    assert analyze(src) == []


def test_nested_loops_without_constraints_not_elevated():
    src = "int main(){int n;\n for (int i = 0; i < n; i++) {\n  for (int j = i + 1; j < n; j++) {\n  }\n }\n}"
    [c] = analyze(src)
    assert c.category == "complexity" and not c.elevated


def test_labelled_evaluation_set():
    """Original faulty/correct fixtures with known labels. Reports the actual confusion counts."""
    data = json.loads((ROOT / "demo_data" / "demo_profile.json").read_text())
    probs = {p["key"]: p for p in data["problems"]}
    labels = {  # problem key + verdict -> expected (category or None)
        ("9001:B", "WRONG_ANSWER"): "boundary", ("9002:C", "WRONG_ANSWER"): "boundary",
        ("9003:C", "WRONG_ANSWER"): "boundary", ("8801:A", "WRONG_ANSWER"): "integer_overflow",
        ("9004:D", "TIME_LIMIT_EXCEEDED"): "complexity", ("9003:B", "RUNTIME_ERROR"): "implementation",
        ("8804:B", "WRONG_ANSWER"): "boundary", ("9002:D", "WRONG_ANSWER"): None,  # logic bug the rules can't see
    }
    tp = fp = fn = tn = 0
    seen = set()
    for s in data["submissions"]:
        if not s["source"] or (s["problem_key"], s["source"]) in seen:
            continue
        seen.add((s["problem_key"], s["source"]))
        p = probs[s["problem_key"]]
        top = next((c.category for c in analyze(s["source"], statement=p["statement"], constraints=p["constraints"]) if c.elevated), None)
        expected = labels.get((s["problem_key"], s["verdict"])) if s["verdict"] != "OK" else None
        if expected and top == expected:
            tp += 1
        elif expected and top != expected:
            fn += 1
        elif not expected and top:
            fp += 1
        else:
            tn += 1
    assert (tp, fp, fn, tn) == (7, 0, 0, 10), (tp, fp, fn, tn)


def test_clean_control_not_flagged(client, demo):
    items = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1001"}).json()["items"]
    d = client.get(f"/api/submissions/{items[0]['id']}/diagnosis").json()
    assert d["status"] == "no_issue_found" and d["category"] == "no_issue"


def test_missing_source_is_insufficient(client, demo):
    item = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1005"}).json()["items"][0]
    d = client.post(f"/api/submissions/{item['id']}/diagnose", json={}).json()
    assert d["status"] == "insufficient_evidence" and d["category"] == "unknown" and d["evidence"] == []


def test_verified_requires_executed_evidence(client, demo):
    rows = client.get(f"/api/profiles/{demo}/submissions").json()["items"]
    for r in rows:
        if not r["diagnosis"]:
            continue
        d = client.get(f"/api/submissions/{r['id']}/diagnosis").json()
        if d["status"] == "verified":
            assert d["reproduction_status"] == "reproduced"
            assert any(e["kind"] == "counterexample" and e["status"] == "reproduced" and e["executed"] for e in d["evidence"])
            assert any((e["kind"] == "fix_check" and e["status"] == "passed") or (e["kind"] == "sanitizer" and e["status"] == "finding")
                       for e in d["evidence"])
        else:
            assert not (d["status"] == "verified")
    # the complexity candidate stays suspected: a TLE alone is not evidence
    tle = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1035"}).json()["items"][0]
    assert tle["diagnosis"]["status"] == "suspected"


def test_overflow_receipt_has_sanitizer_at_line(client, demo):
    r = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1101"}).json()["items"][0]
    d = client.get(f"/api/submissions/{r['id']}/diagnosis").json()
    assert d["status"] == "verified" and d["lines"]["start"] == 7
    san = next(e for e in d["evidence"] if e["kind"] == "sanitizer")
    assert ":7:" in san["detail"] and "signed integer overflow" in san["detail"]
    ce = next(e for e in d["evidence"] if e["kind"] == "counterexample")
    assert ce["expected"].strip() == "10000000000"


def test_llm_rejects_invalid_json_and_lines():
    with pytest.raises(ValueError):
        llm.parse_response("I think it's overflow", 10)
    with pytest.raises(Exception):
        llm.parse_response(json.dumps({"category": "made_up", "subtype": "x_y", "line_start": 1, "line_end": 1, "rationale": "long enough text"}), 10)
    with pytest.raises(ValueError):
        llm.parse_response(json.dumps({"category": "boundary", "subtype": "off_by_one_other", "line_start": 5, "line_end": 50,
                                       "rationale": "long enough text"}), 10)
    ok = llm.parse_response('noise {"category": "boundary", "subtype": "off_by_one_other", "line_start": 2, "line_end": 3, "rationale": "loop skips last"} tail', 10)
    assert ok.category == "boundary"


def test_llm_not_configured_and_consent(client, demo, monkeypatch):
    item = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1016"}).json()["items"][0]
    d = client.post(f"/api/submissions/{item['id']}/diagnose", json={"use_llm": True, "allow_third_party": False}).json()
    assert d["llm_provider_status"] == "consent_not_given" and d["status"] == "insufficient_evidence"
    d = client.post(f"/api/submissions/{item['id']}/diagnose", json={"use_llm": True, "allow_third_party": True}).json()
    assert d["llm_provider_status"] == "not_configured"


def test_llm_invalid_response_falls_back(client, demo, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_model", "configured-model")
    bad = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}))
    res, st = llm.diagnose("int main(){}", "WRONG_ANSWER", None, None, transport=bad)
    assert res is None and st == "invalid_response_rejected"
    good = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(
        {"category": "algorithmic_logic", "subtype": "wrong_greedy", "line_start": 1, "line_end": 1, "rationale": "greedy ignores adjacency"})}}]}))
    res, st = llm.diagnose("int main(){}", "WRONG_ANSWER", None, None, transport=good)
    assert st == "ok" and res.category == "algorithmic_logic"
    # even a valid LLM answer can only ever be "suspected"
    monkeypatch.setattr(llm, "diagnose", lambda *a, **k: (res, "ok"))
    item = client.get(f"/api/profiles/{demo}/submissions", params={"q": "demo-1016"}).json()["items"][0]
    d = client.post(f"/api/submissions/{item['id']}/diagnose", json={"use_llm": True, "allow_third_party": True}).json()
    assert d["status"] == "suspected" and d["evidence_source"] == "llm"


def test_recurrence_counts_distinct_problems(client, demo):
    dna = client.get(f"/api/profiles/{demo}/mistake-dna").json()
    b = next(p for p in dna["patterns"] if p["category"] == "boundary")
    assert b["rank"] == 1 and b["recurring"]
    assert b["distinct_problems"] == 4 and b["verified_problems"] == 3 and b["suspected_problems"] == 1
    assert b["submission_count"] > b["distinct_problems"]  # retries do not inflate occurrences
    assert all("score" not in k for k in b)


def test_recovery_is_coverage_aware(client, demo):
    rec = client.get(f"/api/profiles/{demo}/recovery").json()
    assert rec["status"] == "computed" and 2 <= len(rec["objectives"]) <= 3
    o = rec["objectives"][0]
    assert o["category"] == "boundary" and o["status"] == "improving"
    assert o["baseline"]["verified"] == 3 and o["follow_up"]["analysed_problems"] == 6
    assert o["status"] != "target_met"  # 6 < window of 10


def test_recovery_insufficient_without_source(client):
    from app.services.importer import load_payload
    from app.schemas import ImportPayload
    from app.services import analytics
    db = client.Session()
    p = load_payload(db, ImportPayload.model_validate({"format": "skill-issue/v1", "profile": {"handle": "nosrc"},
                                                      "problems": [{"key": "1:A", "index": "A", "name": "A"}],
                                                      "submissions": [{"id": "x1", "problem_key": "1:A", "created_ts": 5}]}), "import", {})
    db.commit()
    assert analytics.recovery(db, p)["status"] == "insufficient_evidence"
