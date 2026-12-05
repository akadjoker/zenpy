# strings and f-strings (nested, formats, !r)
x = 3.14159; n = 42; s = "hi"
print(f"{x:.2f}|{x:8.2f}|{x:>8.2f}|{x:<8.2f}|{x:^8.2f}|{x:08.2f}")
print(f"{n:5}|{n:<5}|{n:^5}|{n:05}|{n:+}|{n:x}|{n:X}|{n:o}|{n:b}|{n:#x}")
print(f"{s:5}|{s:>5}|{s:^6}|{s:*^6}|{s:.1}")
print(f"{s!r}|{s!r:>8}|{s!s}|{x!r}|{[s]!r}")
print(f"{1234567:,}|{1234567.5:,.1f}|{1234567:_}")
print(f"{0.1234:.1%}|{12345.678:.3e}|{12345.678:g}|{0.00001:g}|{100.0}|{1e20}|{1e16}|{1e-7}")
print(f"{-5:05}|{-3.5:+.2f}|{3:.2f}|{True}|{None}|{True:5}|")
print(f"{{}} {{{n}}} {'in' + 'ner'} {n if n > 1 else 0}")
w = 10; p = 3
print(f"{x:{w}.{p}f}|{n:>{w}}|{s:{'^'}{w}}")
print(f"{f'{n}' + 'x'}|{f'{x:.1f}':>6}")
d = {"k": "v", "n": 5}
print(f"{d['k']}|{d['n'] + 1}|{len(d)}")
print(f'{d["k"]!r}')
l = [1, 2, 3]
print(f"{l}|{l[1:]}|{sum(l)}|{max(l):03d}")
print(f"{n=}|{x=:.1f}|{s=}|{n + 1=}")
print(f"""multi {n}
line {s}""")
print(f"a" "b" f"{n}")
class P:
    def __str__(self): return "str P"
    def __repr__(self): return "repr P"
print(f"{P()}|{P()!r}|{P()!s}")
print(P(), [P()], str(P()), repr(P()))
class R:
    def __repr__(self): return "R()"
print(R(), str(R()), f"{R()}", "%s %r" % (R(), R()))
class F:
    def __format__(self, spec): return "F:" + spec
print(f"{F():abc}|{format(F(), 'z')}")
print("{} {}".format(1, 2), "{1} {0}".format("a", "b"), "{name:>4}|".format(name="n"))
print("{0:.3f} {k!r}".format(x, k="q"))
print(format(x, ".3f"), format(n, "08b"), format("s", ">3"))
print("%d %i %s %r %.3f %5s|%-5s|%05d %x %%" % (3, 4, "s", "s", x, "ab", "cd", 7, 255))
print("%(a)s-%(b)d" % {"a": "x", "b": 2})
t = "Hello World"
print(t.upper(), t.lower(), t.swapcase(), t.title(), t.capitalize(), t.casefold())
print(t.split(), t.split("o"), t.split("o", 1), t.rsplit(" ", 1))
print("  a  b ".split(), " pad ".strip() + "|", "xxaxx".strip("x"), "xxaxx".lstrip("x"), "xxaxx".rstrip("x"))
print(",".join(["a", "b"]), "".join(reversed(t)), "-".join(str(i) for i in range(4)))
print("+".join("abc"))
print("+".join({"k": 1, "l": 2}))
print(t.replace("o", "0"), t.replace("o", "0", 1), t.find("o"), t.rfind("o"), t.count("o"))
print(t.startswith("He"), t.endswith("ld"), t.startswith(("x", "H")), "World" in t)
print("123".isdigit(), "a1".isalnum(), "ab".isalpha(), " ".isspace(), "Ab".isupper(), "ab".islower())
print("7".zfill(3), "-7".zfill(4), "ab".center(6, "*"), "ab".ljust(4) + "|", "ab".rjust(4, "."))
print("a=b=c".partition("=")[2], "a=b=c".rpartition("=")[0])
print("a\tb".expandtabs(4), "l1\nl2\n".splitlines())
print(t * 2, 3 * "-", t[0], t[-1], len(t))
print("abc" < "abd", "a" < "A", "10" < "9", "ab" < "abc", max("hello"), min(["b", "a"]))
print(ord("A") + 1, chr(97), hex(255), oct(8), bin(5), str(3.0), str(0.1 + 0.2), 1 / 3)
print(int(" 12 "), float("1e3"), int("-7"), int("ff", 16), int(3.9), int(-3.9), round(2.5), round(3.5), round(-2.5))
print(round(3.14159, 2), round(1234, -2), round(2.675, 2))
print(repr("a'b"), repr('a"b'), repr("tab\t"), repr("back\\slash"))
print(["a'b", "c\n"])
print(removable := "prefix_name".removeprefix("prefix_"), "name.py".removesuffix(".py"))
print("abc".index("c"), "aAa".count("a"), "abc".encode() == b"abc")
print("Zé ção".upper(), len("ção"), "ção"[0], "ção"[::-1] == "oãç")
for ch in "aé": print(ch, ord(ch))
print(sorted("cab"), list("ab"), "".join(sorted("cab")))
print(str.upper("ab"), list(map(str.upper, ["a", "b"])))
