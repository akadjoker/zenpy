"""Writes cases of tests/crazy (see tests/crazy/gen/gen_cases.py, which runs it).
    python3 THIS.py DIR [small|big]   small: under 200 KB (kept in git), big: the rest (tests/crazy/generated)"""
import os, sys
D = sys.argv[1]
SIZE = sys.argv[2] if len(sys.argv) > 2 else ""
C = {}
# ---------------- recursion ----------------
C["rec_repr_self"] = '''# expect: RecursionError
class A:
    def __repr__(self):
        return repr(self)
print(repr(A()))
'''
C["rec_str_self"] = '''# expect: RecursionError
class A:
    def __str__(self):
        return str(self)
print(str(A()))
'''
C["rec_eq_self"] = '''# expect: RecursionError
class A:
    def __eq__(self, o):
        return self == o
print(A() == A())
'''
C["rec_eq_line"] = '''class A:
    def __eq__(self, o):
        return self == o
try:
    A() == A()
except RecursionError as e:
    print("RecursionError")
print("after")
'''
C["rec_hash_self"] = '''# expect: RecursionError
class A:
    def __hash__(self):
        return hash(self)
s = {A()}
'''
C["rec_lt_sort"] = '''# expect: RecursionError
class A:
    def __lt__(self, o):
        return self < o
sorted([A(), A(), A()])
'''
C["rec_len_self"] = '''# expect: RecursionError
class A:
    def __len__(self):
        return len(self)
print(len(A()))
'''
C["rec_getitem_self"] = '''# expect: RecursionError
class A:
    def __getitem__(self, i):
        return self[i]
print(A()[0])
'''
C["rec_iter_self"] = '''# expect: RecursionError
class A:
    def __iter__(self):
        return iter(self)
for x in A():
    pass
'''
C["rec_bool_self"] = '''# expect: RecursionError
class A:
    def __bool__(self):
        return bool(self)
if A():
    print("t")
'''
C["rec_add_self"] = '''# expect: RecursionError
class A:
    def __add__(self, o):
        return self + o
print(A() + 1)
'''
C["rec_contains_self"] = '''# expect: RecursionError
class A:
    def __contains__(self, x):
        return x in self
print(1 in A())
'''
C["rec_call_self"] = '''# expect: RecursionError
class A:
    def __call__(self):
        return self()
A()()
'''
C["rec_format_self"] = '''# expect: RecursionError
class A:
    def __repr__(self):
        return f"{self!r}"
print(A())
'''
C["rec_mutual"] = '''# expect: RecursionError
def a(n):
    return b(n + 1)
def b(n):
    return a(n + 1)
a(0)
'''
C["rec_caught_then_continue"] = '''def f(n):
    return f(n + 1)
for i in range(3):
    try:
        f(0)
    except RecursionError:
        print("caught", i)
def g(n):
    return 0 if n == 0 else 1 + g(n - 1)
print(g(500))
'''
C["rec_in_except"] = '''# expect: RecursionError
def f():
    try:
        raise ValueError("x")
    except ValueError:
        f()
f()
'''
C["rec_in_finally"] = '''# expect: RecursionError
def f():
    try:
        pass
    finally:
        f()
f()
'''
C["rec_generator_chain"] = '''# expect: RecursionError
def g(n):
    yield from g(n + 1)
for x in g(0):
    pass
'''
C["rec_generator_nested_next"] = '''# expect: RecursionError|ValueError
def g():
    yield next(it)
it = g()
next(it)
'''
C["rec_list_self"] = '''a = [1]
a.append(a)
print(a)
d = {}
d["k"] = d
print(d)
print(repr(a), str(d))
'''
C["rec_list_self_eq"] = '''# expect: RecursionError|out
a = [1]
a.append(a)
b = [1]
b.append(b)
print(a == a)
print(a == b)
'''
C["rec_deep_list_repr"] = '''# expect: RecursionError|out
x = []
for i in range(100000):
    x = [x]
s = repr(x)
print(len(s))
'''
C["rec_deep_list_eq"] = '''# expect: RecursionError|out
x = []
y = []
for i in range(100000):
    x = [x]
    y = [y]
print(x == y)
'''
C["rec_deep_dict_repr"] = '''# expect: RecursionError|out
x = {}
for i in range(100000):
    x = {"a": x}
print(len(str(x)))
'''
C["rec_deep_tuple_hash"] = '''# expect: RecursionError|out
x = ()
for i in range(100000):
    x = (x,)
print(hash(x) == hash(x))
'''
C["rec_deep_free"] = '''x = []
for i in range(1000000):
    x = [x]
x = None
d = None
for i in range(1000000):
    d = {"k": d}
d = None
print("freed")
'''
C["rec_json_loads_deep"] = '''# expect: RecursionError|ValueError
import json
json.loads("[" * 100000)
'''
C["rec_json_loads_deep_obj"] = '''# expect: RecursionError|ValueError
import json
json.loads('{"a":' * 100000)
'''
C["rec_json_dumps_deep"] = '''# expect: RecursionError|ValueError
import json
x = []
for i in range(100000):
    x = [x]
json.dumps(x)
'''
C["rec_json_dumps_cycle"] = '''# expect: ValueError|RecursionError
import json
a = []
a.append(a)
json.dumps(a)
'''
C["rec_deepcopy_cycle"] = '''# expect: out|RecursionError|ModuleNotFoundError
import copy
a = [1]
a.append(a)
b = copy.deepcopy(a)
print(b[0], b[1] is b)
'''
C["rec_sorted_key_recursive"] = '''# expect: RecursionError
def k(x):
    return sorted([x], key=k)
sorted([1, 2], key=k)
'''
C["rec_map_lambda"] = '''# expect: RecursionError
f = lambda n: f(n + 1)
list(map(f, [1]))
'''
C["rec_init_self"] = '''# expect: RecursionError
class A:
    def __init__(self):
        A()
A()
'''
C["rec_getattr_property"] = '''# expect: RecursionError
class A:
    @property
    def x(self):
        return self.x
print(A().x)
'''
C["rec_super_loop"] = '''# expect: RecursionError
class A:
    def f(self):
        return self.f()
class B(A):
    def f(self):
        return super().f()
B().f()
'''
# ---------------- compiler recursion ----------------
C["comp_parens_10000"] = "# expect: out|compile-error\nx = " + "(" * 10000 + "1" + ")" * 10000 + "\nprint(x)\n"
C["comp_list_10000"] = "# expect: out|compile-error\nx = " + "[" * 10000 + "]" * 10000 + "\nprint(len(x))\n"
C["comp_unary_10000"] = "# expect: out|compile-error\nx = " + "-" * 10000 + "1\nprint(x)\n"
C["comp_not_10000"] = "# expect: out|compile-error\nx = " + "not " * 10000 + "True\nprint(x)\n"
C["comp_plus_chain_100000"] = "# expect: out|compile-error\nx = " + " + ".join(["1"] * 100000) + "\nprint(x)\n"
C["comp_and_chain_20000"] = "# expect: out|compile-error\nx = " + " and ".join(["1"] * 20000) + "\nprint(x)\n"
C["comp_compare_chain_5000"] = "# expect: out|compile-error\nx = " + " < ".join(str(i) for i in range(5000)) + "\nprint(x)\n"
C["comp_ternary_5000"] = "# expect: out|compile-error\nx = " + "1 if False else " * 5000 + "2\nprint(x)\n"
C["comp_power_5000"] = "# expect: out|compile-error\nx = " + " ** ".join(["1"] * 5000) + "\nprint(x)\n"
C["comp_attr_chain_10000"] = "# expect: out|compile-error|AttributeError\nclass A:\n    pass\na = A()\na.a = a\nx = a" + ".a" * 10000 + "\nprint(x is a)\n"
C["comp_call_chain_10000"] = "# expect: out|compile-error\ndef f():\n    return f\nx = f" + "()" * 10000 + "\nprint(x is f)\n"
C["comp_index_chain_10000"] = "# expect: out|compile-error\na = []\na.append(a)\nx = a" + "[0]" * 10000 + "\nprint(x is a)\n"
C["comp_lambda_1000"] = "# expect: out|compile-error\nf = " + "lambda: " * 1000 + "7\nfor i in range(1000):\n    f = f()\nprint(f)\n"
def nested_if(n):
    s = "# expect: out|compile-error\nx = 0\n"
    for i in range(n):
        s += "    " * i + "if True:\n"
    s += "    " * n + "x = 1\nprint(x)\n"
    return s
