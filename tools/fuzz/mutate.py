#!/usr/bin/env python3
"""Break valid generated programs one way at a time; zenpy must fail where CPython fails.

usage: mutate.py [--count N] [--seed S] [--gen G] [--jobs J] [--keep DIR]
A mutant is a generated program with one change at the syntax-tree level (a misspelt name, a missing attribute, a call with
the wrong arguments, str + int, an index out of range, a key that is not there, None.x, ...). CPython runs it; where it raises,
zenpy (strict) has to raise the same exception class on the same line after printing the same output; where it does not, the
outputs have to agree. A mismatch is kept in DIR.
"""
import argparse
import ast
import os
import random
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import difftool as D
import gen

BUILTINS = set(dir(__builtins__)) if not isinstance(__builtins__, dict) else set(__builtins__)


COMPILE_TIME = {"len", "range", "super", "iter", "next"}
BUILTIN_METHODS = set(dir(str)) | set(dir(list)) | set(dir(dict)) | set(dir(set))


def callee_ok(f):
    """Calls zenpy checks at run time: not the intrinsics it compiles away, and not methods of the builtin types."""
    if isinstance(f, ast.Name):
        return f.id not in COMPILE_TIME
    return isinstance(f, ast.Attribute) and f.attr not in BUILTIN_METHODS


def is_load(n):
    return isinstance(getattr(n, "ctx", None), ast.Load)


def sites(tree, kind):
    out = []
    for n in ast.walk(tree):
        if kind == "name_typo" and isinstance(n, ast.Name) and is_load(n) and n.id not in ("chk", "mix", "H", "P"):
            out.append(n)
        elif kind == "attr_typo" and isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and not n.keywords and \
                not (isinstance(n.func.value, ast.Name) and n.func.value.id == "self") and not any(isinstance(a, ast.Call) for x in n.args for a in ast.walk(x)):
            out.append(n.func)
        elif kind == "none_attr" and isinstance(n, ast.Attribute) and is_load(n) and not isinstance(n.value, ast.Constant) and \
                not n.attr.startswith("__"):
            out.append(n)
        elif kind == "extra_arg" and isinstance(n, ast.Call) and callee_ok(n.func):
            out.append(n)
        elif kind == "missing_arg" and isinstance(n, ast.Call) and n.args and callee_ok(n.func):
            out.append(n)
        elif kind == "bad_operand" and isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
            out.append(n)
        elif kind == "index_oob" and isinstance(n, ast.Subscript) and is_load(n) and not isinstance(n.slice, ast.Slice):
            out.append(n)
        elif kind == "missing_key" and isinstance(n, ast.Subscript) and is_load(n) and not isinstance(n.slice, ast.Slice):
            out.append(n)
        elif kind == "call_int" and isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            out.append(n)
        elif kind == "div_zero" and isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            out.append(n)
        elif kind == "kwarg_typo" and isinstance(n, ast.Call) and n.keywords and any(k.arg for k in n.keywords):
            out.append(n)
        elif kind == "int_of_str" and isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("int", "float") and n.args:
            out.append(n)
        elif kind == "unpack" and isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple):
            out.append(n)
        elif kind == "compare" and isinstance(n, ast.Compare) and isinstance(n.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE)):
            out.append(n)
        elif kind == "iter_int" and isinstance(n, ast.For):
            out.append(n)
        elif kind == "arg_none" and isinstance(n, ast.Call) and n.args and isinstance(n.func, ast.Name) and n.func.id in ("len", "abs", "sorted", "sum", "min", "max", "list", "str"):
            out.append(n)
        elif kind == "neg_str" and isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.Invert)):
            out.append(n)
        elif kind == "pop_empty" and isinstance(n, ast.Expr):
            out.append(n)
    return out


KINDS = ["name_typo", "attr_typo", "none_attr", "extra_arg", "missing_arg", "bad_operand", "index_oob", "missing_key", "call_int",
         "div_zero", "kwarg_typo", "int_of_str", "unpack", "compare", "iter_int", "arg_none", "neg_str", "pop_empty"]


def span(n):
    return (n.lineno - 1, n.col_offset, n.end_lineno - 1, n.end_col_offset)


def edit(n, kind, rng):
    """(line, col, end_line, end_col, text) replacing that span of the source."""
    if kind == "name_typo":
        l, c, el, ec = span(n)
        return l, ec, el, ec, "_x"
    if kind == "attr_typo":
        l, c, el, ec = span(n)
        return l, ec, el, ec, "_x"
    if kind == "none_attr":
        return span(n.value) + ("None",)
    if kind == "extra_arg":
        l, c, el, ec = span(n)
        return l, ec - 1, el, ec - 1, (", 0" if n.args or n.keywords else "0")
    if kind == "missing_arg":
        last = n.args[-1]
        if len(n.args) >= 2:
            return n.args[-2].end_lineno - 1, n.args[-2].end_col_offset, last.end_lineno - 1, last.end_col_offset, ""
        return span(last) + ("",)
    if kind == "bad_operand":
        return span(n.right) + ("'s'",)
    if kind == "index_oob":
        return span(n.slice) + (str(rng.choice([1000000, -1000000])),)
    if kind == "missing_key":
        return span(n.slice) + ("'zz_missing'",)
    if kind == "call_int":
        return span(n.func) + ("(0)",)
    if kind == "div_zero":
        return span(n.right) + ("0",)
    if kind == "kwarg_typo":
        k = [k for k in n.keywords if k.arg][0]
        return k.lineno - 1, k.col_offset + len(k.arg), k.lineno - 1, k.col_offset + len(k.arg), "_x"
    if kind == "int_of_str":
        return span(n.args[0]) + ("'zz'",)
    if kind == "unpack":
        l, c, el, ec = span(n.targets[0])
        return l, ec, el, ec, ", zz_extra"
    if kind == "compare":
        return span(n.comparators[0]) + ("'s'",)
    if kind == "iter_int":
        return span(n.iter) + ("5",)
    if kind == "arg_none":
        return span(n.args[0]) + ("None",)
    if kind == "neg_str":
        return span(n.operand) + ("'s'",)
    raise ValueError(kind)


