"""Codeforces client: parsing, failures, rate limit retry, pagination + dedup, payload mapping."""
import httpx
import pytest

from app.services.codeforces import CodeforcesClient, CodeforcesError, fetch_profile


def make_client(handler, **kw):
    sleeps = []
    t = [0.0]

    def sleep(s):
        sleeps.append(s)
        t[0] += s

    c = CodeforcesClient(base="https://cf.test/api", transport=httpx.MockTransport(handler), sleep=sleep,
                         clock=lambda: t[0], min_interval=kw.pop("min_interval", 2.0), max_retries=kw.pop("max_retries", 2))
    return c, sleeps


def ok(result):
    return httpx.Response(200, json={"status": "OK", "result": result})


def test_success_parsing():
    c, _ = make_client(lambda r: ok([{"handle": "tourist", "rating": 3000}]))
    assert c.user_info("tourist")["rating"] == 3000


def test_failed_not_found_is_not_retried():
    calls = []

    def h(r):
        calls.append(1)
        return httpx.Response(400, json={"status": "FAILED", "comment": "handles: User with handle nobody_x not found"})

    c, _ = make_client(h)
    with pytest.raises(CodeforcesError) as e:
        c.user_info("nobody_x")
    assert e.value.kind == "not_found" and len(calls) == 1


def test_rate_limit_retries_with_backoff_then_succeeds():
    seq = [httpx.Response(200, json={"status": "FAILED", "comment": "Call limit exceeded"}),
           httpx.Response(503, text="busy"), ok([{"handle": "a"}])]
    c, sleeps = make_client(lambda r: seq.pop(0))
    assert c.user_info("a") == {"handle": "a"}
    assert c.calls == 3
    assert any(s >= 2.0 for s in sleeps)  # backoff applied


def test_rate_limit_exhausted_raises():
    c, _ = make_client(lambda r: httpx.Response(429, json={"status": "FAILED", "comment": "Call limit exceeded"}), max_retries=1)
    with pytest.raises(CodeforcesError) as e:
        c.user_info("a")
    assert e.value.kind == "rate_limited"


def test_throttle_respects_min_interval():
    c, sleeps = make_client(lambda r: ok([]))
    c.call("user.rating", handle="a")
    c.call("user.rating", handle="b")
    assert sleeps and abs(sleeps[0] - 2.0) < 1e-9


def test_network_error_kind():
    def h(r):
        raise httpx.ConnectError("down")
    c, _ = make_client(h, max_retries=0)
    with pytest.raises(CodeforcesError) as e:
        c.user_rating("a")
    assert e.value.kind == "network"


def test_pagination_and_dedup():
    pages = {1: [{"id": i} for i in range(1, 4)], 4: [{"id": 3}, {"id": 4}, {"id": 5}], 7: [{"id": 6}]}

    def h(r):
        return ok(pages[int(r.url.params["from"])])

    c, _ = make_client(h, min_interval=0)
    got = c.user_status("a", limit=10, page=3)
    assert [s["id"] for s in got] == [1, 2, 3, 4, 5, 6]


def sub(i, cid, idx, ptype, verdict, t, rating=1200, rel=100):
    return {"id": i, "contestId": cid, "creationTimeSeconds": t, "relativeTimeSeconds": rel,
            "problem": {"contestId": cid, "index": idx, "name": f"P{idx}", "tags": ["math"], **({"rating": rating} if rating else {})},
            "author": {"participantType": ptype}, "verdict": verdict, "programmingLanguage": "GNU C++17", "passedTestCount": 3}


def test_fetch_profile_maps_and_limits():
    routes = {
        "user.info": [{"handle": "alice", "rating": 1500, "maxRating": 1600, "rank": "specialist"}],
        "user.status": [sub(10, 100, "A", "CONTESTANT", "OK", 1000), sub(11, 100, "B", "PRACTICE", "WRONG_ANSWER", 9000, rel=2147483647),
                        sub(12, 999, "C", "CONTESTANT", "TESTING", 5000, rating=None)],
        "user.rating": [{"contestId": 100, "contestName": "Round 100", "rank": 5, "oldRating": 1400, "newRating": 1500}],
        "contest.list": [{"id": 100, "name": "Round 100", "phase": "FINISHED", "durationSeconds": 7200, "startTimeSeconds": 900},
                         {"id": 999, "phase": "CODING", "durationSeconds": 7200, "startTimeSeconds": 4000}],
        "contest.standings": {"contest": {"id": 100}, "problems": [{"contestId": 100, "index": i, "name": i, "tags": []} for i in "ABC"]},
    }

    def h(r):
        return ok(routes[r.url.path.rsplit("/", 1)[-1]])

    c, _ = make_client(h, min_interval=0)
    payload, cov = fetch_profile("alice", 50, 10, client=c)
    assert payload.profile.handle == "alice"
    assert cov["contests_imported"] == 1 and cov["contests_with_problem_set"] == 1
    subs = {s.id: s for s in payload.submissions}
    assert subs["11"].relative_s is None  # sentinel removed
    assert subs["12"].contest_id is None  # not a completed rated contest in scope
    probs = {p.key: p for p in payload.problems}
    assert probs["999:C"].rating is None  # unknown rating stays unknown
    assert all(s.source is None for s in payload.submissions)  # public API never gives source


def test_live_import_failure_does_not_fall_back_to_demo(client, monkeypatch):
    from app.api import routes

    def boom(*a, **k):
        raise CodeforcesError("Codeforces unavailable (HTTP 503)", "upstream")

    monkeypatch.setattr(routes, "fetch_profile", boom)
    r = client.post("/api/import/codeforces", json={"handle": "someone"})
    assert r.status_code == 502
    body = r.json()
    assert body["error"] == "codeforces_upstream" and "demo" in body["detail"]
    assert client.get("/api/profiles").json() == []  # nothing silently imported
