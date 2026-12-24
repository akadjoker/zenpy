#!/usr/bin/env python3
# J59: splits the self cost of a callgrind run (--dump-instr=yes --cache-sim=yes) into the parts of an object's life.
# usage: split.py ZEN SWEEP_START_HEX file.cg ...   SWEEP_START = first address of the sweep inlined in gc_collect
#        ("-" when gc_sweep is a function of its own)
# estimated cycles: Ir*0.35 + L1 misses*10 + L2 misses*30 (Zen 2, L2 simulated as LL). No hardware prefetch is
# simulated: a sequential walk costs less than this says.
import re, subprocess, sys
zen, cut = sys.argv[1], sys.argv[2]
cut = None if cut == "-" else int(cut, 16)
GROUPS = [("alloc", ["arena_alloc_obj", "gc_new_obj", "obj_page_new"]), ("new_instance", ["new_instance("]),
          ("array/str new", ["new_array_inline", "alloc_string_raw", "new_string", "create_string"]),
          ("contents", ["free_obj_contents", "arena_free("]), ("data alloc", ["arena_alloc(", "arena_realloc", "zen_alloc", "zen_realloc", "array_regrow"]),
          ("mark", ["gc_mark_roots", "gc_mark_obj", "gc_mark_value", "gc_mark("]), ("sweep", ["gc_sweep"]),
          ("intern", ["intern_string", "find_interned"]),
          ("execute", ["VM::execute"])]
def group(fn, addr):
    if "gc_collect" in fn:
        return "sweep" if cut and addr >= cut else "mark"
    for g, keys in GROUPS:
        if any(k in fn for k in keys):
            return g
    return "other"
def parse(path):
    names, res, addr, line = {}, {}, 0, 0
    fn, skip, events = "", False, []
    num = lambda s, last: last if s == "*" else last + int(s[1:], 0) if s[0] == "+" else last - int(s[1:], 0) if s[0] == "-" else int(s, 0)
    for l in open(path, errors="replace"):
        c = l[0]
        if c in "0123456789+-*":
            f = l.split()
            addr, line = num(f[0], addr), num(f[1], line)
            if skip:
                skip = False
                continue
            v = [int(x) for x in f[2:]] + [0] * 9
            g = res.setdefault(group(fn, addr), [0] * 9)
            for i in range(9):
                g[i] += v[i]
        elif l.startswith("fn="):
            m = re.match(r"fn=\((\d+)\)(?: (.*))?", l)
            if m.group(2):
                names[m.group(1)] = m.group(2)
            fn = names[m.group(1)]
        elif l.startswith("cfn="):
            m = re.match(r"cfn=\((\d+)\)(?: (.*))?", l)
            if m.group(2):
                names[m.group(1)] = m.group(2)
        elif l.startswith("calls="):
            skip = True
    return res   # Ir Dr Dw I1mr D1mr D1mw ILmr DLmr DLmw
for path in sys.argv[3:]:
    r = parse(path)
    est = {g: v[0] * 0.35 + (v[3] + v[4] + v[5]) * 10 + (v[6] + v[7] + v[8]) * 30 for g, v in r.items()}
    ti, te = sum(v[0] for v in r.values()), sum(est.values())
    print("%s  Ir %d M  D1 miss %.2f M  L2 miss %.2f M  est %.0f Mcyc" % (path.split("/")[-1], ti / 1e6,
          sum(v[4] + v[5] for v in r.values()) / 1e6, sum(v[7] + v[8] for v in r.values()) / 1e6, te / 1e6))
    for g in sorted(r, key=lambda g: -est[g]):
        v = r[g]
        print("   %-14s Ir %8.1f M %5.1f%%   D1m %7.2f M  L2m %7.2f M   est %5.1f%%" % (g, v[0] / 1e6, v[0] * 100 / ti,
              (v[4] + v[5]) / 1e6, (v[7] + v[8]) / 1e6, est[g] * 100 / te))
