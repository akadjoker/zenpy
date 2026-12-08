#!/usr/bin/env python3
"""Crazy programs: every tests/crazy/*.py runs on one zen binary and has to end the way its expectation says.
A crash, a hang or a sanitizer report always fails, whatever the expectation.

    tests/crazy/run.py [--zen PATH] [--zbc] [--timeout S] [--jobs N] [-v] [names...]
    tests/crazy/run.py --record [--force] [names...]   write the missing NAME.out from CPython

The expectation, in the first lines of a case, `# expect: A|B|...` (default `out`), any one of:
    out                          NAME.out: stdout, then `raises X` if it ended with exception X (recorded from CPython,
                                 or written by hand where CPython cannot run the case)
    X                            zen ends with exception X (`raises X` is the same)
    compile-error                zen refuses to compile it, with a message
    any                          any end but a crash, a hang or a sanitizer report
A `# stress-every: N` line sets ZEN_GC_STRESS_EVERY for the GC stress binary (default 1, a collection per allocation).
Run it under the memory limit; every child also gets a 2 GB address space (ASAN: the same as its allocation cap).
"""
import argparse, os, re, resource, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

SELF = os.path.dirname(os.path.abspath(__file__))
HERE = SELF  # the folder of the cases: --dir changes it
ROOT = os.path.abspath(os.path.join(SELF, "..", ".."))
MEM = 768 << 20  # per process, so 4 jobs stay under the 4 GB of the systemd scope
ASAN_RSS_MB = 800  # ASAN cannot take an address-space limit: its own cap, reported as running out of memory
CRASH = ("Sanitizer", ": runtime error: ", "Segmentation fault", "core dumped", "Assertion", "terminate called")


def header(src, key):
    for line in src.splitlines()[:6]:
        m = re.match(r"#\s*%s:\s*(.*)" % key, line)
        if m:
            return m.group(1).strip()
    return None


def zen_class(stderr):
    """The class of the exception zen ended with, 'compile-error', or None."""
    m = re.search(r"\[zen runtime error\] (\w+)(?::|$| )", stderr)
    if m:
        word = m.group(1)
        return word if re.match(r"^[A-Z]\w*(Error|Exception|Iteration|Exit|Interrupt|Warning)$", word) else "unclassified"
    if re.search(r"^\[line \d+\] Error", stderr, re.M) or "compilation failed" in stderr:
        return "compile-error"
    return None


def limits(asan, stack_kb=0):
    def apply():
        if not asan:
            resource.setrlimit(resource.RLIMIT_AS, (MEM, MEM))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if stack_kb:
            resource.setrlimit(resource.RLIMIT_STACK, (stack_kb << 10, stack_kb << 10))
    return apply


def run_zen(args, case, src):
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:quarantine_size_mb=64:allocator_may_return_null=1:max_allocation_size_mb=512:"
               "hard_rss_limit_mb=%d" % ASAN_RSS_MB,
               UBSAN_OPTIONS="print_stacktrace=1")
    every = header(src, "stress-every") or (str(args.stress) if args.stress else None)
    if every:
        env["ZEN_GC_STRESS_EVERY"] = every
    cmd = [args.zen, case]
    tmp = None
    try:
        if args.zbc:
            fd, tmp = tempfile.mkstemp(suffix=".zbc")
            os.close(fd)
            d = subprocess.run([args.zen, "--dump", tmp, case], cwd=HERE, capture_output=True, text=True, errors="replace",
                               timeout=args.timeout, env=env, preexec_fn=limits(args.asan, args.stack))
            if d.returncode != 0:
                return d.returncode, d.stdout, d.stderr
            cmd = [args.zen, tmp]
        p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, errors="replace", timeout=args.timeout,
                           env=env, preexec_fn=limits(args.asan, args.stack))
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return None, "", "timeout"
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def check(args, name):
    case = os.path.join(HERE, name + ".py")
    with open(case, encoding="utf-8", errors="replace") as f:
        src = f.read()
    rc, out, err = run_zen(args, case, src)
    if args.asan:
        # allocator_may_return_null: a refused allocation is a warning, and zen then says MemoryError
        err = "\n".join(l for l in err.split("\n") if "AddressSanitizer failed to allocate" not in l)
    if args.asan and "hard rss limit exhausted" in err:
        rc, err = 1, "[zen runtime error] MemoryError: ASAN rss limit"
    if rc is None:
        return "hang (timeout %ds)" % args.timeout
    if rc < 0 or rc > 1 or any(c in err for c in CRASH):
        return "crash (rc %s): %s" % (rc, err.strip()[-600:])
    got = zen_class(err) if rc != 0 else None
    alts = alternatives(src)
    if "any" in alts or (got and got in alts):
        return None
    if "out" not in alts:
        return "wanted %s, got %s: %s" % ("|".join(alts), got or "no error", err.strip()[-300:])
    ref = os.path.join(HERE, name + ".out")
    if not os.path.exists(ref):
        return "no %s.out (run --record)" % name
    with open(ref, encoding="utf-8", errors="replace") as f:
        want = f.read()
    have = out + ("raises %s\n" % got if got else "")
    if have != want:
        a, b = want.splitlines(), have.splitlines()
        for i in range(max(len(a), len(b))):
            if i >= len(a) or i >= len(b) or a[i] != b[i]:
                return "differs at line %d: wanted %r, zen %r%s" % (
                    i + 1, a[i][:200] if i < len(a) else "<end>", b[i][:200] if i < len(b) else "<end>",
                    ("\n      " + err.strip()[-300:]) if err.strip() else "")
    return None


