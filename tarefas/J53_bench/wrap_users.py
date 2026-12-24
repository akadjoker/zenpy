#!/usr/bin/env python3
# J53: which programs under the given folders behave differently with a checked-overflow binary.
# Each .py runs in its own folder under the base binary and under the other one (no display, 2 GB cap, nice 19,
# TIMEOUT s), and a line is printed when the exit status or stdout differ, or the other one says OverflowError.
# usage: wrap_users.py BASE_BIN OTHER_BIN TIMEOUT dir_or_file ...
import os, resource, subprocess, sys
base, other, tmo = sys.argv[1], sys.argv[2], sys.argv[3]
env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE")}
env["SDL_VIDEODRIVER"] = "dummy"
def limits():
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    os.nice(19)
def run(b, f):
    r = subprocess.run(["timeout", tmo, os.path.abspath(b), os.path.basename(f)], cwd=os.path.dirname(os.path.abspath(f)),
                       capture_output=True, stdin=subprocess.DEVNULL, env=env, preexec_fn=limits)
    return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace")
files = []
for a in sys.argv[4:]:
    if os.path.isfile(a):
        files.append(a)
    for d, _, fs in os.walk(a):
        files += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".py")]
n = 0
for f in sorted(files):
    rb, ob, eb = run(base, f)
    ro, oo, eo = run(other, f)
    n += 1
    if "OverflowError" in eo and "OverflowError" not in eb:
        line = next((l for l in eo.splitlines() if "OverflowError" in l), "")
        print("OVERFLOW  %s  rc %d->%d  %s" % (f, rb, ro, line.strip()))
    elif rb != ro or (ob != oo and rb != 124):
        print("DIFF      %s  rc %d->%d" % (f, rb, ro))
    sys.stdout.flush()
print("checked %d programs" % n)
