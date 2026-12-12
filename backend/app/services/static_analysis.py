"""Deterministic C++ pattern checks.

Every rule produces a *candidate*. A candidate is only *elevated* (eligible to become a
"suspected" diagnosis) when the surrounding code and, where needed, the problem constraints
support it. Nothing here ever produces "verified"; only executed evidence can do that.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CATEGORIES = ("integer_overflow", "boundary", "incorrect_assumption", "implementation",
              "complexity", "algorithmic_logic", "unknown")
SUBTYPES = {
    "integer_overflow": ("multiplication_before_widening", "accumulator_too_narrow"),
    "boundary": ("exclusive_upper_bound", "binary_search_bound", "inclusive_range", "off_by_one_other"),
    "incorrect_assumption": ("unsorted_input_assumed", "distinct_values_assumed", "other"),
    "implementation": ("out_of_bounds_access", "uninitialized_variable", "other"),
    "complexity": ("quadratic_on_large_input", "other"),
    "algorithmic_logic": ("wrong_greedy", "missing_case", "other"),
    "unknown": ("missing_source", "no_supported_candidate", "unclassified"),
}
PRIORITY = {"integer_overflow": 0, "boundary": 1, "implementation": 2, "complexity": 3,
            "incorrect_assumption": 4, "algorithmic_logic": 5, "unknown": 9}


@dataclass
class Candidate:
    category: str
    subtype: str
    line_start: int
    line_end: int
    rationale: str
    concepts: list[str]
    suggested_fix: str
    elevated: bool
    elevation_reason: str
    rule: str
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("category", "subtype", "line_start", "line_end", "rationale",
                                              "concepts", "suggested_fix", "elevated", "elevation_reason", "rule")}


# ---------- helpers ----------

def strip_comments(code: str) -> list[str]:
    """Blank out // and /* */ comments and string literals, preserving line numbers."""
    out, i, n = [], 0, len(code)
    buf = []
    state = None
    while i < n:
        c = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if state is None:
            if c == "/" and nxt == "/":
                state = "line"; i += 2; buf.append("  "); continue
            if c == "/" and nxt == "*":
                state = "block"; i += 2; buf.append("  "); continue
            if c == '"':
                state = "str"; buf.append('"'); i += 1; continue
            buf.append(c)
        elif state == "line":
            if c == "\n":
                state = None; buf.append("\n")
            else:
                buf.append(" ")
        elif state == "block":
            if c == "*" and nxt == "/":
                state = None; buf.append("  "); i += 2; continue
            buf.append("\n" if c == "\n" else " ")
        elif state == "str":
            if c == "\\":
                buf.append("  "); i += 2; continue
            if c == '"':
                state = None; buf.append('"')
            else:
                buf.append("\n" if c == "\n" else " ")
        i += 1
    out = "".join(buf).split("\n")
    return out


_NUM = r"(\d+(?:\.\d+)?)\s*(?:\*\s*10\s*\^\s*(\d+)|e(\d+))?|10\s*\^\s*(\d+)"


def _parse_num(tok: str) -> float | None:
    tok = tok.replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:\*10\^(\d+)|e(\d+))?", tok)
    if m:
        base = float(m.group(1))
        exp = m.group(2) or m.group(3)
        return base * (10 ** int(exp)) if exp else base
    m = re.fullmatch(r"10\^(\d+)", tok)
    if m:
        return float(10 ** int(m.group(1)))
    return None


def constraint_max(constraints: str | None, var: str) -> float | None:
    """Largest upper bound stated for `var` (e.g. 'n <= 2*10^5', '1 <= a, b <= 10^5')."""
    if not constraints:
        return None
    best = None
    for clause in re.split(r"[;\n]", constraints):
        m = re.search(r"([A-Za-z_][\w,\s|_]*)\s*(?:<=|≤|<)\s*([\d\s\*\^\.e]+)\s*$", clause.strip())
        if not m:
            continue
        lhs, rhs = m.group(1), m.group(2)
        names = {t for t in re.findall(r"[A-Za-z_]\w*", lhs)}
        # strip leading "1 <=" style lower bounds
        if var in names or any(nm.startswith(var + "_") for nm in names):
            v = _parse_num(rhs)
            if v is not None:
                best = v if best is None else max(best, v)
    return best


