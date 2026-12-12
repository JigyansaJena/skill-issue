# API contract

Interactive OpenAPI docs: <http://localhost:8000/docs>. Errors are always `{"error": "<code>", "detail": "<message or null>"}`.

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | liveness |
| GET | `/api/meta` | public mode, LLM status (never the key), limits |
| GET | `/api/profiles` · DELETE `/api/profiles/{id}` | list / delete (cascades) |
| POST | `/api/import/codeforces` | `{"handle": "...", "max_submissions": 200, "max_contests": 10}` → 404/429/502 with actionable detail on failure |
| POST | `/api/import/demo` | synthetic fixture + committed receipts |
| POST | `/api/import/json` | multipart `file` in `skill-issue/v1` format (≤ 2 MB). Source stripped in public mode |
| GET | `/api/profiles/{id}/overview` | coverage, rating context, top findings with evidence links, difficulty, phase, practice-vs-contest |
| GET | `/api/profiles/{id}/submissions` | filters: `q, verdict, category, subtype, status, problem_id, has_source` |
| GET | `/api/submissions/{id}` | detail including source and problem context |
| POST | `/api/submissions/{id}/source` | `{"source", "statement"?, "constraints"?, "comparison"?, "i_have_rights": true}`. 403 in public mode |
| POST | `/api/submissions/{id}/diagnose` | `{"use_llm": false, "allow_third_party": false}` |
| GET | `/api/submissions/{id}/diagnosis` | 404 `not_diagnosed` if none |
| POST | `/api/submissions/{id}/receipt` | local-only: multipart runner receipt; 409 if `source_sha256` mismatches |
| GET | `/api/profiles/{id}/contests` | completed + other phases flagged |
| GET | `/api/contests/{id}/autopsy?profile_id=` | profile-scoped (404 otherwise); 409 for non-finished contests |
| GET | `/api/profiles/{id}/mistake-dna` | patterns, subtypes, graph, coverage, rules |
| GET | `/api/profiles/{id}/recovery?regenerate=` | objectives with baseline / follow-up |
| GET | `/api/profiles/{id}/report?format=md\|json` | Markdown report links to `/receipts/{id}` |

## `skill-issue/v1` import format

```json
{
  "format": "skill-issue/v1",
  "profile": {"handle": "my_handle", "rating": 1500},
  "baseline_end_ts": null,
  "contests": [{"id": 1900, "name": "Round", "start_ts": 1700000000, "duration_s": 7200, "phase": "FINISHED", "rated": true,
                "problem_indices": ["A", "B", "C"]}],
  "problems": [{"key": "1900:B", "contest_id": 1900, "index": "B", "name": "…", "rating": 1200, "tags": ["math"],
                "statement": "your own summary", "constraints": "1 <= n <= 2*10^5", "comparison": "whitespace"}],
  "submissions": [{"id": "123456", "problem_key": "1900:B", "contest_id": 1900, "created_ts": 1700000900,
                   "participant_type": "CONTESTANT", "verdict": "WRONG_ANSWER", "language": "GNU C++17", "source": "…"}]
}
```

## Real sample responses (captured from the demo)

`GET /api/submissions/11/diagnosis` (abridged evidence fields):

```json
{
 "submission_external_id": "demo-1101",
 "category": "integer_overflow", "subtype": "multiplication_before_widening",
 "lines": {"start": 7, "end": 7},
 "rationale": "`a` and `b` are int, so `a * b` is computed in 32-bit int before any widening. Elevated because result is stored in a 64-bit variable, so a wide value was intended; constraints allow a*b up to 1e+10 > INT_MAX.",
 "status": "verified", "reproduction_status": "reproduced", "evidence_source": "static+receipt", "context_coverage": "full",
 "evidence": [
  {"kind": "counterexample", "test_input": "100000 100000\n", "expected": "10000000000\n", "actual": "1410065408\n", "status": "reproduced", "executed": true},
  {"kind": "regression", "test_input": "2 3\n", "expected": "6\n", "actual": "6\n", "status": "passed", "executed": true},
  {"kind": "fix_check", "status": "passed", "executed": true},
  {"kind": "sanitizer", "test_input": "100000 100000\n", "status": "finding", "executed": true}
 ],
 "limitations": [
  "Verified means a failing case was reproduced and the diagnosed line was localised; it does not prove this was the only bug.",
  "Signed overflow is undefined behaviour: the wrong value observed is one possible outcome, not a guarantee.",
  "Evidence shown is a stored receipt from the local runner, not a live rerun."
 ]
}
```

`GET /api/contests/{id}/autopsy?profile_id=1` for Synthetic Round 1 (one lane shown):

```json
{
 "solve_order": ["A", "B", "C", "D"], "problem_switches": 4,
 "phase_counts": {"early": {"judged": 7, "failed": 4}, "middle": {"judged": 0, "failed": 0}, "late": {"judged": 3, "failed": 2}},
 "insights": [
  "2 failed judged submissions on B before acceptance across a 17-minute observed attempt span (demo-1002, demo-1003).",
  "E remained unsolved after 1 judged submission."
 ],
 "lanes": [{"index": "B", "name": "Window Total", "rating": 1000, "state": "solved", "failed_before_ac": 2, "judged": 3,
            "first_ac_rel_s": 2280, "attempt_span_s": 1020}]
}
```

Validation error example: `POST /api/import/codeforces {"handle": "x y"}` → `422 {"error": "validation_error", "detail": "handle: String should match pattern '^[A-Za-z0-9_.\\-]{3,24}$'"}`.