def one_line(n, kind):
    if kind == "pop_empty":
        return True
    nodes = [n]
    if kind in ("extra_arg", "attr_typo", "name_typo", "unpack"):
        return n.lineno == n.end_lineno
    return n.lineno == n.end_lineno


def mutate(base_src, rng):
    tree = ast.parse(base_src)
    lines = base_src.split("\n")
    kinds = KINDS[:]
    rng.shuffle(kinds)
    for kind in kinds:
        ss = [n for n in sites(tree, kind) if one_line(n, kind)]
        if kind == "missing_arg":
            ss = [n for n in ss if not n.keywords and all(a.lineno == a.end_lineno for a in n.args)]
        if kind == "unpack":
            ss = [n for n in ss if n.targets[0].lineno == n.targets[0].end_lineno]
        if kind == "kwarg_typo":
            ss = [n for n in ss if all(k.lineno == n.lineno for k in n.keywords if k.arg)]
        if not ss:
            continue
        n = rng.choice(ss)
        if kind == "pop_empty":
            in_class = {id(c) for k in ast.walk(tree) if isinstance(k, ast.ClassDef) for c in k.body}
            stmts = [x for x in ast.walk(tree) if isinstance(x, ast.stmt) and x.lineno == x.end_lineno and
                     not isinstance(x, (ast.FunctionDef, ast.ClassDef)) and id(x) not in in_class]
            st = rng.choice(stmts)
            lines.insert(st.lineno - 1, " " * st.col_offset + "[].pop()")
            return kind, "\n".join(lines)
        l, c, el, ec, text = edit(n, kind, rng)
        if l == el:
            lines[l] = lines[l][:c] + text + lines[l][ec:]
        else:
            lines[l:el + 1] = [lines[l][:c] + text + lines[el][ec:]]
        return kind, "\n".join(lines)
    return None, base_src


def one(i, seed, gen_n, tmp, bases):
    rng = random.Random(seed * 100003 + i)
    bseed = seed + (i % gen_n)
    if bseed not in bases:
        bases[bseed] = gen.generate(bseed, "mix")
    kind, src = mutate(bases[bseed], rng)
    path = os.path.join(tmp, "m%d.py" % i)
    with open(path, "w") as f:
        f.write(src)
    cp = D.run_cpython(path)
    if cp.kind in ("syntax", "hang"):
        return i, kind, src, cp, None, None
    z = D.run_zen(path)
    return i, kind, src, cp, z, D.compare(cp, z, with_line=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--gen", type=int, default=60)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--keep", default=os.path.join(D.ROOT, "tests", "fuzz", "found"))
    a = ap.parse_args()
    os.makedirs(a.keep, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="zmut", dir=D.TMP)
    bases = {}
    raised = 0
    found = 0
    by_kind = {}
    total = {}
    with ThreadPoolExecutor(a.jobs) as ex:
        for res in [f.result() for f in [ex.submit(one, i, a.seed, a.gen, tmp, bases) for i in range(a.count)]]:
            i, kind, src, cp, z, why = res
            total[kind] = total.get(kind, 0) + 1
            if cp.kind == "exc":
                raised += 1
            if why:
                found += 1
                tag = "%s_%s" % (kind, why)
                by_kind[tag] = by_kind.get(tag, 0) + 1
                base = os.path.join(a.keep, "mut_%s_%d_%d" % (tag, a.seed, i))
                with open(base + ".py", "w") as f:
                    f.write(src)
                with open(base + ".txt", "w") as f:
                    f.write("mutant %d of base %d, %s -> %s: cpython %s | zenpy %s %s\n%s\n" % (i, a.seed + (i % a.gen), kind, why, cp.brief(), z.brief(), z.msg[:200], D.first_diff(cp.out, z.out)))
                print("FOUND %s %d cpython %s | zenpy %s %s" % (tag, i, cp.brief(), z.brief(), z.msg[:100]))
    for f in os.listdir(tmp):
        try:
            os.remove(os.path.join(tmp, f))
        except OSError:
            pass
    try:
        os.rmdir(tmp)
    except OSError:
        pass
    print("TOTAL mutants %d | cpython raised %d | found %d%s" % (a.count, raised, found, "".join(" | %s %d" % kv for kv in sorted(by_kind.items()))))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