def _int_vars(lines: list[str]) -> set[str]:
    names: set[str] = set()
    for ln in lines:
        for m in re.finditer(r"(?<![\w:])(?:signed\s+)?int\s+([^;(){}]+);", ln):
            if re.match(r"\s*main\b", m.group(1)):
                continue
            for part in m.group(1).split(","):
                nm = re.match(r"\s*([A-Za-z_]\w*)", part)
                if nm:
                    names.add(nm.group(1))
        m = re.search(r"for\s*\(\s*int\s+([A-Za-z_]\w*)", ln)
        if m:
            names.add(m.group(1))
    return names


def _container_sizes(lines: list[str]) -> dict[str, str]:
    sizes: dict[str, str] = {}
    for ln in lines:
        for m in re.finditer(r"vector\s*<[^;]*?>\s+([A-Za-z_]\w*)\s*\(([^,)]+)", ln):
            sizes[m.group(1)] = m.group(2).replace(" ", "")
        for m in re.finditer(r"\b(?:int|long\s+long|ll|char|double|bool)\s+([A-Za-z_]\w*)\s*\[([^\]]+)\]", ln):
            sizes[m.group(1)] = m.group(2).replace(" ", "")
    return sizes


def _loop_body(lines: list[str], header_idx: int) -> tuple[int, int]:
    """Return (start, end) line indices (inclusive) of the for-loop body starting at header_idx."""
    text_after = lines[header_idx]
    paren = 0
    seen_close = False
    j = header_idx
    col = text_after.find("for")
    # find end of the for(...) header
    while j < len(lines):
        ln = lines[j]
        start = col if j == header_idx else 0
        for k in range(start, len(ln)):
            ch = ln[k]
            if ch == "(":
                paren += 1
            elif ch == ")":
                paren -= 1
                if paren == 0:
                    rest = ln[k + 1:].strip()
                    if rest.startswith("{") or (not rest and j + 1 < len(lines) and lines[j + 1].strip().startswith("{")):
                        # braced body: match braces
                        depth = 0
                        for jj in range(j, len(lines)):
                            seg = lines[jj][k + 1:] if jj == j else lines[jj]
                            for ch2 in seg:
                                if ch2 == "{":
                                    depth += 1
                                elif ch2 == "}":
                                    depth -= 1
                                    if depth == 0:
                                        return (j, jj)
                        return (j, len(lines) - 1)
                    if rest:
                        return (j, j)
                    return (j, min(j + 1, len(lines) - 1))
        j += 1
    return (header_idx, header_idx)


FOR_RE = re.compile(r"for\s*\(\s*(?:int|long\s+long|ll|size_t)?\s*([A-Za-z_]\w*)\s*=\s*([^;]+);\s*\1\s*(<=|<)\s*([^;]+);")


# ---------- rules ----------

