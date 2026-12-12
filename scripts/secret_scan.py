#!/usr/bin/env python3
"""Conservative secret scan over tracked/staged files. Prints file:line and rule only, never the value."""
import re
import subprocess
import sys

RULES = {
    "groq_key": re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "aws_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "openai_like": re.compile(r"sk-[A-Za-z0-9]{32,}"),
    "assigned_secret": re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"),
}
files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=True).stdout.split()
hits = 0
for f in files:
    if f.endswith((".png", ".jpg", ".lock")) or "node_modules" in f or f.endswith("package-lock.json"):
        continue
    try:
        text = open(f, encoding="utf-8", errors="ignore").read()
    except OSError:
        continue
    for i, line in enumerate(text.splitlines(), 1):
        for name, rx in RULES.items():
            if rx.search(line):
                print(f"{f}:{i}: possible {name}")
                hits += 1
print(f"secret scan: {len(files)} files, {hits} finding(s)")
sys.exit(1 if hits else 0)
