#!/usr/bin/env python3
"""Deterministically generate the synthetic demo profile (demo_data/demo_profile.json).

Everything here is ORIGINAL and SYNTHETIC: problems, statements, code and history.
It is not a real Codeforces user's history. Re-running produces byte-identical output.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo_data"
UTC = timezone.utc
DURATION = 7200


def ts(y, m, d, hh=14, mm=35) -> int:
    return int(datetime(y, m, d, hh, mm, tzinfo=UTC).timestamp())


def src(rel: str) -> str:
    return (DEMO / rel).read_text(encoding="utf-8")


CONTESTS = [
    # id, name, start, (old, new, rank)
    (9001, "Synthetic Round 1 (Div. 2)", ts(2026, 9, 6), (1400, 1432, 3120)),
    (9002, "Synthetic Round 2 (Div. 2)", ts(2026, 9, 20), (1432, 1461, 2804)),
    (9003, "Synthetic Round 3 (Div. 2)", ts(2026, 10, 4), (1461, 1452, 4011)),
    (9004, "Synthetic Round 4 (Div. 2)", ts(2026, 11, 1), (1452, 1478, 2950)),
]

# key -> (name, rating, tags, statement, constraints)
P = {
    "9001:A": ("Even Split", 800, ["math"], "Given a weight w, decide whether it can be split into two even positive parts.", "1 <= w <= 100"),
    "9001:B": ("Window Total", 1000, ["implementation"], "Given n integers, print their sum.", "1 <= n <= 10^5; |a_i| <= 10^4"),
    "9001:C": ("Queue Swap", 1300, ["greedy"], None, None),
    "9001:D": ("Grid Echo", 1700, ["dp", "graphs"], None, None),
    "9001:E": ("Prime Lattice", 2100, ["number theory"], None, None),
    "9002:A": ("Coin Pair", 800, ["math"], None, None),
    "9002:B": ("Badge Count", 1100, ["implementation"], None, None),
    "9002:C": ("Lantern Search", 1300, ["binary search", "sortings"],
               "Given a sorted array of n integers and a value x, print how many elements are strictly less than x.",
               "1 <= n <= 2*10^5; |a_i|, |x| <= 10^9; a is sorted non-decreasingly"),
    "9002:D": ("Tower Paint", 1600, ["greedy", "sortings"],
               "Each tower needs ceil(h_i / 2) coats of paint, but two adjacent towers of equal height share coats. Print the minimum total.",
               "1 <= n <= 2*10^5; 1 <= h_i <= 10^9"),
    "9002:E": ("Orbit Merge", 2000, ["dsu"], None, None),
    "9003:A": ("Lamp Rows", 800, ["implementation"], None, None),
    "9003:B": ("Badge Shelf", 1100, ["implementation", "arrays"], "Print the maximum of n integers.", "1 <= n <= 10^5; 0 <= a_i <= 10^9"),
    "9003:C": ("Range Sweep", 1200, ["prefix sums", "implementation"],
               "Given n integers and q queries (l, r), 1-indexed and inclusive, print the sum a_l + ... + a_r for each query.",
               "1 <= n, q <= 2*10^5; 1 <= l <= r <= n; |a_i| <= 10^9"),
    "9003:D": ("Fence Drift", 1600, ["binary search", "greedy"], None, None),
    "9003:E": ("Twin Paths", 1900, ["graphs"], None, None),
    "9004:A": ("Tidy Ticket", 800, ["implementation"], None, None),
    "9004:B": ("Signal Floor", 1300, ["binary search"],
               "Given a sorted array and q queries x, print for each query how many elements are strictly less than x.",
               "1 <= n, q <= 2*10^5; a sorted; |a_i|, |x| <= 10^9"),
    "9004:C": ("Step Costs", 1400, ["dp"], "Climb n steps paying c_i, moving 1 or 2 steps; print the minimum cost to pass the top.", "2 <= n <= 10^5; 0 <= c_i <= 10^4"),
    "9004:D": ("Pair Budget", 1700, ["two pointers", "sortings"],
               "Count pairs i < j with a_i + a_j <= k.", "1 <= n <= 2*10^5; 1 <= a_i, k <= 10^9"),
    "9004:E": ("Spiral Ledger", 2000, ["constructive algorithms"], None, None),
    "8801:A": ("Tile Area", 800, ["math"], "Given the sides a and b of a rectangle, print its area.", "1 <= a, b <= 10^5"),
    "8802:B": ("Ladder Count", 1400, ["binary search", "math"],
               "Print the largest k such that 1 + 2 + ... + k <= n.", "1 <= n <= 10^18"),
    "8803:C": ("Window Peaks", 1200, ["prefix sums"],
               "Given n integers and q inclusive 1-indexed queries (l, r), print each range sum.", "1 <= n, q <= 2*10^5; |a_i| <= 10^9"),
    "8804:B": ("Mirror Days", 1300, ["implementation", "binary search"],
               "Print the maximum value among n daily readings.", "1 <= n <= 10^5; 0 <= d_i <= 10^9"),
    "8805:B": ("Cable Splice", 1200, ["implementation"], None, None),
    "8806:C": ("Hollow Sum", 1400, ["prefix sums", "implementation"], None, None),
    "8807:A": ("Plate Stack", 900, ["implementation"], None, None),
    "8808:B": ("Quiet Lanes", 1300, ["greedy"], None, None),
    "8809:A": ("Marble Count", 1000, ["implementation"], None, None),
    "8810:C": ("Fold Costs", 1500, ["dp"], None, None),
}

W = "problems/window_total/"
L = "problems/lantern_search/"
R = "problems/range_sweep/"
T = "problems/tile_area/"
S = "sources/"

# (id, problem, contest or None, offset seconds from contest start OR absolute ts, participant, verdict, passed, source)
C1, C2, C3, C4 = (c[2] for c in CONTESTS)
EVENTS = [
    ("demo-1001", "9001:A", 9001, 420, "CONTESTANT", "OK", 12, S + "even_split_ac.cpp"),
    ("demo-1002", "9001:B", 9001, 1260, "CONTESTANT", "WRONG_ANSWER", 1, W + "wrong.cpp"),
    ("demo-1003", "9001:B", 9001, 1740, "CONTESTANT", "WRONG_ANSWER", 1, W + "wrong.cpp"),
    ("demo-1004", "9001:B", 9001, 2280, "CONTESTANT", "OK", 20, W + "fixed.cpp"),
    ("demo-1005", "9001:C", 9001, 2950, "CONTESTANT", "WRONG_ANSWER", 4, None),
    ("demo-1006", "9001:C", 9001, 3480, "CONTESTANT", "OK", 30, None),
    ("demo-1007", "9001:D", 9001, 3560, "CONTESTANT", "WRONG_ANSWER", 6, None),
    ("demo-1008", "9001:D", 9001, 5700, "CONTESTANT", "WRONG_ANSWER", 9, None),
    ("demo-1009", "9001:D", 9001, 6400, "CONTESTANT", "OK", 41, None),
    ("demo-1010", "9001:E", 9001, 7010, "CONTESTANT", "WRONG_ANSWER", 2, None),
    ("demo-1011", "9002:A", 9002, 330, "CONTESTANT", "OK", 10, None),
    ("demo-1012", "9002:B", 9002, 980, "CONTESTANT", "OK", 15, None),
    ("demo-1013", "9002:C", 9002, 1850, "CONTESTANT", "WRONG_ANSWER", 3, L + "wrong.cpp"),
    ("demo-1014", "9002:C", 9002, 2420, "CONTESTANT", "WRONG_ANSWER", 3, L + "wrong.cpp"),
    ("demo-1015", "9002:C", 9002, 3150, "CONTESTANT", "OK", 28, L + "fixed.cpp"),
    ("demo-1016", "9002:D", 9002, 3400, "CONTESTANT", "WRONG_ANSWER", 2, S + "tower_paint_wa.cpp"),
    ("demo-1017", "9002:D", 9002, 5900, "CONTESTANT", "WRONG_ANSWER", 2, S + "tower_paint_wa.cpp"),
    ("demo-1018", "9002:D", 9002, 6750, "CONTESTANT", "WRONG_ANSWER", 5, None),
    ("demo-1019", "9002:E", 9002, 7080, "CONTESTANT", "WRONG_ANSWER", 1, None),
    ("demo-1021", "9003:A", 9003, 360, "CONTESTANT", "OK", 11, None),
    ("demo-1022", "9003:B", 9003, 1310, "CONTESTANT", "RUNTIME_ERROR", 0, S + "badge_shelf_re.cpp"),
    ("demo-1023", "9003:B", 9003, 1790, "CONTESTANT", "OK", 18, None),
    ("demo-1024", "9003:C", 9003, 2600, "CONTESTANT", "WRONG_ANSWER", 1, R + "wrong.cpp"),
    ("demo-1025", "9003:C", 9003, 3050, "CONTESTANT", "WRONG_ANSWER", 1, R + "wrong.cpp"),
    ("demo-1026", "9003:C", 9003, 6100, "CONTESTANT", "WRONG_ANSWER", 1, R + "wrong.cpp"),
    ("demo-1027", "9003:D", 9003, 2400, "CONTESTANT", "WRONG_ANSWER", 7, None),
    ("demo-1028", "9003:D", 9003, 3300, "CONTESTANT", "OK", 36, None),
    ("demo-1031", "9004:A", 9004, 280, "CONTESTANT", "OK", 9, None),
    ("demo-1032", "9004:B", 9004, 860, "CONTESTANT", "OK", 25, S + "signal_floor_ac.cpp"),
    ("demo-1033", "9004:C", 9004, 2050, "CONTESTANT", "WRONG_ANSWER", 6, None),
    ("demo-1034", "9004:C", 9004, 2700, "CONTESTANT", "OK", 31, S + "dp_steps_ac.cpp"),
    ("demo-1035", "9004:D", 9004, 3420, "CONTESTANT", "TIME_LIMIT_EXCEEDED", 11, S + "pair_budget_tle.cpp"),
    ("demo-1036", "9004:D", 9004, 5520, "CONTESTANT", "TIME_LIMIT_EXCEEDED", 11, S + "pair_budget_tle.cpp"),
    ("demo-1037", "9004:D", 9004, 6300, "CONTESTANT", "WRONG_ANSWER", 14, None),
    ("demo-1038", "9004:E", 9004, 6950, "CONTESTANT", "WRONG_ANSWER", 3, None),
    # post-contest upsolve of 9003:C counts as PRACTICE
    ("demo-1030", "9003:C", None, C3 + DURATION + 86400, "PRACTICE", "OK", 40, R + "fixed.cpp"),
    # practice, baseline window
    ("demo-1101", "8801:A", None, ts(2026, 9, 10, 18, 0), "PRACTICE", "WRONG_ANSWER", 3, T + "wrong.cpp"),
    ("demo-1102", "8801:A", None, ts(2026, 9, 10, 18, 8), "PRACTICE", "OK", 14, T + "fixed.cpp"),
    ("demo-1103", "8805:B", None, ts(2026, 9, 13, 17, 0), "PRACTICE", "OK", 22, None),
    ("demo-1104", "8806:C", None, ts(2026, 9, 15, 19, 0), "PRACTICE", "WRONG_ANSWER", 5, None),
    ("demo-1105", "8806:C", None, ts(2026, 9, 15, 19, 25), "PRACTICE", "OK", 33, None),
    ("demo-1106", "8807:A", None, ts(2026, 9, 24, 18, 0), "PRACTICE", "OK", 10, None),
    ("demo-1107", "8808:B", None, ts(2026, 9, 27, 18, 0), "PRACTICE", "TESTING", None, None),
    ("demo-1108", "8808:B", None, ts(2026, 9, 27, 18, 5), "PRACTICE", "COMPILATION_ERROR", 0, None),
    ("demo-1109", "8808:B", None, ts(2026, 9, 27, 18, 12), "PRACTICE", "OK", 27, None),
    ("demo-1110", "9001:E", None, ts(2026, 9, 29, 15, 0), "VIRTUAL", "WRONG_ANSWER", 4, None),
    ("demo-1111", "9002:E", None, ts(2026, 10, 1, 15, 0), "OUT_OF_COMPETITION", "WRONG_ANSWER", 2, None),
    # practice, follow-up window
    ("demo-1201", "8802:B", None, ts(2026, 10, 25, 18, 0), "PRACTICE", "OK", 30, S + "ladder_count_ac.cpp"),
    ("demo-1202", "8803:C", None, ts(2026, 10, 27, 18, 0), "PRACTICE", "OK", 25, S + "window_peaks_ac.cpp"),
    ("demo-1203", "8804:B", None, ts(2026, 11, 5, 18, 0), "PRACTICE", "WRONG_ANSWER", 2, S + "mirror_days_wa.cpp"),
    ("demo-1204", "8804:B", None, ts(2026, 11, 5, 18, 9), "PRACTICE", "OK", 20, None),
    ("demo-1205", "8809:A", None, ts(2026, 11, 8, 18, 0), "PRACTICE", "OK", 12, None),
    ("demo-1206", "8810:C", None, ts(2026, 11, 9, 18, 0), "PRACTICE", "WRONG_ANSWER", 8, None),
    ("demo-1207", "8810:C", None, ts(2026, 11, 9, 18, 20), "PRACTICE", "OK", 35, None),
]

BASELINE_END = ts(2026, 10, 20, 0, 0)


def build() -> dict:
    starts = {c[0]: c[2] for c in CONTESTS}
    problems = []
    for key, (name, rating, tags, statement, constraints) in P.items():
        cid, idx = key.split(":")
        problems.append({"key": key, "contest_id": int(cid), "index": idx, "name": name, "rating": rating,
                         "tags": tags, "statement": statement, "constraints": constraints,
                         "comparison": "whitespace" if statement else "unsupported", "synthetic": True})
    subs = []
    seen = set()
    for sid, key, contest, t, ptype, verdict, passed, source in EVENTS:
        assert sid not in seen, sid
        seen.add(sid)
        created = starts[contest] + t if contest else t
        if contest:
            assert 0 <= t < DURATION, sid
        subs.append({"id": sid, "problem_key": key, "contest_id": contest, "created_ts": created,
                     "participant_type": ptype, "verdict": verdict, "language": "GNU C++17",
                     "passed_tests": passed, "source": src(source) if source else None})
    subs.sort(key=lambda s: (s["created_ts"], s["id"]))
    contests = []
    for cid, name, start, (old, new, rank) in CONTESTS:
        contests.append({"id": cid, "name": name, "start_ts": start, "duration_s": DURATION, "phase": "FINISHED",
                         "rated": True, "rank": rank, "old_rating": old, "new_rating": new,
                         "problem_indices": ["A", "B", "C", "D", "E"]})
    return {
        "format": "skill-issue/v1",
        "synthetic": True,
        "notice": "Original synthetic data generated by scripts/generate_demo.py. Not a real user's history.",
        "profile": {"handle": "demo_coder", "rating": 1478, "max_rating": 1478, "rank": "specialist"},
        "baseline_end_ts": BASELINE_END,
        "contests": contests,
        "problems": problems,
        "submissions": subs,
    }


if __name__ == "__main__":
    out = DEMO / "demo_profile.json"
    out.write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(EVENTS)} submissions)")
