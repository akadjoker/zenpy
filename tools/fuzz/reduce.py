#!/usr/bin/env python3
"""Shrink a program while zenpy keeps disagreeing with CPython in the same way.

usage: reduce.py PROG.py [-o OUT.py] [--mode release|bytecode|stress] [--line]
Statements and members are deleted, compound statements replaced by their bodies and expressions by smaller ones, as long
as CPython still runs the program the same way and the kind of difference stays. CPython runs once per step.
"""
import argparse
import ast
import copy
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import difftool as D

STMT_LISTS = ("body", "orelse", "finalbody", "handlers")


class Reducer:
    def __init__(self, src, mode, with_line):
        self.mode = mode
        self.with_line = with_line
        self.dir = tempfile.mkdtemp(prefix="zred", dir=D.TMP)
        self.path = os.path.join(self.dir, "r.py")
        self.cp0 = None
        self.why = None
        self.trials = 0
        self.tree = ast.parse(src)
        self.z0kind = None
        self.cp0, z = self.run(ast.unparse(self.tree))
        self.why = D.compare(self.cp0, z, with_line)
        self.z0kind = z.kind
        self.tag = self.diff_tag(self.cp0, z)
        self.max_trials = int(os.environ.get("REDUCE_MAX", "4000"))
        if not self.why:
            raise SystemExit("no difference to reduce (%s)" % z.brief())

    def run(self, text):
        with open(self.path, "w") as f:
            f.write(text + "\n")
        if self.mode == "bytecode":
            z = D.run_zen_bytecode(self.path, timeout=10)
        elif self.mode == "stress":
            z = D.run_zen(self.path, D.ZEN_STRESS, timeout=60)
        else:
            z = D.run_zen(self.path, timeout=10)
        if self.cp0 is not None and z.kind != self.z0kind:
            return None, None
        cp = D.run_cpython(self.path, 10)
        if self.cp0 is not None and cp.brief() != self.cp0.brief():
            return cp, None
        return cp, z

    def diff_tag(self, cp, z):
        if self.why != "stdout":
            return None
        la, lb = cp.out.split("\n"), z.out.split("\n")
        for i in range(max(len(la), len(lb))):
            x = la[i] if i < len(la) else ""
            y = lb[i] if i < len(lb) else ""
            if x != y:
                return None if "0x" in x + y else (x.split() or [""])[0]
        return None

    def good(self, tree):
        try:
            text = ast.unparse(tree)
            compile(text, "x", "exec")
        except Exception:
            return False
        if self.trials >= self.max_trials:
            return False
        self.trials += 1
        cp, z = self.run(text)
        if z is None or cp is None or cp.brief() != self.cp0.brief():
            return False
        if D.compare(cp, z, self.with_line) != self.why:
            return False
        return self.tag is None or self.diff_tag(cp, z) == self.tag

    def lists(self, tree):
        out = []
        for node in ast.walk(tree):
            for field in STMT_LISTS:
                v = getattr(node, field, None)
                if isinstance(v, list) and v and isinstance(v[0], (ast.stmt, ast.ExceptHandler)):
                    out.append((node, field))
        return out

    def pass_delete(self):
        changed = False
        n_lists = len(self.lists(self.tree))
        li = 0
        while li < n_lists:
            node, field = self.lists(self.tree)[li]
            size = len(getattr(node, field))
            chunk = max(1, size // 2)
            while chunk >= 1:
                i = 0
                while i < len(getattr(self.lists(self.tree)[li][0], field)):
                    cand = copy.deepcopy(self.tree)
                    cn, cf = self.lists(cand)[li]
                    seq = getattr(cn, cf)
                    new = seq[:i] + seq[i + chunk:]
                    if not new:
                        if field == "handlers" or field == "finalbody" or field == "orelse":
                            setattr(cn, cf, [])
                        else:
                            new = [ast.Pass()]
                            setattr(cn, cf, new)
                    else:
                        setattr(cn, cf, new)
                    if (field == "body" and isinstance(cn, ast.Try) and not new and not cn.handlers and not cn.finalbody):
                        i += chunk
                        continue
                    if self.good(cand):
                        self.tree = cand
                        changed = True
                    else:
                        i += chunk
                chunk //= 2
            li += 1
            n_lists = len(self.lists(self.tree))
        return changed

    def pass_inline(self):
        changed = False
        k = 0
        while True:
            nodes = [n for n in ast.walk(self.tree) if isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.With))]
            if k >= len(nodes):
                break
            target = nodes[k]
            done = False
            for field in ("body", "orelse", "finalbody"):
                inner = getattr(target, field, None)
                if not inner:
                    continue
                cand = copy.deepcopy(self.tree)
                ct = [n for n in ast.walk(cand) if isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.With))][k]
                for n in ast.walk(cand):
                    for f in STMT_LISTS:
                        v = getattr(n, f, None)
                        if isinstance(v, list) and any(x is ct for x in v):
                            idx = [j for j, x in enumerate(v) if x is ct][0]
                            v[idx:idx + 1] = copy.deepcopy(getattr(ct, field))
                            break
                    else:
                        continue
                    break
                if self.good(cand):
                    self.tree = cand
                    changed = done = True
                    break
            if not done:
                k += 1
        return changed

    def exprs(self, tree):
        return [n for n in ast.walk(tree) if isinstance(n, ast.expr) and getattr(n, "ctx", None).__class__ not in (ast.Store, ast.Del)]

    def pass_exprs(self):
        changed = False
        k = 0
        while k < len(self.exprs(self.tree)):
            target = self.exprs(self.tree)[k]
            options = [ast.Constant(0), ast.Constant(""), ast.Constant(None)]
            for ch in ast.iter_child_nodes(target):
                if isinstance(ch, ast.expr) and getattr(ch, "ctx", None).__class__ not in (ast.Store, ast.Del):
                    options.append(ch)
            if isinstance(target, ast.Constant) and target.value in (0, "", None):
                k += 1
                continue
            done = False
            for opt in options:
                cand = copy.deepcopy(self.tree)
                ct = self.exprs(cand)[k]
                repl = copy.deepcopy(opt) if opt in options[3:] else opt
                if not self.replace(cand, ct, repl):
                    continue
                if self.good(cand):
                    self.tree = cand
                    changed = done = True
                    break
            if not done:
                k += 1
        return changed

    def replace(self, tree, old, new):
        for n in ast.walk(tree):
            for f, v in ast.iter_fields(n):
                if v is old:
                    setattr(n, f, new)
                    return True
                if isinstance(v, list):
                    for j, x in enumerate(v):
                        if x is old:
                            v[j] = new
                            return True
        return False

    def reduce(self):
        while True:
            c = self.pass_delete()
            c = self.pass_inline() or c
            c = self.pass_exprs() or c
            if not c:
                break
        return ast.unparse(self.tree)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prog")
    ap.add_argument("-o", "--out")
    ap.add_argument("--mode", default="release")
    ap.add_argument("--line", action="store_true")
    a = ap.parse_args()
    r = Reducer(open(a.prog).read(), a.mode, a.line)
    text = r.reduce()
    if a.out:
        with open(a.out, "w") as f:
            f.write(text + "\n")
    else:
        print(text)
    sys.stderr.write("reduced to %d lines in %d runs (%s)\n" % (len(text.split("\n")), r.trials, r.why))


if __name__ == "__main__":
    main()
