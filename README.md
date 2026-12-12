# skill.issue

**It's not bad luck. It's a pattern.**
2. Cross-Contest Performance and Mistake Forensics System Problem Statement Develop an intelligent analytical platform that investigates a competitive programmer's historical submissions and completed contest records to identify the underlying reasons behind inconsistent performance and recurring problem-solving failures. Traditional competitive programming platforms report verdicts, ratings and rankings but provide limited insight into the reasoning and implementation patterns responsible for a programmer's performance. The proposed system must combine submission-level analysis with contest-level behavioural analytics to uncover recurring mistakes, identify their relationships with specific concepts, and understand how factors such as problem difficulty, solve order and time pressure influence performance. Rather than treating every wrong submission as an isolated failureammers understand and eliminate their recurring weaknesses., the system must construct a historical mistake profile that explains repeated errors, measures their impact and generates targeted improvement objectives. The central challenge is to transform fragmented submission and contest records into an evidence-backed diagnostic system that helps progr 
Everyone says it's a skill issue. skill.issue tells you *which* skill is the issue.

Competitive programming platforms tell you a verdict, a rating and a rank. They don't tell you that the last three
Wrong Answers were the same off-by-one in three different problems. skill.issue turns historical submissions and
completed contests into **evidence-backed diagnoses**: the root cause, the line, a reproduced counterexample, how the
mistake recurs across distinct problems, how contest timing and difficulty relate to failures, and a measurable recovery target.

![Landing](docs/screenshots/desktop-motion-landing.png)

> Hackathon prototype. Runs locally. Demo data is **original and synthetic**, not a real user's history.

## What makes it different

The innovation is a practical integration, not a claim that nothing like it exists:

1. **Receipts.** Diagnoses carry an explicit evidence status. *Verified* requires an executed counterexample in an isolated
   runner **plus** localisation (a controlled one-line fix passes every test, or a sanitizer flags that exact line).
   An LLM can never mark anything verified.
2. **Contest context.** A per-problem timeline, retries, solve order and a difficulty-matched early-vs-late comparison
   with sample-size rules.
3. **Longitudinal recovery.** Recurring patterns are counted across *distinct problems* (ten retries ≠ ten mistakes),
   and progress is tracked against a stored baseline with coverage requirements.

## Screens

| Overview | Receipt (verified) | Contest Autopsy |
|---|---|---|
| ![](docs/screenshots/desktop-motion-overview.png) | ![](docs/screenshots/desktop-motion-receipt.png) | ![](docs/screenshots/desktop-motion-autopsy.png) |

| Skill Issue DNA | Recovery | Phone (reduced motion) |
|---|---|---|
| ![](docs/screenshots/desktop-motion-dna.png) | ![](docs/screenshots/desktop-motion-recovery.png) | ![](docs/screenshots/phone-reduced-overview.png) |

All screenshots were captured by `frontend/e2e/smoke.mjs` against the running app.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React + TS + Vite<br/>Tailwind · Recharts · GSAP]
  end
  subgraph Backend [FastAPI backend - owns every number]
    API[REST API<br/>Pydantic schemas]
    IMP[Importers<br/>Codeforces · JSON · demo]
    DIAG[Diagnosis engine<br/>static rules + receipt matching]
    LLM[Optional Groq adapter<br/>consent-gated, validated JSON]
    AN[Analytics<br/>autopsy · phase · DNA · recovery]
    DB[(SQLite via SQLAlchemy<br/>profile-scoped rows)]
  end
  CF[(Codeforces official API<br/>public metadata only)]
  subgraph Local [Operator-only, never called by the API]
    RUN[runner/run.py CLI]
    DOCKER[[Docker: no network, read-only,<br/>cap-drop ALL, non-root, limits]]
  end
  UI -->|/api| API
  API --> IMP --> DB
  IMP -->|rate-limited, cached| CF
  API --> DIAG --> DB
  DIAG -.-> LLM
  API --> AN --> DB
  RUN --> DOCKER
  RUN -->|receipt JSON| RCPT[demo_data/receipts]
  RCPT -->|validated import, source-hash matched| DB
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · API contract with real sample bodies: [docs/API.md](docs/API.md) ·
Design plan and the website-skills workflow used: [docs/DESIGN.md](docs/DESIGN.md).

## Quick start

