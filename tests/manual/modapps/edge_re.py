import re


def call(p, name, *args):
    # `match` is a keyword of zenpy: getattr reaches it on both sides
    return getattr(p, name)(*args)


def show(m):
    if m is None:
        return "None"
    return "%s %s %s %s" % ([m.start(), m.end()], [x for x in m.groups()], m.lastindex, m.lastgroup)


def flat(xs):
    return [x if x is None or isinstance(x, str) else [y for y in x] for x in xs]


def fails(fn):
    try:
        print("no error", fn())
    except re.error as e:
        print("re.error", e, "|", e.msg, e.pos, e.lineno, e.colno)
    except (IndexError, TypeError, ValueError, OverflowError, AttributeError) as e:
        print(type(e).__name__, e)


# empty pattern and empty matches
print(flat(re.findall("", "abc")), flat(re.split("", "abc")), re.sub("", "-", "abc"))
print(re.sub("x*", "-", "abc"), re.sub("x*", "-", "abxd"), re.sub("b*", "-", "abc"))
print(flat(re.findall(r"\b|:+", "a::bc")), flat(re.split(r"\b", "ab cd")), flat(re.split(r"x*", "axbc")))
print([[m.start(), m.end()] for m in re.finditer(r"a*", "baac")], flat(re.findall(r"^|\w+", "two words")))

# groups that take no part, repeated groups, alternation order
print(show(re.search("(a)|(b)", "xb")), show(re.search("(?:(a)|(b)|c)*", "abc")), show(re.search("(ab?)*", "abaab")))
print(show(re.search("(a|ab)(c|bcd)(d*)", "abcd")), show(re.search("((a)(b)?)+", "aba")), show(re.search("(?P<x>a)?(?P<y>b)", "b")))
print(flat(re.findall("(a)?b", "ab b")), flat(re.findall("(a)?(b)", "ab b")), flat(re.split("(a)|b", "1a2b3")))
print(re.sub("(a)|b", r"[\1]", "ab"))

# anchors
print(show(re.search("a$", "a\n")), show(re.search(r"a\Z", "a\n")), show(re.search("^b$", "a\nb\nc")), show(re.search("^b$", "a\nb\nc", re.M)))
print(re.sub("$", "!", "a\n"), re.sub("(?m)^", "> ", "a\nb\n"), re.sub("(?m)$", ";", "a\nb"))
print(show(call(re.compile("^a"), "search", "ba", 1)), show(call(re.compile("a$"), "search", "ab", 0, 1)), show(call(re.compile(r"\bb"), "match", "ab", 1)))

# lazy, possessive, atomic, counts
print(show(re.search("<.*?>", "<a><b>")), show(re.search("a{2,3}?", "aaaa")), show(re.search("a++b", "aab")), show(re.search("a++a", "aaa")), show(re.search("(?>a|ab)c", "abc")))
print(show(re.search("a{,2}", "aaa")), show(re.search("a{,}", "aaa")), show(re.search("a{x}", "a{x}")), show(re.search("x{}", "x{}")), show(re.search("(?:ab){3}", "abababab")))

# lookaround, backreferences, conditions
print(show(re.search(r"(?<=a)b(?!c)", "abcab")), show(re.search(r"(?<!\d)\d{2}(?!\d)", "1234 56")), show(re.search(r"(?P<q>['\"]).*?(?P=q)", "x 'a\"b' y")))
print(show(re.search(r"(<)?(\w+)(?(1)>|$)", "<ab>")), show(re.search(r"^(<)?(\w+)(?(1)>|$)$", "<ab")), show(re.search(r"(?P<a>x)?(?(a)y|z)", "xz")))
print(show(re.search(r"(\w)(\w)\2\1", "xabba")), show(re.search(r"(?i)(a)\1", "xAa")), show(re.search(r"(a)\061", "a1")))

# flags
print(re.search("(?i)straße", "STRAßE").group(), show(re.search("a.b", "a\nb")), show(re.search("(?s)a.b", "a\nb")), show(re.search("(?i:a)b", "Ab")), show(re.search("(?i:a)b", "AB")))
print(show(re.search(r"""(?x) a \ b [ #]  # comment
    c \#""", "a b c#")), show(re.search("(?i)[^a-c]", "aBCd")))
