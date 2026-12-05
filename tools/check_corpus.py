#!/usr/bin/env python3
"""Compile-check a corpus of .py files with `zen --check` and report how many compile.

    tools/check_corpus.py [--zen PATH] [--list] [dirs or files...]

Default corpus: the packs of kinetix2d-games and the example scripts of the animator, next to this
repository. Nothing is run and nothing is written: zen only compiles, and a file zen rejects is
compiled by CPython with the compile() builtin, in memory (py_compile would write __pycache__ into
the corpus). A file CPython compiles and zen does not is a failure; one that neither compiles is
counted apart. Exit status: 1 if there is a failure, a crash or a timeout.
"""
import argparse, os, resource, subprocess, sys, warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = [os.path.join(ROOT, "..", "kinetix2d-games", "packs"),
          os.path.join(ROOT, "..", "iGUI-projects", "animator", "examples", "scripts")]
MEM_LIMIT = 1024 * 1024 * 1024


def limit_memory():
    resource.setrlimit(resource.RLIMIT_AS, (MEM_LIMIT, MEM_LIMIT))


def find(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
            continue
        found = []
        for d, dirs, names in os.walk(p):
            dirs.sort()
            found += [os.path.join(d, n) for n in names if n.endswith(".py")]
        files += sorted(found)
        if not found:
            print(f"no .py files under {p}", file=sys.stderr)
    return files


def cpython_compiles(path):
    try:
        with open(path, "rb") as f:
            source = f.read()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(source, path, "exec", dont_inherit=True)
        return True
    except (SyntaxError, ValueError):
        return False


def zen_check(zen, path):
    """(status, message): status is ok, fail, crash or timeout."""
    try:
        p = subprocess.run([zen, "--check", path], capture_output=True, text=True, errors="replace",
                           timeout=30, preexec_fn=limit_memory)
    except subprocess.TimeoutExpired:
        return "timeout", "timeout"
    if p.returncode == 0:
        return "ok", ""
    text = (p.stderr or "") + (p.stdout or "")
    first = next((l.strip() for l in text.splitlines() if "rror" in l), text.strip()[:200])
    return ("crash" if p.returncode < 0 else "fail"), first


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zen", default=os.path.join(ROOT, "build_release", "bin", "zen"))
    ap.add_argument("--list", action="store_true", help="print every file that does not compile")
    ap.add_argument("paths", nargs="*")
    a = ap.parse_args()
    if not os.access(a.zen, os.X_OK):
        sys.exit(f"no zen binary at {a.zen}")
    paths = a.paths or CORPUS
    files = find(paths)
    if not files:
        sys.exit("empty corpus")
    count = {"ok": 0, "fail": 0, "neither": 0, "crash": 0, "timeout": 0}
    bad = []
    for f in files:
        status, message = zen_check(a.zen, f)
        if status == "fail" and not cpython_compiles(f):
            status = "neither"
        count[status] += 1
        if status != "ok":
            bad.append((status, os.path.relpath(f, os.path.join(ROOT, "..")), message))
    if a.list:
        for status, f, message in bad:
            print(f"{status:8} {f}: {message}")
    else:
        for status, f, message in bad:
            if status in ("crash", "timeout"):
                print(f"{status:8} {f}: {message}")
    print(f"files {len(files)}   compile {count['ok']}   fail (CPython compiles it) {count['fail']}   "
          f"neither compiles {count['neither']}   crash {count['crash']}   timeout {count['timeout']}")
    return 1 if count["fail"] or count["crash"] or count["timeout"] else 0


if __name__ == "__main__":
    sys.exit(main())