Requirements: **Python 3.11+**, **Node.js 20+**. Docker is optional (only for re-running receipts).

### Linux / macOS

```bash
git clone <your-repo-url> skill-issue && cd skill-issue
./scripts/setup.sh          # venv + backend deps, npm ci, copies .env.example -> .env
./scripts/dev.sh            # API on :8000, UI on :5173
```

### Windows (PowerShell)

```powershell
git clone <your-repo-url> skill-issue; cd skill-issue
.\scripts\setup.ps1
.\scripts\dev.ps1           # opens the API in a new window, UI in this one
```

If script execution is blocked: `Set-ExecutionPolicy -Scope Process Bypass`.

### Manual (any OS)

```bash
python -m venv backend/.venv
# Windows: backend\.venv\Scripts\activate    Linux/macOS: source backend/.venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --port 8000
# second terminal
cd frontend && npm ci && npm run dev
```

Open <http://localhost:5173> and click **Try demo (synthetic)**. API docs: <http://localhost:8000/docs>.

The demo works **without internet, API keys or Docker**.

## Deploy

Public demo on Vercel (API + web as two projects, `PUBLIC_MODE=true`): [docs/DEPLOY_VERCEL.md](docs/DEPLOY_VERCEL.md).

## Demo walkthrough

90-second judge script: [docs/DEMO.md](docs/DEMO.md). Short version: **Try demo → #1 boundary (recurring) → click
`demo-1002` → see input `3 / 1 2 3`, expected `6`, actual `3`, line 10 highlighted, one-line fix passes → Contest Autopsy
timeline → Skill Issue DNA → Recovery target.**

## Data sources and their limits

- **Codeforces official API** (`user.info`, `user.status`, `user.rating`, `contest.list`, `contest.standings`), per
  <https://codeforces.com/apiHelp>. Anonymous, public data only. Default bounds: 200 recent submissions, 10 rated contests.
  Requests are spaced ≥ 2 s apart (documented limit), retried with backoff, cached for 10 minutes and de-duplicated by submission ID.
- **Source code is not available** from the public API (`includeSources` only works for your own authorised account). Attach your
  C++ manually on a receipt, or import a `skill-issue/v1` JSON file. We never ask for your Codeforces password.
- **Rating history is not a complete contest history.** Only rated contests are imported as contests.
- A failed live import shows the error. It **never** silently switches to demo data.
- Imported strings and code are treated as untrusted data: rendered as text, never executed by the server.

## Evidence definitions

| Status | Meaning |
|---|---|
| `verified` | An executed counterexample reproduces the failure **and** localisation supports this exact diagnosis: a controlled one-change fix passes every stored test, or a UBSan finding points at the diagnosed line. |
| `suspected` | Plausible from the code and the supplied constraints (an *elevated* static candidate), or a format-validated LLM answer. Not executed. |
| `insufficient_evidence` | No source, missing context, or no candidate the rules can stand behind. "Wrong answer ≠ wrong algorithm." |
| `no_issue_found` | Accepted code where no rule fired (clean control). |

Reproduction status is separate: `reproduced`, `not_reproduced`, `unavailable`, `invalid_test`, `error`.
Static pattern checks only produce **candidates**: e.g. `int * int` is elevated only if the result is stored in a
64-bit variable or the constraints allow a product above `INT_MAX`; nested loops are elevated only when the constraints make
n²/2 ≥ 10⁹. A TLE verdict alone is never evidence of complexity.

## Metrics and denominators

- **Judged submission**: verdict not in `TESTING, SUBMITTED, COMPILATION_ERROR, SKIPPED, REJECTED, UNKNOWN`.
- **Official contest attempt**: `CONTESTANT`, contest `FINISHED`, timestamp inside `[start, start + duration)`. Upsolving after the
  end is practice. Virtual, out-of-competition, ongoing and uncertain submissions are separated and excluded from timing.
- **Failed before AC**: failed *judged* submissions before the first accepted one in that attempt.
- **Attempt span**: last minus first observed submission. It is not thinking or coding time; one submission gives no span.
- **Phase**: elapsed / duration. Early < 0.5, middle 0.5–0.75, late ≥ 0.75. A difficulty bin is compared only if early and late
  each have **≥ 5** judged submissions; otherwise "insufficient evidence". Association only, never causation.