def rule_overflow(lines, ctx) -> list[Candidate]:
    ints = _int_vars(lines)
    out = []
    for i, ln in enumerate(lines):
        for m in re.finditer(r"(?<![\w\.\)])([A-Za-z_]\w*)\s*\*\s*([A-Za-z_]\w*)(?!\s*\()", ln):
            a, b = m.group(1), m.group(2)
            if a not in ints or b not in ints:
                continue
            before = ln[:m.start()]
            if re.search(r"(1LL|1ll|\(long long\)|\(ll\)|static_cast<long long>)\s*\*?\s*$", before):
                continue
            wide_target = bool(re.search(r"(long\s+long|\bll\b|int64_t|unsigned\s+long\s+long)\s+\w+\s*=", ln)) or "+=" in ln and "long long" in " ".join(lines)
            ma, mb = constraint_max(ctx.get("constraints"), a), constraint_max(ctx.get("constraints"), b)
            exceeds = ma is not None and mb is not None and ma * mb > 2**31 - 1
            elevated = bool(wide_target or exceeds)
            reason = []
            if wide_target:
                reason.append("result is stored in a 64-bit variable, so a wide value was intended")
            if exceeds:
                reason.append(f"constraints allow {a}*{b} up to {ma * mb:.3g} > INT_MAX")
            out.append(Candidate(
                "integer_overflow", "multiplication_before_widening", i + 1, i + 1,
                f"`{a}` and `{b}` are int, so `{a} * {b}` is computed in 32-bit int before any widening.",
                ["arithmetic", "data types"], f"Promote an operand before multiplying, e.g. `1LL * {a} * {b}`.",
                elevated, "; ".join(reason) or "no constraint or wide target supports overflow", "overflow.int_product"))
    return out


def rule_loop_bounds(lines, ctx) -> list[Candidate]:
    sizes = _container_sizes(lines)
    out = []
    for i, ln in enumerate(lines):
        m = FOR_RE.search(ln)
        if not m:
            continue
        var, init, op, bound = m.group(1), m.group(2).strip(), m.group(3), m.group(4).replace(" ", "")
        s, e = _loop_body(lines, i)
        body = "\n".join(lines[s:e + 1])
        idx_access = re.findall(rf"([A-Za-z_]\w*)\s*\[\s*{var}\s*\]", body)
        # exclusive upper bound: for (i = 0; i < n - 1; ...) using a[i] only
        mb = re.fullmatch(r"([A-Za-z_]\w*)-1", bound)
        if init == "0" and op == "<" and mb:
            n = mb.group(1)
            if re.search(rf"\[\s*{var}\s*\+\s*1\s*\]|\[\s*{var}\s*-\s*1\s*\]", body):
                continue  # pairwise processing legitimately stops one early
            sized = [c for c in idx_access if sizes.get(c) == n]
            out.append(Candidate(
                "boundary", "exclusive_upper_bound", i + 1, i + 1,
                f"The loop stops at `{var} < {n} - 1`, so index {n}-1 (the last element) is never visited, "
                f"and the body only uses `[{var}]`, not a neighbour.",
                ["loop bounds", "arrays"], f"Iterate while `{var} < {n}`.",
                bool(sized), (f"`{sorted(set(sized))[0]}` has size {n}" if len(set(sized)) == 1 else f"containers {', '.join(sorted(set(sized)))} have size {n}") if sized else "container size unknown",
                "boundary.exclusive_upper"))
        # out of bounds: for (i = 1; i <= n; ...) writing/reading a[i] where a has size n
        if op == "<=" and init in {"1", "0"}:
            hits = [c for c in idx_access if sizes.get(c) == bound]
            if hits:
                out.append(Candidate(
                    "implementation", "out_of_bounds_access", i + 1, e + 1,
                    f"`{hits[0]}` has size {bound}, but the loop reaches `{var} == {bound}` and accesses `{hits[0]}[{bound}]`.",
                    ["indexing", "arrays"], f"Size the container {bound} + 1 or index from 0 with `{var} < {bound}`.",
                    True, f"container {hits[0]} declared with size {bound}", "impl.index_le_size"))
    return out


def rule_binary_search(lines, ctx) -> list[Candidate]:
    text = "\n".join(lines)
    out = []
    for wm in re.finditer(r"while\s*\(\s*([A-Za-z_]\w*)\s*<\s*([A-Za-z_]\w*)\s*\)", text):
        lo, hi = wm.group(1), wm.group(2)
        init = re.search(rf"\b{hi}\s*=\s*([A-Za-z_]\w*)\s*-\s*1\b", text)
        halfopen = re.search(rf"\b{hi}\s*=\s*mid\s*;", text)
        if init and halfopen:
            line_no = text[:init.start()].count("\n") + 1
            out.append(Candidate(
                "boundary", "binary_search_bound", line_no, line_no,
                f"The search uses half-open updates (`{hi} = mid`, loop `while ({lo} < {hi})`) but starts with "
                f"`{hi} = {init.group(1)} - 1`, so the answer `{init.group(1)}` (\"every element qualifies\") is unreachable.",
                ["binary search", "invariants"], f"Initialise `{hi} = {init.group(1)}` to keep a half-open range [{lo}, {hi}).",
                True, "closed initialisation combined with half-open update rule", "boundary.binsearch_mixed"))
    return out


