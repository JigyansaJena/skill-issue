# Architecture

## Repository layout

```
frontend/        React + TS + Vite UI, typed API client (src/lib/api.ts), browser smoke test (e2e/)
backend/app/     FastAPI app
  api/routes.py  HTTP layer only: validation, scoping, error mapping
  services/
    codeforces.py   official API client: throttle (>=2 s), retries + backoff, cache, pagination + dedup, mapping
    importer.py     skill-issue/v1 payload validation and profile-scoped persistence (live / JSON / demo)
    static_analysis.py  deterministic C++ rules -> candidates (+ elevation with code/constraint support)
    diagnosis.py    primary cause selection, receipt matching, evidence status rules, limitations
    llm.py          optional Groq adapter: consent-gated, prompt-injection-aware, strict JSON validation
    analytics.py    contexts, attempts, autopsy, difficulty bins, phase comparison, DNA, recovery, report
  models.py      SQLAlchemy models (all profile-scoped)
  schemas.py     Pydantic request/response + import format
backend/tests/   pytest
runner/          local-only isolated runner: run.py (CLI), entry.sh (fixed in-container script), Dockerfile, tests
demo_data/       original synthetic problems, C++ fixtures, generated profile, executed receipts
scripts/         setup/dev (sh + ps1), demo generator, receipt regeneration, offline runner image, secret scan
```

## Data flow

1. **Import** → `ImportPayload` (`skill-issue/v1`). Codeforces responses are mapped into the same format, so live, JSON and demo
   share one validated path. Importing the same handle and origin replaces the profile (idempotent).
2. **Diagnose** every submission with source: rules produce candidates, then the elevated one with the highest priority becomes the
   primary cause. A stored receipt whose `source_sha256` matches the submission's source is attached as evidence, and status rules
   decide `verified` vs `suspected`.
3. **Analytics** run on demand from stored rows. The frontend never recomputes metrics.

## Data model

`Profile(handle, origin, scope)` 1─* `Contest`, `Problem`, `Submission`, `Objective`, `ReceiptRecord`; `Submission` 1─1 `Diagnosis` 1─* `Evidence`;
`ImportRun` logs every import attempt with completeness and errors.
Problem key = `contestId:index`. Unknown rating and tags stay `NULL` / empty, never guessed.

## Evidence pipeline (Receipts)

```
seeded problem folder (wrong.cpp, fixed.cpp, reference.cpp, tests.json, meta.json)
   └─ runner/run.py ──docker run (locked down)──> compile + run reference, wrong, fixed (+ UBSan build)
        └─ receipt JSON {tests[input, expected(reference), actual, status, fixed_matches], sanitizer, source_sha256, runner meta}
             └─ backend: matched by source hash → Evidence rows → verified only if
                  counterexample reproduced AND claim (category, subtype, line) matches the diagnosis AND (fix passes all OR sanitizer at line)
```

Expected output always comes from an independent reference solution executed in the same runner, never from an LLM.
Signed overflow is UB, so the observed wrong value (`1410065408`) is reported as observed, not promised.

## Why these choices

- SQLite + synchronous bounded requests: zero setup for judges. A live import makes about 15 calls, which takes about 30 s at the API's rate limit.
- Static rules first, LLM optional: deterministic, testable, and works offline. The LLM only fills gaps as `suspected`.
- The runner sits outside the web server: the API has no path to code execution, which removes the largest attack surface.