- **Difficulty bins**: 200-point bins, solved distinct attempts / distinct attempts; unknown ratings grouped separately.
  **Observed** first-attempt acceptance (history may be truncated). Practice vs contest compared only with ≥ 3 attempts in both.
- **Skill Issue DNA**: fingerprints are controlled `category + subtype` labels rolled up by category, counted over **distinct problems**,
  recurring at ≥ 2 problems, ranked by verified then suspected recurrence. Denominator = distinct problems with analysed source.
  No 0–100 weakness scores.
- **Recovery**: baseline vs follow-up windows (demo: fixed date; otherwise median analysed timestamp). Per-100-analysed rates with
  counts. `insufficient_evidence` below 3 follow-up problems; `target_met` only after the full 10-problem window.

## Security notes

- The web server **never compiles or runs submitted code** and has no Docker socket access. There is no execution endpoint.
- `runner/run.py` is an operator-invoked local CLI: fixed argv (no shell), allow-listed tokens only, `--network none`,
  `--read-only`, size-capped tmpfs, `--cap-drop ALL`, `no-new-privileges`, non-root user, pids/memory/CPU/file-size limits,
  bounded compile and run time, 64 KiB output cap, ≤ 8 tests, random per-job dirs cleaned up even on timeout.
  If Docker is unavailable it refuses to run (no host fallback). Docker is one defence layer, not a production sandbox guarantee.
- Imported receipts are schema-validated and must match the stored source's SHA-256.
- `PUBLIC_MODE=true` disables private source import, receipt import and LLM calls. Use it for any shared deployment.
- Request bodies capped at 2.5 MB; JSON import ≤ 2 MB; source ≤ 64 KB. Errors return `{error, detail}` without stack traces or keys.
- Every row is scoped to one profile; contest autopsy requires the owning `profile_id`. Demo and live profiles never mix.
- Optional LLM: backend-only key, explicit per-request consent, input truncated, code wrapped as data, strict JSON validated with
  Pydantic, line numbers checked. Invalid output falls back to deterministic rules. Its output is capped at `suspected`.

## Tests

```bash
backend/.venv/bin/python -m pytest -q backend/tests          # 44 tests: API, analytics, diagnosis, Codeforces client
backend/.venv/bin/python -m pytest -q -rs runner/tests       # 10 tests; 4 need Docker + runner image, skipped with a reason otherwise
cd frontend && npm run typecheck && npm run build
cd frontend && npm run e2e -- http://127.0.0.1:5173          # browser smoke: needs both servers running and Chrome/Chromium
python scripts/secret_scan.py
```

Latest actual results are recorded in [docs/BUILD_STATUS.md](docs/BUILD_STATUS.md).
The labelled evaluation set (`backend/tests/test_diagnosis.py::test_labelled_evaluation_set`) runs the analyser on 17 original
source variants with known labels: **7 TP, 0 FP, 0 FN, 10 TN**. It is tiny and was written by the same team that wrote the rules,
so it demonstrates behaviour, not accuracy.

## Re-running receipts (optional, needs Docker)

```bash
docker build -t skill-issue-runner:local runner/       # pinned gcc:13.3.0 base
./scripts/regenerate_receipts.sh                       # rewrites demo_data/receipts/*.json from real runs
```

No Docker Hub access? On Linux, `scripts/build_offline_runner_image.sh` packs the host g++ toolchain into an equivalent local image.

## Limitations

- Static rules cover a handful of C++ patterns (overflow, loop/range bounds, half-open binary search, out-of-bounds indexing,
  quadratic loops). Everything else is honestly `insufficient_evidence` unless the optional LLM suggests a *suspected* label.
- Receipts exist only for seeded synthetic problems that have a trusted reference solution. Arbitrary imported problems need
  user-supplied valid tests and a trusted reference before anything can be verified. Custom-checker problems are unsupported.
- Live Codeforces import could not be exercised end-to-end in the build sandbox (network blocked); the client is covered by mocked tests.
- Single-user, local-first. No authentication. Do not expose private source on a shared deployment.
- The labelled evaluation set is small and author-written.

## Future scope

Authorised source import for your own account, sanitizer/ASan receipts for indexing bugs, user-supplied tests with a reference
solution in the UI, more rule families (assumptions about sorted/distinct input), and per-topic cohort matching in recovery.

## License

Not chosen yet. The owner should pick one before making the repository public.
