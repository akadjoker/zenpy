"""Writes cases of tests/crazy (see tests/crazy/gen/gen_cases.py, which runs it).
    python3 THIS.py DIR [small|big]   small: under 200 KB (kept in git), big: the rest (tests/crazy/generated)"""
import os, sys
D = sys.argv[1]
SIZE = sys.argv[2] if len(sys.argv) > 2 else ""
C = {}
C["str_format_huge_width"] = '''# expect: out|ValueError|OverflowError|MemoryError
try:
    s = "%2000000000d" % 5
    print(len(s))
except (ValueError, OverflowError, MemoryError) as e:
    print(type(e).__name__)
'''
C["str_fstring_huge_width"] = '''# expect: out|ValueError|OverflowError|MemoryError
try:
    s = f"{5:99999999999999999999}"
    print(len(s))
except (ValueError, OverflowError, MemoryError) as e:
    print(type(e).__name__)
'''
C["str_format_width_mid"] = '''print(len(f"{5:100000}"), len("%100000d" % 5), len("{:>100000}".format("a")))
print(len(f"{1.5:.300f}"), len("%.300f" % 1.5))
'''
C["str_format_precision_huge"] = '''# expect: out|ValueError|OverflowError|MemoryError
try:
    print(len("%.2000000000f" % 1.5))
except (ValueError, OverflowError, MemoryError) as e:
    print(type(e).__name__)
'''
C["str_format_bad_spec"] = '''for spec in ["{:q}", "{:,,}", "{:<<<}", "{:.}", "{:-.-}", "{0:{1}}"]:
    try:
        r = spec.format(5)
        print(repr(r))
    except (ValueError, IndexError, KeyError) as e:
        print(type(e).__name__)
'''
C["str_percent_mismatch"] = '''for fmt, args in [("%d %d", (1,)), ("%d", (1, 2)), ("%s %", (1,)), ("%z", (1,)), ("%(a)s", (1,)), ("%", ())]:
    try:
        print(repr(fmt % args))
    except (TypeError, ValueError, KeyError) as e:
        print(type(e).__name__)
'''
C["str_find_edges"] = '''s = "abcabc"
print(s.find(""), s.find("", 6), s.find("", 7), s.rfind(""), s.find("c", -1), s.find("a", -100), s.find("a", 100))
print(s.count(""), "".count(""), s.split("c"), s.rsplit("b", 1))
print(s[2**62:], s[-2**62:], s[:-2**62], s[::2**62], s[::-2**62])
'''
C["str_split_empty_sep"] = '''# expect: ValueError
"abc".split("")
'''
C["str_replace_huge"] = '''# expect: out|MemoryError|OverflowError
s = "a" * 1000000
try:
    t = s.replace("a", "bb" * 1000)
    print(len(t))
except (MemoryError, OverflowError) as e:
    print(type(e).__name__)
'''
C["str_join_huge"] = '''xs = ["ab"] * 200000
s = ",".join(xs)
print(len(s), s[:5])
print(len("".join(str(i) for i in range(100000))))
'''
C["str_center_negative"] = '''print(repr("ab".center(-5)), repr("ab".ljust(-1)), repr("ab".zfill(-3)), repr("ab".rjust(0, "x")))
'''
C["str_mul_negative"] = '''print(repr("ab" * -3), repr([1] * -2), repr("ab" * 0))
'''
C["str_ord_chr_edges"] = '''for v in [0, 127, 255, -1, 0x110000, 2**63 - 1]:
    try:
        print(len(chr(v)))
    except (ValueError, OverflowError) as e:
        print(type(e).__name__)
for s in ["", "ab"]:
    try:
        print(ord(s))
    except TypeError:
        print("TypeError")
'''
C["str_int_base_edges"] = '''for s, b in [("z", 36), ("10", 1), ("10", 37), ("10", -1), ("0x10", 16), ("0b", 2), ("", 10), (" 5 ", 10)]:
    try:
        print(int(s, b))
    except ValueError:
        print("ValueError")
'''
C["str_encode_decode"] = '''# expect: out|AttributeError
b = "hé".encode("utf-8")
print(len(b), b.decode("utf-8") == "hé")
'''
C["str_escape_nul"] = '''s = "a\\x00b"
print(len(s), s.split("\\x00"), s.replace("\\x00", "-"), repr(s.upper()) == repr("A\\x00B"))
print("\\x00" in s, s.find("b"), s.endswith("b"))
d = {s: 1, "a": 2}
print(d[s], len(d))
'''
C["str_hash_stability"] = '''d = {}
for i in range(50000):
    d["k" + str(i)] = i
print(sum(d["k" + str(i)] for i in range(0, 50000, 997)))
'''
C["str_slice_steps"] = '''s = "abcdefghij"
print(s[::-1], s[8:2:-2], s[-3:-1], s[5:2], s[100:200], s[::3], s[-100:3])
try:
    print(s[::0])
except ValueError:
    print("ValueError")
'''
C["str_compare_mixed"] = '''for a, b in [("a", 1), (1, "a"), ("a", None), ([1], "a")]:
    try:
        print(a < b)
    except TypeError:
        print("TypeError")
print("a" == 1, "1" == 1, "" == None)
'''
C["str_strip_chars"] = '''print(repr("xxaxx".strip("x")), repr("".strip()), repr("   ".split()), repr("a  b".split(" ")))
print(repr("abc".strip("")), repr("aaa".lstrip("a")), repr("\\t\\n a \\r\\x0b".strip()))
'''
C["str_startswith_tuple"] = '''print("abc".startswith(("x", "a")), "abc".endswith(("c",)), "abc".startswith(""), "".startswith(""))
'''
C["str_many_concat_loop"] = '''s = ""
for i in range(100000):
    s += "x"
print(len(s))
'''
C["str_upper_lower_bytes"] = '''s = "".join(chr(i) for i in range(128))
print(s.upper() == "".join(chr(i).upper() for i in range(128)), len(s.lower()))
'''
# files
C["file_open_missing"] = '''try:
    open("/nonexistent_dir_zen/x.txt")
except (FileNotFoundError, OSError, IOError) as e:
    print("missing")
'''
C["file_open_dir"] = '''try:
    f = open("/tmp")
    f.read()
    print("read dir?")
except (IsADirectoryError, OSError, IOError):
    print("dir")
'''
C["file_bad_mode"] = '''for m in ["q", "rw+x", "", "rr"]:
    try:
        open("/tmp/zen_crazy_mode.txt", m)
        print("opened", m)
    except (ValueError, OSError):
        print("ValueError")
'''
C["file_write_read_close"] = '''import os
p = "/tmp/zen_crazy_rw_%d.txt" % os.getpid()
with open(p, "w") as f:
    f.write("line1\\nline2\\n")
with open(p) as f:
    print(f.read().split())
f = open(p)
f.close()
for op in ["read", "write"]:
    try:
        if op == "read":
            f.read()
        else:
            f.write("x")
        print(op, "after close?")
    except (ValueError, OSError, IOError):
        print(op, "closed")
f.close()
os.remove(p)
'''
C["file_read_binary_nul"] = '''import os
p = "/tmp/zen_crazy_bin_%d.dat" % os.getpid()
with open(p, "wb") as f:
    f.write(bytes([0, 1, 2, 255, 0]))
with open(p, "rb") as f:
    b = f.read()
print(len(b), b[3])
os.remove(p)
'''
C["file_readline_loop"] = '''import os
p = "/tmp/zen_crazy_rl_%d.txt" % os.getpid()
with open(p, "w") as f:
    for i in range(1000):
        f.write(str(i) + "\\n")
n = 0
with open(p) as f:
    for line in f:
        n += int(line)
print(n)
os.remove(p)
'''
C["file_write_wrong_type"] = '''import os
p = "/tmp/zen_crazy_wt_%d.txt" % os.getpid()
with open(p, "w") as f:
    try:
        f.write(5)
        print("wrote int")
    except TypeError:
        print("TypeError")
os.remove(p)
'''
C["file_many_open"] = '''import os
p = "/tmp/zen_crazy_many_%d.txt" % os.getpid()
with open(p, "w") as f:
    f.write("x")
n = 0
for i in range(5000):
    with open(p) as f:
        n += len(f.read())
print(n)
os.remove(p)
'''
C["file_leak_unclosed"] = '''import os
p = "/tmp/zen_crazy_leak_%d.txt" % os.getpid()
with open(p, "w") as f:
    f.write("abc")
n = 0
for i in range(3000):
    f = open(p)
    n += len(f.read())
print(n)
os.remove(p)
'''
for k, v in C.items():
    if (SIZE == "small" and len(v) >= 200000) or (SIZE == "big" and len(v) < 200000):
        continue
    with open(os.path.join(D, k + ".py"), "w", encoding="utf-8") as f:
        f.write(v)
print(len(C))
