#!/usr/bin/env python3
# J53: instructions and time per program for several zen binaries.
# perf is unusable here (kernel.perf_event_paranoid = 4 after the reboot, no sudo), so the instruction count is
# valgrind cachegrind's "I refs" (user-space instructions retired, exact and repeatable: one run is enough).
# VALGRIND = path to valgrind (VALGRIND_LIB set when it is not installed). Time = min user+sys CPU over RUNS
# native runs, the binaries alternated so load drift hits them alike.
# usage: measure.py RUNS bin1 bin2 ... -- prog1 prog2 ...   (prog relative to the repo root; runs in its folder)
import os, re, resource, subprocess, sys
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
args = sys.argv[1:]
runs = int(args.pop(0))
k = args.index("--")
bins, progs = args[:k], args[k + 1:]
vg = os.environ.get("VALGRIND", "valgrind")
def limits():
    resource.setrlimit(resource.RLIMIT_AS, (4 << 30, 4 << 30))
    os.nice(19)
def insn(b, p):
    r = subprocess.run(["timeout", "600", vg, "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null",
                        os.path.join(root, b), os.path.basename(p)], cwd=os.path.dirname(os.path.join(root, p)),
                       capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, preexec_fn=limits)
    m = re.search(r"I\s+refs:\s+([\d,]+)", r.stderr)
    return int(m.group(1).replace(",", "")) if m else None, r.returncode, r.stdout
def cpu(b, p):
    pr = subprocess.Popen(["timeout", "120", os.path.join(root, b), os.path.basename(p)], cwd=os.path.dirname(os.path.join(root, p)),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, preexec_fn=limits)
    _, st, ru = os.wait4(pr.pid, 0)
    return ru.ru_utime + ru.ru_stime
for p in progs:
    res = {}
    for b in bins:
        res[b] = list(insn(b, p)) + [None]
    for _ in range(runs):
        for b in bins:
            t = cpu(b, p)
            res[b][3] = t if res[b][3] is None else min(res[b][3], t)
    n0, rc0, out0, t0 = res[bins[0]]
    print(p)
    for b in bins:
        n, rc, out, t = res[b]
        d = "" if b == bins[0] or not n or not n0 else " (%+.2f%%)" % ((n - n0) * 100.0 / n0)
        dt = "" if b == bins[0] or not t or not t0 else " (%+.1f%%)" % ((t - t0) * 100.0 / t0)
        same = "" if out == out0 and rc == rc0 else " OUTPUT-DIFFERS rc=%s" % rc
        print("   %-12s insn %14s%-10s  cpu %.3f s%s%s" % (os.path.basename(b), n, d, t or 0, dt, same))
    sys.stdout.flush()