C["comp_if_nest_1000"] = nested_if(1000)
C["comp_if_nest_100"] = nested_if(100)
def nested_def(n):
    s = "# expect: out|compile-error\n"
    for i in range(n):
        s += "    " * i + "def f%d():\n" % i
    s += "    " * n + "return %d\n" % n
    for i in range(n - 1, -1, -1):
        s += "    " * i + ("return f%d()\n" % (i + 1) if i < n - 1 else "") if False else ""
    s = "# expect: out|compile-error\n"
    for i in range(n):
        s += "    " * i + "def f%d():\n" % i
    s += "    " * n + "return 1\n"
    for i in range(n - 1, 0, -1):
        s += "    " * i + "return f%d()\n" % i
    s += "print(f0())\n"
    return s
C["comp_def_nest_300"] = nested_def(300)
def nested_for(n):
    s = "# expect: out|compile-error\nc = 0\n"
    for i in range(n):
        s += "    " * i + "for i%d in range(1):\n" % i
    s += "    " * n + "c += 1\nprint(c)\n"
    return s
C["comp_for_nest_300"] = nested_for(300)
def nested_try(n):
    s = "# expect: out|compile-error\n"
    for i in range(n):
        s += "    " * i + "try:\n"
    s += "    " * n + "raise ValueError('deep')\n"
    for i in range(n - 1, -1, -1):
        s += "    " * i + "except KeyError:\n" + "    " * (i + 1) + "pass\n"
    return s