def alternatives(src):
    expect = header(src, "expect") or "out"
    if expect.startswith("raises "):
        expect = expect[len("raises "):]
    return [a.strip() for a in expect.split("|")]


def record(name, force):
    case = os.path.join(HERE, name + ".py")
    with open(case, encoding="utf-8", errors="replace") as f:
        src = f.read()
    ref = os.path.join(HERE, name + ".out")
    if "out" not in alternatives(src) or (os.path.exists(ref) and not force):
        return None
    try:
        p = subprocess.run([sys.executable, "-I", case], cwd=HERE, capture_output=True, text=True, errors="replace",
                           timeout=120, preexec_fn=limits(False))
    except subprocess.TimeoutExpired:
        return "CPython timed out"
    out = p.stdout
    if p.returncode != 0:
        m = re.findall(r"^(\w+(?:\.\w+)*)(?::|$)", p.stderr, re.M)
        out += "raises %s\n" % (m[-1].split(".")[-1] if m else "?")
    with open(ref, "w", encoding="utf-8") as f:
        f.write(out)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zen", default=os.path.join(ROOT, "build_release", "bin", "zen"))
    ap.add_argument("--zbc", action="store_true", help="dump each case to .zbc and run that")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--dir", default="", help="the cases of this folder (relative to tests/crazy), e.g. generated")
    ap.add_argument("--stack", type=int, default=0, help="C stack of each run in KB, as `ulimit -s` (1024: a Windows main thread)")
    ap.add_argument("--stress", type=int, default=0,
                    help="ZEN_GC_STRESS_EVERY for the cases without their own '# stress-every' (needs the stress build)")
    ap.add_argument("--record", action="store_true", help="write the missing NAME.out from CPython")
    ap.add_argument("--force", action="store_true", help="with --record: write them all again")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    args.zen = os.path.abspath(args.zen)
    global HERE
    if args.dir:
        HERE = os.path.join(SELF, args.dir)
    names = sorted(f[:-3] for f in os.listdir(HERE) if f.endswith(".py") and f != "run.py" and not f.startswith("mod_"))
    if args.names:
        names = [n for n in names if any(k in n for k in args.names)]
    try:
        with open(args.zen, "rb") as f:
            args.asan = b"__asan_init" in f.read()
    except OSError:
        args.asan = False
    fn = (lambda n: record(n, args.force)) if args.record else (lambda n: check(args, n))
    with ThreadPoolExecutor(args.jobs) as ex:
        results = list(ex.map(fn, names))
    bad = 0
    for n, r in zip(names, results):
        if r:
            bad += 1
            print("FAIL %s: %s" % (n, r))
        elif args.verbose:
            print("ok   %s" % n)
    print("crazy: %d cases, %d failed%s" % (len(names), bad, " (.zbc)" if args.zbc else ""))
    sys.exit(1 if bad and not args.record else 0)


if __name__ == "__main__":
    main()