def rule_prefix_range(lines, ctx) -> list[Candidate]:
    text = "\n".join(lines)
    out = []
    for i, ln in enumerate(lines):
        for m in re.finditer(r"([A-Za-z_]\w*)\s*\[\s*([A-Za-z_]\w*)\s*\]\s*-\s*\1\s*\[\s*([A-Za-z_]\w*)\s*\]", ln):
            arr, r, l = m.group(1), m.group(2), m.group(3)
            one_indexed = re.search(rf"{arr}\s*\[\s*(\w+)\s*\]\s*=\s*{arr}\s*\[\s*\1\s*-\s*1\s*\]", text)
            if not one_indexed:
                continue
            stmt = (ctx.get("statement") or "").lower()
            inclusive = "inclusive" in stmt
            out.append(Candidate(
                "boundary", "inclusive_range", i + 1, i + 1,
                f"`{arr}` is a 1-indexed prefix sum, so `{arr}[{r}] - {arr}[{l}]` covers ({l}, {r}] and drops element {l}.",
                ["prefix sums", "ranges"], f"Use `{arr}[{r}] - {arr}[{l} - 1]` for an inclusive range.",
                inclusive, "statement says the range is inclusive" if inclusive else "range semantics not supplied",
                "boundary.prefix_exclusive_left"))
    return out


def rule_complexity(lines, ctx) -> list[Candidate]:
    out = []
    for i, ln in enumerate(lines):
        m = FOR_RE.search(ln)
        if not m:
            continue
        bound = m.group(4).replace(" ", "")
        s, e = _loop_body(lines, i)
        if e <= s:
            continue
        for j in range(s + 1, e + 1):
            m2 = FOR_RE.search(lines[j])
            if m2 and m2.group(4).replace(" ", "") == bound and re.fullmatch(r"[A-Za-z_]\w*", bound):
                nmax = constraint_max(ctx.get("constraints"), bound)
                ops = (nmax or 0) ** 2 / 2
                elevated = nmax is not None and ops >= 1e9
                out.append(Candidate(
                    "complexity", "quadratic_on_large_input", i + 1, _loop_body(lines, j)[1] + 1,
                    f"Two nested loops each run up to `{bound}`: about {bound}²/2 iterations"
                    + (f" (~{ops:.2g} for {bound} = {nmax:.3g})." if nmax else "."),
                    ["complexity", "two pointers / sorting"], "Look for an O(n log n) approach (sort + two pointers or binary search).",
                    elevated, f"constraints give {bound} <= {nmax:.3g}" if nmax else "no constraints supplied; a TLE verdict alone is not evidence",
                    "complexity.nested_full_loops"))
                break
    return out


RULES = (rule_overflow, rule_loop_bounds, rule_binary_search, rule_prefix_range, rule_complexity)


def analyze(source: str, *, statement: str | None = None, constraints: str | None = None) -> list[Candidate]:
    lines = strip_comments(source)
    ctx = {"statement": statement, "constraints": constraints}
    cands: list[Candidate] = []
    for rule in RULES:
        cands.extend(rule(lines, ctx))
    # de-duplicate on (category, subtype, line)
    seen, uniq = set(), []
    for c in sorted(cands, key=lambda c: (not c.elevated, PRIORITY[c.category], c.line_start)):
        k = (c.category, c.subtype, c.line_start)
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq
