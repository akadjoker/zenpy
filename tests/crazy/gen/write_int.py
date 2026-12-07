"""Writes cases of tests/crazy (see tests/crazy/gen/gen_cases.py, which runs it).
    python3 THIS.py DIR [small|big]   small: under 200 KB (kept in git), big: the rest (tests/crazy/generated)"""
import os, sys
D = sys.argv[1]
SIZE = sys.argv[2] if len(sys.argv) > 2 else ""
C = {}
MIN = "(-9223372036854775807 - 1)"
C["int_floordiv_min"] = f'''# expect: out|OverflowError
m = {MIN}
print(m // -1)
'''
C["int_mod_min"] = f'''m = {MIN}
print(m % -1, m % 1, divmod(7, -1))
'''
C["int_divmod_min"] = f'''# expect: out|OverflowError
m = {MIN}
print(divmod(m, -1))
'''
C["int_div_min_var"] = f'''# expect: out|OverflowError
m = {MIN}
d = -1
for i in range(3):
    print(m // d)
'''
C["int_abs_min"] = f'''# expect: out|OverflowError
m = {MIN}
print(abs(m))
'''
C["int_neg_min"] = f'''# expect: out|OverflowError
m = {MIN}
print(-m)
'''
C["int_true_div_min"] = f'''m = {MIN}
print(m / -1, m / 1, 7 / 2)
'''
C["int_divzero"] = '''for op in ("//", "%", "/"):
    for a, b in ((5, 0), (5.0, 0), (5, 0.0), (0, 0)):
        try:
            if op == "//":
                r = a // b
            elif op == "%":
                r = a % b
            else:
                r = a / b
            print(op, a, b, r)
        except ZeroDivisionError:
            print(op, a, b, "ZeroDivisionError")
try:
    divmod(1, 0)
except ZeroDivisionError:
    print("divmod")
'''
C["int_shift_edges"] = '''for s in (0, 1, 62, 63, 64, 65, 100, 1000):
    try:
        print(s, 1 >> s, -1 >> s, 5 >> s)
    except (ValueError, OverflowError) as e:
        print(s, type(e).__name__)
for s in (-1, -64):
    try:
        print(1 << s)
    except ValueError:
        print("neg shift", s)
    try:
        print(1 >> s)
    except ValueError:
        print("neg rshift", s)
'''
C["int_lshift_overflow"] = '''# expect: out|OverflowError
print(1 << 62)
print(1 << 64)
'''
C["int_pow_edges"] = '''print(2 ** 62, (-2) ** 63, 0 ** 0, (-1) ** 1000001, 1 ** 10000000000)
print(2 ** -1, 0.5 ** 2)
try:
    print(0 ** -1)
except ZeroDivisionError:
    print("0 ** -1")
print(pow(3, 4, 5), pow(-3, 3, 7), pow(2, 0, 1))
try:
    print(pow(2, 3, 0))
except ValueError:
    print("pow mod 0")
'''
C["int_pow_mod_big"] = '''print(pow(123456789, 987654321, 1000000007))
print(pow(9223372036854775807, 2, 9223372036854775783))
print(pow(-9223372036854775807, 3, 1000000007))
'''
C["int_hash_edges"] = '''print(hash(-1) == hash(-1), hash(0), hash(1) == hash(1.0), hash(True) == hash(1))
d = {1: "a", 1.0: "b", True: "c"}
print(len(d), d[1])
s = {0, 0.0, False, -0.0}
print(len(s))
'''
C["range_len_huge"] = '''# expect: out|OverflowError
print(len(range(0, 9223372036854775807, 2)))
'''
C["range_len_edges"] = '''# expect: out|OverflowError
m = -9223372036854775807 - 1
M = 9223372036854775807
for r in (range(0, M, 2), range(M, 0, -2), range(m, 0, 1 << 62), range(0, M, M), range(M - 1, M), range(m, m + 3), range(5, 0), range(0, 5, -1)):
    print(len(r), r[0] if len(r) else None, r[-1] if len(r) else None)
'''
C["range_len_overflow"] = '''# expect: out|OverflowError
m = -9223372036854775807 - 1
M = 9223372036854775807
print(len(range(m, M)))
'''
C["range_iter_edges"] = '''M = 9223372036854775807
m = -M - 1
print(list(range(M - 2, M)))
print(list(range(m, m + 3)))
print(list(range(M - 3, M, 2)))
print(list(range(m + 3, m, -2)))
c = 0
for i in range(M - 5, M, 3):
    c += 1
print(c)
for i in range(m + 5, m, -3):
    c += 1
print(c)
'''
C["range_index_edges"] = '''r = range(0, 100, 7)
print(r[3], r[-1], r[-15], 49 in r, 50 in r, r.index(49) if hasattr(r, "index") else 7)
try:
    r[15]
except IndexError:
    print("IndexError")
try:
    r[-16]
except IndexError:
    print("IndexError2")
print(list(range(10)[2:8:3]), list(range(10)[::-1])[:3])
'''
C["range_step_zero"] = '''# expect: ValueError
range(0, 5, 0)
'''
C["range_slice_huge"] = '''M = 9223372036854775807
r = range(10)
print(list(r[-M:M]), list(r[M:]), list(r[::M]), list(r[::-M]))
'''
C["nan_compare"] = '''n = float("nan")
print(n == n, n != n, n < 1, n > 1, n <= n, n is n)
print([n] == [n], (n,) == (n,), n in [n])
print(max(1, n), max(n, 1), min(n, 1), min(1, n))
print(sorted([3, n, 1])[1:] == sorted([3, n, 1])[1:])
'''
C["nan_dict_set"] = '''n = float("nan")
m = float("nan")
d = {n: 1}
print(d.get(n), d.get(m), n in d, m in d)
s = {n, n, m}
print(len(s))
d[m] = 2
print(len(d))
'''
C["nan_int_conv"] = '''n = float("nan")
i = float("inf")
for f in (int, round):
    for x in (n, i, -i):
        try:
            print(f(x))
        except (ValueError, OverflowError) as e:
            print(type(e).__name__)
import math
for x in (n, i, -i, 1e300):
    for g in (math.floor, math.ceil, math.trunc):
        try:
            print(g(x))
        except (ValueError, OverflowError) as e:
            print(type(e).__name__)
'''
C["nan_format"] = '''n = float("nan")
i = float("inf")
print(n, -n, i, -i, str(n), repr(i), f"{n:.2f}", f"{i:10.3f}", "%f" % n, "%d" % 5)
print(1e308 * 10, -1e308 * 10, 1e-320, 5e-324 / 2)
'''
C["float_huge_int"] = '''print(int(1e18), int(-9.2e18))
for x in (9.3e18, -9.3e18, 1e19, 2.0 ** 63, -2.0 ** 63):
    try:
        print(int(x))
    except OverflowError:
        print("OverflowError")
'''
C["round_edges"] = '''print(round(2.5), round(3.5), round(-2.5), round(0.5), round(1.5))
print(round(2.675, 2), round(1e300, 2), round(123456, -2), round(-0.0))
for x in (1e300, -1e300):
    try:
        print(round(x))
    except OverflowError:
        print("OverflowError")
print(round(5, -1), round(15, -1), round(25, -1))
'''
C["int_str_conv"] = '''for s in ["9" * 40, "-9223372036854775808", "9223372036854775807", "9223372036854775808", "--5", "+-5", "- 5", " 12 ", "1_000", "1__0", "_1", "1_", "0x10", "12\\x00", "-0", "+7", "", " ", "0b", "٣"]:
    try:
        print(repr(s), int(s))
    except (ValueError, OverflowError) as e:
        print(repr(s), type(e).__name__)
for s, b in (("ff", 16), ("0xff", 16), ("0xff", 0), ("0o17", 0), ("0b11", 0), ("010", 0), ("0", 0), ("00", 0), ("z", 36), ("Z", 36), ("10", 2), ("12", 2), ("0x", 16), ("7fffffffffffffff", 16), ("8000000000000000", 16), ("-8000000000000000", 16)):
    try:
        print(s, b, int(s, b))
    except (ValueError, OverflowError) as e:
        print(s, b, type(e).__name__)
for b in (1, 37, -1, 100):
    try:
        print(int("5", b))
    except ValueError:
        print("base", b)
'''
C["float_str_conv"] = '''for s in ["1.5abc", "1.5", " 2.5 ", "nan", "-nan", "inf", "-Infinity", "1e500", "-1e500", "0x1p3", "1.5\\x00z", "", "  ", "1e", ".5", "5.", "1_0.5", "+.5e-3"]:
    try:
        print(repr(s), float(s))
    except ValueError:
        print(repr(s), "ValueError")
'''
C["json_numbers"] = '''import json
for s in ["1" + "0" * 70, "1" + "0" * 70 + ".0", "12345678901234567890", "-9223372036854775808", "9223372036854775807", "9223372036854775808", "0." + "0" * 80 + "1", "1e400", "-0", "-0.0", "1E5", "[1, 2.5, -3e-2]"]:
    try:
        print(json.loads(s))
    except (ValueError, OverflowError) as e:
        print("err", type(e).__name__)
'''
C["int_literal_min"] = '''x = -9223372036854775808
print(x, x + 1, type(x).__name__)
def f(a=-9223372036854775808):
    return a
print(f())
class A:
    v = -9223372036854775808
print(A.v, -0x8000000000000000, 0x7fffffffffffffff, -  9223372036854775808)
'''
C["int_literal_too_big"] = '''# expect: compile-error
x = 9223372036854775808
'''
C["int_literal_too_big_hex"] = '''# expect: compile-error
x = 0xffffffffffffffff
'''
C["int_literal_too_big_neg"] = '''# expect: compile-error
x = -9223372036854775809
'''
C["int_literal_too_big_default"] = '''# expect: compile-error
def f(a=99999999999999999999):
    return a
'''
C["int_literal_too_big_field"] = '''# expect: compile-error
class A:
    v = 99999999999999999999
'''
C["int_literal_pow_min"] = '''# expect: compile-error|out
x = -9223372036854775808 ** 1
print(x)
'''
C["float_literal_long"] = "x = 1" + "0" * 400 + ".0\nprint(x)\ny = 0." + "0" * 300 + "1\nprint(y)\nz = 1." + "1" * 300 + "\nprint(z)\nw = 1_0" + "0" * 200 + ".5\nprint(w)\n"
C["struct_edges"] = '''import struct
print(struct.pack("<q", -9223372036854775807 - 1), struct.pack("<Q", 0))
print(struct.unpack("<q", struct.pack("<q", 9223372036854775807)))
for fmt, v in (("<b", 128), ("<b", -129), ("<B", -1), ("<B", 256), ("<h", 40000), ("<H", -1), ("<i", 2 ** 31), ("<I", -1), ("<I", 2 ** 32)):
    try:
        print(fmt, v, struct.pack(fmt, v))
    except (struct.error, OverflowError, ValueError) as e:
        print(fmt, v, "error")
print(struct.calcsize("<iqh"), struct.calcsize("@iqh") >= 14)
'''
C["struct_bad_args"] = '''import struct
tests = [
    lambda: struct.pack("<i"),
    lambda: struct.pack("<i", 1, 2),
    lambda: struct.pack("<i", "x"),
    lambda: struct.pack("<Z", 1),
    lambda: struct.unpack("<i", b"ab"),
    lambda: struct.unpack("<i", b"abcde"),
    lambda: struct.unpack_from("<i", b"abcd", 2),
    lambda: struct.unpack_from("<i", b"abcd", -10),
    lambda: struct.pack("<999999999999i", 1),
    lambda: struct.calcsize("<99999999999999999999i"),
    lambda: struct.pack("<-1i", 1),
    lambda: struct.calcsize("<2000000000q"),
]
for i, t in enumerate(tests):
    try:
        t()
        print(i, "ok")
    except Exception:
        print(i, "error")
'''
C["struct_huge_count"] = '''# expect: any
import struct
try:
    print(len(struct.pack("<1000000000s", b"a")))
except Exception as e:
    print("error")
'''
C["mul_repeat_huge"] = '''for f in (lambda: "ab" * (2 ** 62), lambda: [1, 2] * (2 ** 62), lambda: "a" * (2 ** 40), lambda: (0,) * (2 ** 61)):
    try:
        print(len(f()))
    except (MemoryError, OverflowError):
        print("MemoryError")
print("a" * -5, [1] * -1, "a" * 0)
'''
C["str_huge_ops"] = '''s = "abc"
for f in (lambda: s.ljust(2 ** 62), lambda: s.center(2 ** 40), lambda: s.zfill(2 ** 62), lambda: "{:>4611686018427387904}".format(1), lambda: s.expandtabs(2 ** 40) if hasattr(s, "expandtabs") else s * (2 ** 62)):
    try:
        print(len(f()))
    except (MemoryError, OverflowError, ValueError):
        print("error")
print(s.ljust(-5), s.rjust(5, "*"))
'''
C["sum_overflow"] = '''# expect: out|OverflowError
M = 9223372036854775807
print(sum([M, 1]))
'''
C["index_huge"] = '''xs = [1, 2, 3]
M = 9223372036854775807
for i in (M, -M, -M - 1, 3, -4, 2 ** 32, -(2 ** 32)):
    try:
        print(xs[i])
    except IndexError:
        print("IndexError", i)
s = "abc"
for i in (M, -M - 1, 2 ** 32):
    try:
        print(s[i])
    except IndexError:
        print("IndexError s")
print(xs[M:], xs[-M - 1:], xs[:M], xs[::M], xs[::-M], s[M:M], s[-M - 1::2])
xs.insert(M, 9)
xs.insert(-M - 1, 0)
print(xs)
try:
    xs.pop(M)
except IndexError:
    print("pop")
'''
C["list_slice_assign_huge"] = '''xs = list(range(5))
M = 9223372036854775807
xs[M:M] = [9]
xs[-M - 1:0] = [8]
print(xs)
del xs[M:]
del xs[::M]
print(xs)
try:
    xs[::2] = [1]
except ValueError:
    print("ValueError")
'''
C["float_mod_edges"] = '''import math
print(5.5 % 2, -5.5 % 2, 5.5 % -2, 5 % -3, -5 % 3, -5 // 3, 5 // -3)
print(math.fmod(-5.5, 2), (-0.0) % 1, 1e300 % 7)
n = float("inf")
for a, b in ((n, 2), (2, n), (-2, n)):
    try:
        print(a % b, a // b)
    except (ValueError, ZeroDivisionError) as e:
        print(type(e).__name__)
'''
for k, v in C.items():
    if (SIZE == "small" and len(v) >= 200000) or (SIZE == "big" and len(v) < 200000):
        continue
    with open(os.path.join(D, k + ".py"), "w", encoding="utf-8") as f:
        f.write(v)
print(len(C))