print(re.compile("a").flags, re.compile("(?im)a", re.X).flags, int(re.I | re.M), re.compile("a", flags=re.A).flags)

# characters outside ASCII: `.` and the negated classes take whole characters
print(flat(re.findall(".", "aé€😀")), flat(re.findall("[^a]", "aé€😀")), flat(re.findall("[à-ü]+", "ação único")), re.sub(".", "x", "né€"))
print(flat(re.findall(r"\W", "a€b")), flat(re.split("[é€]", "1é2€3")), flat(re.findall("é?", "éa")), show(re.search(r"\u00e9\x41", "éA")) == show(re.search("éA", "éA")))
s = "olá, João e Inês"
print([s[m.start():m.end()] for m in re.finditer(r"[^\s,]+", s)])

# the Match object
m = re.search(r"(?P<key>\w+)=(?P<value>\w+)?(;)?", "a size= b")
print(m, bool(m), m.string, m.re.pattern, m.pos, m.endpos, m["key"], m[0], m[2], m.lastindex, m.lastgroup)
print(m.group(), m.group(1), [x for x in m.group(1, "value", 0)], [x for x in m.groups("-")], m.groupdict(), m.groupdict(default=0))
print([x for x in m.span()], [x for x in m.span("value")], m.start(3), m.end("key"), m.expand(r"\g<key>:\1:\g<2>:\n") == "size:size::\n")
fails(lambda: m.group(4))
fails(lambda: m["nope"])
fails(lambda: m.group(-1))
fails(lambda: m.start("x"))
fails(lambda: m.group(1.5))
fails(lambda: m.span(1, 2))

# the Pattern object
p = re.compile(r"(?P<a>x)(y)(?P<b>z)", re.I | re.S)
print(p, p.groups, p.groupindex, p.pattern, p.flags)
print(re.compile("a'b\n"), re.compile("x" * 300) != None, re.compile(p) is p, isinstance(p, re.Pattern), isinstance(m, re.Match))
print(re.compile("k") is re.compile("k"), show(p.search(string="aXYZ", pos=1)), flat(re.compile("a").split("bab", maxsplit=1)))
print([m.group() for m in re.compile("a.").finditer("abacad", 1, 5)], re.compile("a").findall("aaaa", 1, 3))

# sub
print(re.sub("(.)(.)", r"\2\1", "abcd"), re.sub("a", r"\g<0>\g<0>\\\n", "a") == "aa\\\n", re.sub("a", "b", "aaa", count=2), [x for x in re.subn("a", "b", "aca")])
print(re.sub("[ab]", lambda m: m.group().upper() + "!", "cab"), re.sub("a", lambda m: "\\1", "a"), re.sub("a", "b", "xyz"), re.sub("a", lambda m: None, "bab"))
print(re.sub(r"(?P<n>\d+)", lambda m: str(int(m["n"]) + 1), "1 9 99"), re.sub("a", r"\101\0\060", "a") == "A\x000", re.sub("a", "b", "aaa", -1))
print(re.sub("a", lambda m: re.sub("a", lambda k: "<" + k.group() + ">", m.group() * 2), "bab"))
fails(lambda: re.sub("a", lambda m: 5, "xa"))
fails(lambda: re.sub("a", lambda m: m.group(3), "xa"))
fails(lambda: re.sub("a", "\\", "a"))
fails(lambda: re.sub("a", r"\2", "a"))
fails(lambda: re.sub("a", r"\q", "a"))
fails(lambda: re.sub("a", r"\g<x>", "a"))
fails(lambda: re.sub("a", r"\g<1x>", "a"))
fails(lambda: re.sub("a", r"\g<1", "a"))
fails(lambda: re.sub("a", r"\g", "a"))
fails(lambda: re.sub("a", r"\400", "a"))
fails(lambda: re.sub("a", 5, "a"))