C["comp_try_nest_200"] = nested_try(200) + "print('unreached')\n"
C["comp_fstring_nest"] = '''# expect: out|compile-error
x = 5
print(f"{f'{f"{x}"}'}")
'''
C["comp_many_locals_70000"] = "# expect: out|compile-error\ndef f():\n" + "".join("    v%d = %d\n" % (i, i) for i in range(70000)) + "    return v69999 + v0\nprint(f())\n"
C["comp_many_args_300"] = "# expect: out|compile-error\ndef f(" + ", ".join("a%d" % i for i in range(300)) + "):\n    return a0 + a299\nprint(f(" + ", ".join(str(i) for i in range(300)) + "))\n"
C["comp_many_args_70000"] = "# expect: out|compile-error\ndef f(*a):\n    return len(a)\nprint(f(" + ", ".join("1" for i in range(70000)) + "))\n"
C["comp_many_consts_100000"] = "# expect: out|compile-error\nx = [" + ", ".join("%d.5" % i for i in range(100000)) + "]\nprint(len(x), x[-1])\n"
C["comp_many_strings_70000"] = "# expect: out|compile-error\nx = [" + ", ".join('"s%d"' % i for i in range(70000)) + "]\nprint(len(x), x[-1])\n"
C["comp_many_globals_70000"] = "# expect: out|compile-error\n" + "".join("g%d = %d\n" % (i, i) for i in range(70000)) + "print(g0 + g69999)\n"
C["comp_long_jump"] = "# expect: out|compile-error\nx = 0\nif x == 1:\n" + "".join("    x = x + %d\n" % i for i in range(100000)) + "print(x)\n"
C["comp_long_loop_body"] = "# expect: out|compile-error\nt = 0\nfor i in range(2):\n" + "".join("    t = t + %d\n" % (i % 7) for i in range(100000)) + "print(t)\n"
C["comp_big_dict_literal"] = "# expect: out|compile-error\nd = {" + ", ".join('"k%d": %d' % (i, i) for i in range(70000)) + "}\nprint(len(d), d['k69999'])\n"
C["comp_many_classes_fields"] = "# expect: out|compile-error|AttributeError\nclass A:\n    def __init__(self):\n" + "".join("        self.f%d = %d\n" % (i, i) for i in range(300)) + "a = A()\nprint(a.f0 + a.f299)\n"
C["comp_long_string"] = "x = \"" + "a" * 1000000 + "\"\nprint(len(x))\n"
C["comp_long_name"] = "abc" * 30000 + " = 5\nprint(" + "abc" * 30000 + ")\n"
C["comp_long_int"] = "# expect: OverflowError|ValueError|compile-error|SyntaxError\nx = " + "9" * 5000 + "\nprint(x)\n"
C["comp_long_float"] = "x = 1" + "0" * 400 + ".0\nprint(x)\ny = 0." + "0" * 400 + "1\nprint(y)\n"
C["comp_many_elifs"] = "# expect: out|compile-error\nx = 4999\n" + "if x == 0:\n    print(0)\n" + "".join("elif x == %d:\n    print(%d)\n" % (i, i) for i in range(1, 5000))
C["comp_empty"] = ""
C["comp_only_comment"] = "# nothing\n"
C["comp_nul_byte"] = "# expect: compile-error|out\nx = 1\x00\nprint(x)\n"
C["comp_bad_utf8"] = "# expect: compile-error|out\nx = \"\xff\xfe\"\nprint(len(x))\n"
C["comp_unterminated_string"] = "# expect: compile-error\nx = \"abc\n"
C["comp_unterminated_triple"] = "# expect: compile-error\nx = \"\"\"abc\n"
C["comp_tab_mix"] = "# expect: compile-error|out\nif True:\n\tx = 1\n        y = 2\nprint(1)\n"
C["comp_dedent_bad"] = "# expect: compile-error\nif True:\n        x = 1\n    y = 2\n"
C["comp_huge_indent"] = "# expect: compile-error|out\nif True:\n" + " " * 100000 + "x = 1\nprint(x)\n"
C["comp_trailing_backslash"] = "# expect: compile-error\nx = 1 + \\"
C["comp_return_outside"] = "# expect: compile-error\nreturn 5\n"
C["comp_break_outside"] = "# expect: compile-error\nbreak\n"
C["comp_yield_outside"] = "# expect: compile-error\nyield 5\n"
C["comp_assign_literal"] = "# expect: compile-error\n5 = x\n"
C["comp_del_literal"] = "# expect: compile-error\ndel 5\n"
C["comp_star_alone"] = "# expect: compile-error\n*a = 1\n"
C["comp_many_stars"] = "# expect: compile-error\na, *b, *c = [1, 2, 3]\n"

for k, v in C.items():
    if (SIZE == "small" and len(v) >= 200000) or (SIZE == "big" and len(v) < 200000):
        continue
    with open(os.path.join(D, k + ".py"), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(v)
print(len(C))
