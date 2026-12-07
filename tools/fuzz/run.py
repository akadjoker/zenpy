#!/usr/bin/env python3
"""N generated programs through CPython, zenpy (strict), zenpy through .zbc and the GC stress binary.

usage: run.py [--count N] [--start S] [--jobs J] [--stress-every K] [--kind mix|rand|game] [--keep DIR] [--probe]
A difference, crash, hang or a refusal of a valid program is kept in DIR (default tests/fuzz/found).
"""
import argparse
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import difftool as D
import gen


def one(seed, kind, stress, tmp):
    src = gen.generate(seed, kind)
    path = os.path.join(tmp, "s%d.py" % seed)
    with open(path, "w") as f:
        f.write(src)
    cp = D.run_cpython(path)
    if cp.kind != "ok":
        return seed, src, "genbad", "cpython %s %s" % (cp.brief(), cp.msg[:150])
    variants = [("release", lambda: D.run_zen(path)), ("bytecode", lambda: D.run_zen_bytecode(path))]
    if stress:
        variants.append(("stress", lambda: D.run_zen(path, D.ZEN_STRESS, timeout=120)))
    for name, fn in variants:
        z = fn()
        why = D.compare(cp, z)
        if why:
            return seed, src, name + ":" + why, "%s | %s | zen %s %s" % (D.first_diff(cp.out, z.out), "cpython ok", z.brief(), z.msg[:150])
    return seed, src, None, ""


def probe():
    bad = 0
    for name, (on, snippet) in gen.FEATURES.items():
        path = os.path.join(tempfile.mkdtemp(dir=D.TMP), "p.py")
        with open(path, "w") as f:
            f.write(snippet + "\n")
        cp = D.run_cpython(path)
        z = D.run_zen(path)
        why = D.compare(cp, z) if cp.kind == "ok" else "cpython " + cp.kind
        state = "agrees" if not why else "DIFFERS (%s)" % why
        flag = ""
        if on and why:
            flag, bad = "  <-- on, but zenpy does not agree", bad + 1
        if not on and not why:
            flag = "  (off, but it agrees now)"
        print("%-18s %-4s %s%s" % (name, "on" if on else "off", state, flag))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--stress-every", type=int, default=3)
    ap.add_argument("--kind", default="mix")
    ap.add_argument("--keep", default=os.path.join(D.ROOT, "tests", "fuzz", "found"))
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args()
    if a.probe:
        return 1 if probe() else 0
    os.makedirs(a.keep, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="zfuzz", dir=D.TMP)
    kinds = {}
    found = 0
    seeds = list(range(a.start, a.start + a.count))
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(one, s, a.kind, a.stress_every > 0 and s % a.stress_every == 0, tmp) for s in seeds]
        for fu in futs:
            seed, src, why, note = fu.result()
            if why:
                found += 1
                kinds[why] = kinds.get(why, 0) + 1
                base = os.path.join(a.keep, "%s_%d" % (why.replace(":", "_"), seed))
                with open(base + ".py", "w") as f:
                    f.write(src)
                with open(base + ".txt", "w") as f:
                    f.write("seed %d kind %s\n%s\n" % (seed, why, note))
                print("FOUND %d %s %s" % (seed, why, note[:200]))
    for f in os.listdir(tmp):
        try:
            os.remove(os.path.join(tmp, f))
        except OSError:
            pass
    try:
        os.rmdir(tmp)
    except OSError:
        pass
    print("seeds %d | found %d%s" % (len(seeds), found, "".join(" | %s %d" % kv for kv in sorted(kinds.items()))))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
