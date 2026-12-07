#!/usr/bin/env python3
"""Garbage .zbc: dumps a few programs, then runs zen on each file with one byte flipped (every byte, xor 0xff and
xor 0x01), cut short at every length, and with every 4-byte field set to 0, -1 and 2**31 in turn. Each run has to end
with an error or a normal exit: never a crash, a sanitizer report or a hang.

    tests/crazy/zbc/flip.py [--zen PATH] [--jobs N] [--timeout S] [--max N]
"""
import argparse, os, resource, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CRASH = ("Sanitizer", ": runtime error: ", "Segmentation fault", "core dumped", "Assertion", "terminate called")
PROGRAMS = ["prog_small.py", "prog_class.py"]


def limit():
    resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def variants(data):
    n = len(data)
    for i in range(n):
        for x in (0xff, 0x01):
            b = bytearray(data)
            b[i] ^= x
            yield "flip %d^%02x" % (i, x), bytes(b)
    for i in range(n):
        yield "cut %d" % i, data[:i]
    for i in range(n - 3):
        for v in (0, 0xffffffff, 0x80000000):
            b = bytearray(data)
            b[i:i + 4] = v.to_bytes(4, "little")
            yield "u32 %d=%x" % (i, v), bytes(b)


def run(zen, tmpdir, timeout, item):
    label, blob, k = item
    path = os.path.join(tmpdir, "v%d.zbc" % k)
    with open(path, "wb") as f:
        f.write(blob)
    try:
        p = subprocess.run([zen, path], capture_output=True, text=True, errors="replace", timeout=timeout,
                           preexec_fn=limit, env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0:allocator_may_return_null=1"))
    except subprocess.TimeoutExpired:
        return label, "hang"
    finally:
        os.unlink(path)
    if p.returncode < 0 or p.returncode > 1 or any(c in p.stderr for c in CRASH):
        return label, "crash rc %d: %s" % (p.returncode, p.stderr.strip()[-300:])
    return label, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zen", default=os.path.join(ROOT, "build_release", "bin", "zen"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=10)
    ap.add_argument("--max", type=int, default=0, help="show at most N failures per program")
    args = ap.parse_args()
    zen = os.path.abspath(args.zen)
    bad = total = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        for prog in PROGRAMS:
            zbc = os.path.join(tmpdir, prog + ".zbc")
            d = subprocess.run([zen, "--dump", zbc, os.path.join(HERE, prog)], capture_output=True, text=True)
            if d.returncode != 0:
                print("FAIL dump %s: %s" % (prog, d.stderr.strip()))
                return 1
            data = open(zbc, "rb").read()
            items = [(l, b, k) for k, (l, b) in enumerate(variants(data))]
            with ThreadPoolExecutor(args.jobs) as ex:
                res = list(ex.map(lambda it: run(zen, tmpdir, args.timeout, it), items))
            fails = [(l, r) for l, r in res if r]
            total += len(items)
            bad += len(fails)
            for l, r in fails[:args.max or len(fails)]:
                print("FAIL %s %s: %s" % (prog, l, r))
            print("%s: %d bytes, %d variants, %d failed" % (prog, len(data), len(items), len(fails)))
    print("zbc garbage: %d variants, %d failed" % (total, bad))
    return 1 if bad else 0


sys.exit(main())
