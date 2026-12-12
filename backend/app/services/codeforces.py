"""Codeforces official API client (public, anonymous methods only).

Contract: https://codeforces.com/apiHelp and https://codeforces.com/apiHelp/methods
- Responses: {"status": "OK"|"FAILED", "comment"?, "result"?}
- Documented limit: 1 request per 2 seconds; "Call limit exceeded" on breach.
- user.status includeSources only works for your own authorised account, so we never request it.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx

from ..config import settings
from ..schemas import ImportPayload

COMPLETED_PHASES = {"FINISHED"}


class CodeforcesError(Exception):
    def __init__(self, message: str, kind: str = "upstream"):
        super().__init__(message)
        self.kind = kind  # not_found | rate_limited | upstream | network


class CodeforcesClient:
    def __init__(self, base: str | None = None, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
                 min_interval: float | None = None, max_retries: int | None = None, timeout: float | None = None):
        self.base = (base or settings.codeforces_api_base).rstrip("/")
        self.http = httpx.Client(transport=transport, timeout=timeout or settings.cf_timeout_s,
                                 headers={"User-Agent": "skill-issue-hackathon/1.0"})
        self.sleep, self.clock = sleep, clock
        self.min_interval = settings.cf_min_interval_s if min_interval is None else min_interval
        self.max_retries = settings.cf_max_retries if max_retries is None else max_retries
        self._last = -1e9
        self.calls = 0
        self._cache: dict[tuple, tuple[float, Any]] = {}
        self.cache_ttl = 600.0

    def _throttle(self) -> None:
        wait = self._last + self.min_interval - self.clock()
        if wait > 0:
            self.sleep(wait)
        self._last = self.clock()

    def call(self, method: str, **params: Any) -> Any:
        key = (method, tuple(sorted(params.items())))
        hit = self._cache.get(key)
        if hit and self.clock() - hit[0] < self.cache_ttl:
            return hit[1]
        backoff = max(self.min_interval, 1.0)
        last_err: CodeforcesError | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.calls += 1
            try:
                resp = self.http.get(f"{self.base}/{method}", params=params)
            except httpx.HTTPError as e:
                last_err = CodeforcesError(f"network error calling {method}: {type(e).__name__}", "network")
            else:
                body: dict | None
                try:
                    body = resp.json()
                except ValueError:
                    body = None
                if body and body.get("status") == "OK":
                    self._cache[key] = (self.clock(), body.get("result"))
                    return body.get("result")
                comment = (body or {}).get("comment", "") or ""
                if "limit exceeded" in comment.lower() or resp.status_code == 429:
                    last_err = CodeforcesError("Codeforces rate limit reached", "rate_limited")
                elif resp.status_code >= 500 or body is None:
                    last_err = CodeforcesError(f"Codeforces unavailable (HTTP {resp.status_code})", "upstream")
                elif "not found" in comment.lower():
                    raise CodeforcesError(comment[:200], "not_found")
                else:
                    raise CodeforcesError(comment[:200] or f"HTTP {resp.status_code}", "upstream")
            if attempt < self.max_retries:
                self.sleep(backoff)
                backoff *= 2
        assert last_err is not None
        raise last_err

    # --- methods used ---
    def user_info(self, handle: str) -> dict:
        res = self.call("user.info", handles=handle)
        return res[0]

    def user_status(self, handle: str, limit: int, page: int = 100) -> list[dict]:
        out: list[dict] = []
        seen: set[int] = set()
        start = 1
        while len(out) < limit:
            count = min(page, limit - len(out))
            batch = self.call("user.status", handle=handle, **{"from": start, "count": count})
            for s in batch:
                if s["id"] not in seen:  # dedup on submission ID across pages
                    seen.add(s["id"])
                    out.append(s)
            if len(batch) < count:
                break
            start += count
        return out[:limit]

    def user_rating(self, handle: str) -> list[dict]:
        return self.call("user.rating", handle=handle)

    def contest_list(self) -> list[dict]:
        return self.call("contest.list", gym="false")

    def contest_problems(self, contest_id: int) -> tuple[dict, list[dict]]:
        res = self.call("contest.standings", contestId=contest_id, **{"from": 1, "count": 1}, showUnofficial="false")
        return res["contest"], res["problems"]


def to_payload(handle: str, info: dict, subs: list[dict], ratings: list[dict], contests: dict[int, dict],
               problem_sets: dict[int, list[dict]]) -> tuple[dict, dict]:
    """Map Codeforces API objects to the skill-issue/v1 import format. Returns (payload, coverage)."""
    problems: dict[str, dict] = {}

    def add_problem(p: dict) -> str:
        cid = p.get("contestId")
        key = f"{cid if cid is not None else p.get('problemsetName', 'ps')}:{p.get('index', '?')}"
        if key not in problems:
            problems[key] = {"key": key, "contest_id": cid, "index": str(p.get("index", "?"))[:8],
                             "name": str(p.get("name", ""))[:256], "rating": p.get("rating"),
                             "tags": list(p.get("tags", []))[:20], "comparison": "unsupported"}
        return key

    rated_ids = [r["contestId"] for r in ratings]
    used_contests: dict[int, dict] = {}
    for r in ratings:
        c = contests.get(r["contestId"], {})
        used_contests[r["contestId"]] = {
            "id": r["contestId"], "name": str(r.get("contestName", c.get("name", "")))[:256],
            "start_ts": c.get("startTimeSeconds"), "duration_s": c.get("durationSeconds"),
            "phase": c.get("phase", "UNKNOWN"), "rated": True, "rank": r.get("rank"),
            "old_rating": r.get("oldRating"), "new_rating": r.get("newRating"),
            "problem_indices": [p["index"] for p in problem_sets.get(r["contestId"], [])],
        }
    for cid, plist in problem_sets.items():
        for p in plist:
            add_problem(p)
    sub_rows = []
    for s in subs:
        key = add_problem(s["problem"])
        author = s.get("author", {})
        cid = s.get("contestId")
        ptype = author.get("participantType", "UNKNOWN")
        rel = s.get("relativeTimeSeconds")
        if rel is not None and rel >= 2147483647:
            rel = None
        sub_rows.append({"id": str(s["id"]), "problem_key": key,
                         "contest_id": cid if cid in used_contests else None,
                         "created_ts": s["creationTimeSeconds"], "relative_s": rel,
                         "participant_type": ptype, "verdict": s.get("verdict", "TESTING"),
                         "language": str(s.get("programmingLanguage", ""))[:64], "passed_tests": s.get("passedTestCount"),
                         "source": None})
    payload = {"format": "skill-issue/v1", "synthetic": False,
               "profile": {"handle": info.get("handle", handle), "rating": info.get("rating"),
                           "max_rating": info.get("maxRating"), "rank": info.get("rank")},
               "contests": list(used_contests.values()), "problems": list(problems.values()), "submissions": sub_rows}
    coverage = {"rated_contests_total": len(rated_ids), "contests_imported": len(used_contests),
                "contests_with_problem_set": len(problem_sets), "submissions_imported": len(sub_rows)}
    return payload, coverage


def fetch_profile(handle: str, max_submissions: int, max_contests: int, client: CodeforcesClient | None = None) -> tuple[ImportPayload, dict]:
    client = client or CodeforcesClient()
    info = client.user_info(handle)
    subs = client.user_status(handle, limit=max_submissions)
    ratings = client.user_rating(handle)[-max_contests:] if max_contests else []
    contests: dict[int, dict] = {}
    problem_sets: dict[int, list[dict]] = {}
    errors: list[str] = []
    if ratings:
        contests = {c["id"]: c for c in client.contest_list()}
        for r in ratings:
            c = contests.get(r["contestId"])
            if not c or c.get("phase") not in COMPLETED_PHASES:
                continue
            try:
                _, plist = client.contest_problems(r["contestId"])
                problem_sets[r["contestId"]] = plist
            except CodeforcesError as e:
                errors.append(f"contest {r['contestId']} problem set unavailable: {e}")
    payload, coverage = to_payload(handle, info, subs, ratings, contests, problem_sets)
    coverage.update({"api_calls": client.calls, "errors": errors,
                     "limits": {"max_submissions": max_submissions, "max_contests": max_contests},
                     "note": "Rating history covers rated contests only; it is not a complete contest history. "
                             "Source code is not available from the public API."})
    return ImportPayload.model_validate(payload), coverage
