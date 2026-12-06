#!/usr/bin/env python3
"""Shrink a program while zenpy keeps disagreeing with CPython in the same way.

usage: reduce.py PROG.py [-o OUT.py] [--mode release|bytecode|stress] [--line]
Works on the text of the program, so f-strings stay as written: statements are deleted (or replaced by `pass`) and
single-line expressions replaced by a literal, as long as CPython still runs the program the same way and the kind of
difference stays. REDUCE_MAX bounds the number of runs (default 4000).
"""
import argparse
import ast
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import difftool as D


class Reducer:
    def __init__(self, src, mode, with_line):
        self.mode = mode
        self.with_line = with_line
        self.dir = tempfile.mkdtemp(prefix="zred", dir=D.TMP)
        self.path = os.path.join(self.dir, "r.py")
        self.trials = 0
        self.max_trials = int(os.environ.get("REDUCE_MAX", "4000"))
        self.lines = src.rstrip("\n").split("\n")
        self.cp0 = None
        self.z0kind = None
        self.tag = None
        self.why = None
        cp, z = self.run(self.lines)
        self.why = D.compare(cp, z, with_line)
        if not self.why:
            raise SystemExit("no difference to reduce (%s)" % z.brief())
        self.cp0, self.z0kind = cp, z.kind
        self.tag = self.diff_tag(cp, z)

    def run(self, lines):
        with open(self.path, "w") as f:
            f.write("\n".join(lines) + "\n")
        if self.mode == "bytecode":
            z = D.run_zen_bytecode(self.path, timeout=10)
        elif self.mode == "stress":
            z = D.run_zen(self.path, D.ZEN_STRESS, timeout=60)
        else:
            z = D.run_zen(self.path, timeout=10)
        if self.cp0 is not None and z.kind != self.z0kind:
            return None, None
        return D.run_cpython(self.path, 10), z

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

    def good(self, lines):
        text = "\n".join(lines) + "\n"
        try:
            compile(text, "x", "exec")
        except Exception:
            return False
        if self.trials >= self.max_trials:
            return False
        self.trials += 1
        cp, z = self.run(lines)
        if cp is None or cp.brief() != self.cp0.brief():
            return False
        if D.compare(cp, z, self.with_line) != self.why:
            return False
        return self.tag is None or self.diff_tag(cp, z) == self.tag

    def statements(self):
        tree = ast.parse("\n".join(self.lines) + "\n")
        out = []
        for n in ast.walk(tree):
            for f in ("body", "orelse", "finalbody"):
                seq = getattr(n, f, None)
                if isinstance(seq, list) and seq and isinstance(seq[0], ast.stmt):
                    out.append(seq)
            if isinstance(n, ast.Try):
                out.extend([[h] for h in n.handlers])
        return out

    def without(self, first, last, keep_pass):
        lines = self.lines[:first - 1] + self.lines[last:]
        if keep_pass:
            indent = len(self.lines[first - 1]) - len(self.lines[first - 1].lstrip())
            lines.insert(first - 1, " " * indent + "pass")
        return lines

    def pass_delete(self):
        changed = False
        again = True
        while again:
            again = False
            seqs = sorted(self.statements(), key=lambda s: -len(s))
            for seq in seqs:
                chunk = max(1, len(seq) // 2)
                while chunk >= 1:
                    i = 0
                    while i < len(seq):
                        part = seq[i:i + chunk]
                        first = part[0].lineno if not isinstance(part[0], ast.ExceptHandler) else part[0].lineno
                        if getattr(part[0], "decorator_list", None):
                            first = min(d.lineno for d in part[0].decorator_list)
                        last = part[-1].end_lineno
                        done = False
                        for keep_pass in (False, True):
                            cand = self.without(first, last, keep_pass)
                            if self.good(cand):
                                self.lines = cand
                                changed = again = done = True
                                break
                        if done:
                            break
                        i += chunk
                    if again:
                        break
                    chunk //= 2
                if again:
                    break
        return changed

    def pass_exprs(self):
        changed = False
        k = 0
        while True:
            tree = ast.parse("\n".join(self.lines) + "\n")
            nodes = []
            parents = {}
            for n in ast.walk(tree):
                for c in ast.iter_child_nodes(n):
                    parents[c] = n

            def in_fstring(n):
                while n in parents:
                    n = parents[n]
                    if isinstance(n, ast.JoinedStr):
                        return True
                return False

            for n in ast.walk(tree):
                if isinstance(n, ast.expr) and n.lineno == n.end_lineno and not in_fstring(n) and \
                        not isinstance(getattr(n, "ctx", None), (ast.Store, ast.Del)) and \
                        not (isinstance(n, ast.Constant) and n.value in (0, "", None)) and not isinstance(n, ast.JoinedStr):
                    nodes.append(n)
            nodes.sort(key=lambda n: (n.lineno, n.col_offset, -n.end_col_offset))
            if k >= len(nodes):
                break
            n = nodes[k]
            line = self.lines[n.lineno - 1].encode()
            done = False
            for lit in ("0", "''", "None"):
                new = (line[:n.col_offset] + lit.encode() + line[n.end_col_offset:]).decode()
                cand = self.lines[:n.lineno - 1] + [new] + self.lines[n.lineno:]
                if self.good(cand):
                    self.lines = cand
                    changed = done = True
                    break
            if not done:
                k += 1
        return changed

    def reduce(self):
        while True:
            c = self.pass_delete()
            c = self.pass_exprs() or c
            if not c or self.trials >= self.max_trials:
                break
        return "\n".join(self.lines)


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
    sys.stderr.write("reduced to %d lines in %d runs (%s)\n" % (len(r.lines), r.trials, r.why))


if __name__ == "__main__":
    main()
