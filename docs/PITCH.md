# Pitch (60 seconds)

**Problem.** Competitive programmers get verdicts, ratings and ranks. When they keep failing, everyone says "skill issue",
but nobody says *which* skill. A Wrong Answer doesn't tell you it was the same off-by-one as last week.

**Solution.** skill.issue imports your Codeforces history and the C++ you attach, then:
- diagnoses the root cause on the exact line, with a **receipt**: a reproduced counterexample from an isolated runner, expected output
  from an independent reference, and a one-line fix that passes;
- autopsies each contest: timeline, retries, solve order and a difficulty-matched early-vs-late comparison with sample-size rules;
- sequences your **Skill Issue DNA**: the same mistake across *distinct problems*, not inflated by retries;
- sets a measurable recovery target and tracks it against a stored baseline.

**Why trust it.** Three evidence labels, no invented probabilities, no 0–100 weakness scores. An LLM can only ever suggest
"suspected". Every number has a denominator and every claim links back to code.

**Demo.** Try the synthetic demo offline in 5 seconds; live metadata import for any handle.