# split and escape
print(flat(re.split(r"\W+", "Words, words, words.")), flat(re.split(r"(\W+)", "...words, words...")), flat(re.split("[a-f]+", "0a3B9", flags=re.I)), flat(re.split("a", "bab", -1)))
print(re.escape("a.b*c [é] $5 \\ x-y_z\n") == "a\\.b\\*c\\ \\[é\\]\\ \\$5\\ \\\\\\ x\\-y_z\\\n", re.fullmatch(re.escape("1+1=2?"), "1+1=2?") is not None)
re.purge()

# errors in the pattern, with their positions
for bad in ["(", ")", "a)", "[a", "[", "*", "a**", "a{2}{3}", "^*", r"\b+", "(?P<1a>x)", "(?P<a>x)(?P<a>y)", "(?P=a)", "(?P<a", "(?P<>x)", "(?P>x)",
            "(?z)", "(?", "(?<x)", "(?#abc", r"\1", r"(a\1)", r"(a)\2", r"\q", r"[\q]", "\\", r"\x1", r"\u12", r"\U00110000", "[b-a]", r"[\w-z]", r"[a-\d]",
            "a{3,1}", "(?<=a*)b", "(?<=a|bc)d", "a(?i)b", "(?i", "(?i-", "(?i-i:a)", "(?ia-", "(?au)", "(?L)", "(?-a:x)", r"\400", r"[\400]", "(?(1)a|b)",
            "(a)(?(1)a|b|c)", "(?(0)a)", "(?(x)a)", "a\n(b\nc", "(?<=(a)\\1)b", "(?iz)", "(?i-z:a)", "(?i:a"]:
    fails(lambda: re.compile(bad))
fails(lambda: re.compile("a{99999999999}"))
fails(lambda: re.compile("a", re.L))
fails(lambda: re.compile("a", re.A | re.U))
fails(lambda: re.compile("(?a)a", re.U))
e = re.error("my message", "ab\ncd", 4)
print(e, [x for x in e.args], e.msg, e.pattern == "ab\ncd", e.pos, e.lineno, e.colno, isinstance(e, Exception), str(re.error("only")), re.error("only").pos)

# arguments
fails(lambda: re.search("a", 5))
fails(lambda: re.search(5, "a"))
fails(lambda: re.search("a", None))
fails(lambda: re.search("a"))
fails(lambda: re.sub("a", "b"))
fails(lambda: re.sub("a"))
fails(lambda: re.search("a", "b", 0, 4))
fails(lambda: re.search("a", "b", foo=0))
fails(lambda: re.search("a", "b", string="c"))
fails(lambda: re.compile(re.compile("a"), re.I))
fails(lambda: re.compile("a").search())
fails(lambda: re.compile("a").search("a", 1, 2, 3))
fails(lambda: re.compile("a").search("a", foo=1))
fails(lambda: re.compile("a").search("a", string="a"))
fails(lambda: re.compile("a").split("a", "b"))
fails(lambda: re.sub("a", "b", "a", count="x"))

# patterns that explode in a naive engine, and long texts
print(re.search("(a+)+b", "a" * 26), re.search("(?:a|aa)+$", "a" * 24 + "b"), re.search("(x+x+)+y", "x" * 20))
big = "ab" * 50000
print(len(call(re, "match", "(?:a|b)*", big).group()), len(re.search("(?:ab)*?$", big).group()), len(re.findall("a", big)), len(re.sub("b", "", big)), call(re, "match", "(a|b)*c", big))

# an iterator is lazy, is its own iterator and survives a string that grows
it = re.finditer("a", "aXa")
print(next(it).start(), iter(it) is it, next(it).start(), next(it, "end"), next(it, "end"))
text = "a-"
text += "b-"
walk = re.finditer("-", text)
first = next(walk)
text += "c-"
print(first.end(), [m.start() for m in walk], text, len(first.string))

# a possessive count never goes back into a finished copy
for p, s in [("(?:.+){2}+", "xy"), ("(?:a|ab){2}+c", "abac"), ("(?:ab|a){2}+c", "abac"), ("(?:a|ab){1,2}+c", "abc"), ("(a|b){2,}+", "abba"), ("(?<=(?:ab|ba){2}+)c", "abbac"), ("(?:(a)|b){3}+c", "babc")]:
    m = re.search(p, s)
    print(p, m and m.group(), m and m.start())
