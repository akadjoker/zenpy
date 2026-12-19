#!/usr/bin/env python3
"""Run every file of TheAlgorithms/Python under CPython and under zen, diff stdout + exit status.

usage: run.py REPO_DIR ZEN_BIN OUT.tsv [subdir-prefix ...]
One file at a time, nice, memory-capped, 10 s timeout. Result per file:
  SKIP_REF   CPython itself failed/timed out (needs numpy, network, input...): not usable as reference
  SAME       same stdout and same exit class
  DIFF_OUT   both ran, stdout differs
  ZEN_FAIL   CPython ok, zen failed (first error line is kept)
  ZEN_TIMEOUT
"""
import os, subprocess, sys, resource

repo, zen, out = sys.argv[1:4]
prefixes = sys.argv[4:]
env = dict(os.environ, PYTHONPATH=repo, PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")

def limit():
    os.nice(19)
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))

def run(cmd, cwd):
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=10, preexec_fn=limit)
        return p.returncode, p.stdout, p.stderr.decode("utf8", "replace")
    except subprocess.TimeoutExpired:
        return "TIMEOUT", b"", ""

files = []
for d, ds, fs in os.walk(repo):
    ds[:] = sorted(x for x in ds if not x.startswith(".") and x not in ("scripts", "docs"))
    for f in sorted(fs):
        if f.endswith(".py") and f != "__init__.py":
            rel = os.path.relpath(os.path.join(d, f), repo)
            if not prefixes or any(rel.startswith(p) for p in prefixes):
                files.append(rel)

with open(out, "w") as o:
    for rel in files:
        cwd = os.path.dirname(os.path.join(repo, rel))
        name = os.path.basename(rel)
        rc, so, se = run(["python3", name], cwd)
        if rc != 0:
            res, note = "SKIP_REF", se.strip().splitlines()[-1:] or [str(rc)]
        else:
            zc, zo, ze = run([zen, name], cwd)
            if zc == "TIMEOUT": res, note = "ZEN_TIMEOUT", [""]
            elif zc != 0:       res, note = "ZEN_FAIL", (ze.strip().splitlines() or [str(zc)])[:1]
            elif zo != so:      res, note = "DIFF_OUT", [""]
            else:               res, note = "SAME", [""]
        o.write(f"{res}\t{rel}\t{note[0][:200] if note else ''}\n"); o.flush()
