# 90-second demo

Setup: `./scripts/dev.sh` (or `.\scripts\dev.ps1`), open <http://localhost:5173>. No internet, keys or Docker needed.

| Time | Do | Say |
|---|---|---|
| 0:00 | Landing. Let the hero card play. | "A platform gives you WRONG ANSWER. That's all it tells you. We give you the cause, the line and the input that breaks it." |
| 0:10 | Click **Try demo (synthetic)**. Point at the `DEMO (synthetic)` badge. | "Synthetic profile, 54 submissions over 4 contests plus practice. 23 have source attached." |
| 0:20 | Overview → **#1 boundary · recurring**: 4 distinct problems of 13 analysed, 3 verified. | "Not 8 wrong submissions. 4 different problems with the same family of bug." |
| 0:30 | Click **demo-1002 · verified**. | "Input `3 / 1 2 3`. The trusted reference prints 6, this code prints 3. Line 10: `i < n - 1`. A one-line fix passes every test. All of it executed in an isolated, network-less runner." |
| 0:45 | Scroll to the provenance line and limitations. | "Stored receipt, not a live rerun, and verified doesn't mean it was the only bug." |
| 0:50 | **Contest Autopsy** → pick *Synthetic Round 1*. Hover B's markers, then click one. | "Two WAs on B across a 17-minute observed span, then AC. Every marker links to its receipt." |
| 1:00 | Scroll to **Difficulty-matched phase comparison**. | "Only the 1600–1799 bin has 5+ early and 5+ late submissions. Late 5/6 vs early 4/5. That's an association, not a cause." |
| 1:10 | **Skill Issue DNA** → boundary expanded: exclusive upper bound, binary-search bound, inclusive range. Click `demo-1013`. | "Click the pattern and you're back at the actual code evidence for a different problem." |
| 1:20 | **Recovery** → objective 1. | "Baseline 3 verified in 7 analysed problems. Since then: 0 verified, 1 suspected in 6. Improving, not done, because the target needs 10. Export the report: every claim links back to a receipt." |

## Clean control and honesty checks to show if asked

- `demo-1001` (accepted) → **no issue found**: the analyser doesn't flag everything.
- `demo-1016` (greedy logic bug) → **insufficient evidence**: "wrong answer ≠ wrong algorithm".
- `demo-1035` (TLE, nested loops, n ≤ 2·10⁵) → **suspected** only: a TLE alone isn't proof.
- `demo-1101` → overflow **verified** with a real UBSan report pointing at line 7.

## Live Codeforces import (needs internet)

Type a handle on the landing page → **Analyze**. It takes about 30 s because of the documented 1 request / 2 s limit. You'll see
`LIVE METADATA`: verdicts, contests and timing only. Open a failed submission and paste your C++ to diagnose it. If Codeforces
is unreachable you get an explicit error, and the app never switches to demo data on its own.
