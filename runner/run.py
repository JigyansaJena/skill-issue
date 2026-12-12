#!/usr/bin/env python3
"""skill.issue local-only receipt runner.

Operator-invoked CLI. It is NOT imported by the web server and the API never touches the
Docker socket. It compiles and runs C++ inside a locked-down container and writes a receipt
JSON that the backend can import after schema validation.

Docker is one defence layer, not a production-grade sandbox guarantee.
If Docker is unavailable the runner refuses to run; it never falls back to host execution.

Example:
  python runner/run.py --job demo_data/problems/window_total --out demo_data/receipts/demo-1003.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_IMAGE = "skill-issue-runner:local"
MAX_SOURCE_BYTES = 64_000
MAX_INPUT_BYTES = 64_000
MAX_TESTS = 8
ALLOWED_STD = {"c++17", "c++20"}
RUNNER_VERSION = "runner-1.0"


class RunnerError(Exception):
    pass


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, text=True, timeout=15)
        return r.returncode == 0 and bool(r.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        return False


def image_available(image: str) -> bool:
    r = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=15)
    return r.returncode == 0


def validate_tests(tests: list) -> list[dict]:
    if not isinstance(tests, list) or not tests:
        raise RunnerError("tests must be a non-empty list")
    if len(tests) > MAX_TESTS:
        raise RunnerError(f"at most {MAX_TESTS} tests per job")
    clean = []
    for i, t in enumerate(tests):
        if not isinstance(t, dict) or not isinstance(t.get("input"), str):
            raise RunnerError(f"test {i}: 'input' string required")
        if len(t["input"].encode()) > MAX_INPUT_BYTES:
            raise RunnerError(f"test {i}: input exceeds {MAX_INPUT_BYTES} bytes")
        role = t.get("role", "counterexample")
        if role not in {"counterexample", "regression"}:
            raise RunnerError(f"test {i}: unknown role")
        clean.append({"input": t["input"], "role": role, "note": str(t.get("note", ""))[:200]})
    return clean


def validate_source(code: str) -> str:
    if not isinstance(code, str) or not code.strip():
        raise RunnerError("empty source")
    if len(code.encode()) > MAX_SOURCE_BYTES:
        raise RunnerError(f"source exceeds {MAX_SOURCE_BYTES} bytes")
    return code


def docker_cmd(image: str, job_dir: Path, out_dir: Path, std: str, sanitize: bool,
               time_limit: int, n_tests: int, name: str) -> list[str]:
    """Fixed argument list. No shell, no user strings."""
    if std not in ALLOWED_STD or not (1 <= time_limit <= 10) or not (1 <= n_tests <= MAX_TESTS):
        raise RunnerError("invalid limits")
    return [
        "docker", "run", "--rm", "--name", name,
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,exec,nosuid,size=64m,mode=1777",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", "64",
        "--memory", "512m", "--memory-swap", "512m",
        "--cpus", "1",
        "--ulimit", "fsize=67108864:67108864",
        "--user", "65534:65534",
        "-v", f"{job_dir}:/job:ro",
        "-v", f"{out_dir}:/out:rw",
        image, "/opt/runner/entry.sh", std, "1" if sanitize else "0", str(time_limit), str(n_tests),
    ]


def run_job(code: str, inputs: list[str], *, image: str, std: str = "c++17", sanitize: bool = False,
            time_limit: int = 2, wall_timeout: int = 120) -> dict:
    code = validate_source(code)
    root = Path(tempfile.mkdtemp(prefix=f"si-{uuid.uuid4().hex[:8]}-"))
    job_dir, out_dir = root / "job", root / "out"
    job_dir.mkdir(); out_dir.mkdir()
    out_dir.chmod(0o777)  # container runs as nobody
    name = f"si-run-{uuid.uuid4().hex[:12]}"
    try:
        (job_dir / "main.cpp").write_text(code, encoding="utf-8")
        for i, inp in enumerate(inputs):
            (job_dir / f"in_{i}.txt").write_text(inp, encoding="utf-8")
        for p in job_dir.iterdir():
            p.chmod(0o644)
        job_dir.chmod(0o755)
        cmd = docker_cmd(image, job_dir, out_dir, std, sanitize, time_limit, len(inputs), name)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=wall_timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
            return {"status": "error", "detail": "wall-clock timeout; container removed"}
        if (out_dir / "error.txt").exists() or proc.returncode != 0:
            return {"status": "error", "detail": "runner container failed", "docker_rc": proc.returncode}
        compile_rc = int((out_dir / "compile_status.txt").read_text().strip() or "1")
        result = {
            "status": "ok" if compile_rc == 0 else "compile_error",
            "compile": {"exit_code": compile_rc, "log": (out_dir / "compile_log.txt").read_text(errors="replace")[:4000],
                        "flags": "sanitize=undefined -O0 -g" if sanitize else "-O2", "std": std},
            "runs": [],
        }
        if compile_rc == 0:
            for i in range(len(inputs)):
                rc = int((out_dir / f"rc_{i}.txt").read_text().strip())
                result["runs"].append({
                    "exit_code": rc,
                    "timed_out": rc in (124, 137),
                    "time_ms": int((out_dir / f"time_{i}.txt").read_text().strip()),
                    "stdout": (out_dir / f"out_{i}.txt").read_text(errors="replace"),
                    "stderr": (out_dir / f"err_{i}.txt").read_text(errors="replace")[:4000],
                })
        return result
    finally:
        shutil.rmtree(root, ignore_errors=True)


def normalize(s: str, mode: str) -> str:
    if mode == "exact":
        return s
    return " ".join(s.split())  # whitespace-normalized token comparison


def build_receipt(job: Path, image: str) -> dict:
    meta = json.loads((job / "meta.json").read_text())
    tests = validate_tests(json.loads((job / "tests.json").read_text()))
    comparison = meta.get("comparison", "whitespace")
    if comparison not in {"exact", "whitespace"}:
        raise RunnerError("only exact/whitespace comparison problems can be auto-compared")
    wrong = (job / "wrong.cpp").read_text()
    reference = (job / "reference.cpp").read_text()
    fixed = (job / "fixed.cpp").read_text() if (job / "fixed.cpp").exists() else None
    inputs = [t["input"] for t in tests]
    std = meta.get("std", "c++17")

    ref = run_job(reference, inputs, image=image, std=std)
    if ref["status"] != "ok" or any(r["exit_code"] != 0 for r in ref["runs"]):
        raise RunnerError("trusted reference failed; refusing to produce receipt")
    wrong_run = run_job(wrong, inputs, image=image, std=std)
    fixed_run = run_job(fixed, inputs, image=image, std=std) if fixed else None
    san_run = run_job(wrong, inputs[:1], image=image, std=std, sanitize=True) if meta.get("sanitize") else None

    entries = []
    for i, t in enumerate(tests):
        expected = ref["runs"][i]["stdout"]
        w = wrong_run["runs"][i] if wrong_run["status"] == "ok" else None
        if w is None:
            status = "error"
        elif w["timed_out"]:
            status = "reproduced" if t["role"] == "counterexample" else "error"
        else:
            same = normalize(w["stdout"], comparison) == normalize(expected, comparison)
            status = ("not_reproduced" if same else "reproduced") if t["role"] == "counterexample" else ("passed" if same else "failed")
        entry = {"role": t["role"], "note": t["note"], "input": t["input"], "expected": expected,
                 "actual": w["stdout"] if w else None, "exit_code": w["exit_code"] if w else None,
                 "time_ms": w["time_ms"] if w else None, "status": status}
        if fixed_run and fixed_run["status"] == "ok":
            f = fixed_run["runs"][i]
            entry["fixed_actual"] = f["stdout"]
            entry["fixed_matches"] = normalize(f["stdout"], comparison) == normalize(expected, comparison)
        entries.append(entry)

    sanitizer = None
    if san_run is not None:
        stderr = san_run["runs"][0]["stderr"] if san_run.get("runs") else ""
        finding = "runtime error:" in stderr
        sanitizer = {"build": "g++ -O0 -g -fsanitize=undefined -fno-sanitize-recover=undefined",
                     "finding": finding, "report": stderr[:2000],
                     "exit_code": san_run["runs"][0]["exit_code"] if san_run.get("runs") else None}

    return {
        "schema": "skill-issue-receipt/v1",
        "submission_id": meta["submission_id"],
        "problem_key": meta["problem_key"],
        "claim": meta["claim"],
        "source_sha256": hashlib.sha256(wrong.encode("utf-8")).hexdigest(),
        "comparison": comparison,
        "reference": "independent trusted reference solution executed in the same runner (reference.cpp)",
        "fix_description": meta.get("fix_description"),
        "tests": entries,
        "sanitizer": sanitizer,
        "fix_compiled": bool(fixed_run and fixed_run["status"] == "ok"),
        "executed": True,
        "runner": {"version": RUNNER_VERSION, "image": image, "network": "none", "user": "65534:65534",
                   "limits": {"time_s": 2, "memory": "512m", "pids": 64, "tmpfs": "64m"},
                   "executed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="skill.issue local receipt runner (local use only)")
    ap.add_argument("--job", required=True, type=Path, help="folder with meta.json, tests.json, wrong.cpp, reference.cpp[, fixed.cpp]")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--image", default=DEFAULT_IMAGE)
    args = ap.parse_args(argv)
    if not docker_available():
        print("Docker is not available: refusing to run (no host fallback).", file=sys.stderr)
        return 3
    if not image_available(args.image):
        print(f"Runner image {args.image!r} not found. Build it: docker build -t {DEFAULT_IMAGE} runner/", file=sys.stderr)
        return 3
    try:
        receipt = build_receipt(args.job, args.image)
    except (RunnerError, json.JSONDecodeError, KeyError, OSError) as e:
        print(f"runner error: {e}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
