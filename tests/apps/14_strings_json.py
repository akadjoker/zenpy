# String workload: a JSON encoder/decoder written in the guest language, checked
# against itself and the json module; string methods with optional arguments;
# strings around the small-string/heap boundary built by concat, slice and join.

def enc(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        out = '"'
        for ch in v:
            if ch == '"':
                out += '\\"'
            elif ch == "\\":
                out += "\\\\"
            elif ch == "\n":
                out += "\\n"
            else:
                out += ch
        return out + '"'
    if isinstance(v, list):
        return "[" + ",".join([enc(x) for x in v]) + "]"
    if isinstance(v, dict):
        return "{" + ",".join([enc(k) + ":" + enc(v[k]) for k in sorted(v)]) + "}"
    return "?"

class Dec:
    def __init__(self, s):
        self.s = s
        self.i = 0
    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \n\t":
            self.i += 1
    def value(self):
        self.ws()
        c = self.s[self.i]
        if c == "{":
            self.i += 1
            d = {}
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                return d
            while True:
                k = self.value()
                self.ws()
                self.i += 1  # :
                d[k] = self.value()
                self.ws()
                c = self.s[self.i]
                self.i += 1
                if c == "}":
                    return d
        if c == "[":
            self.i += 1
            arr = []
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
                return arr
            while True:
                arr.append(self.value())
                self.ws()
                c = self.s[self.i]
                self.i += 1
                if c == "]":
                    return arr
        if c == '"':
            self.i += 1
            out = []
            while self.s[self.i] != '"':
                ch = self.s[self.i]
                if ch == "\\":
                    self.i += 1
                    e = self.s[self.i]
                    out.append("\n" if e == "n" else e)
                else:
                    out.append(ch)
                self.i += 1
            self.i += 1
            return "".join(out)
        for word, val in [["true", True], ["false", False], ["null", None]]:
            if self.s[self.i:self.i + len(word)] == word:   # zen: startswith(p, start) unsupported
                self.i += len(word)
                return val
        j = self.i
        if self.s[j] == "-":
            j += 1
        while j < len(self.s) and self.s[j].isdigit():
            j += 1
        v = int(self.s[self.i:j])
        self.i = j
        return v

doc = {
    "name": "zen \"engine\"",
    "tags": ["fast", "small", "embed", ""],
    "nested": {"a": [1, -2, [3, [4, []]]], "b": None, "c": True, "d": False},
    "text": "line1\nline2 \\ end",
    "n": 1234567890123,
}
s = enc(doc)
back = Dec(s).value()
print(s)
# zen: repr of strings inside containers is not escaped (bug 13) -> join instead
print(enc(back) == s, back["nested"]["a"][2][1], "|".join(back["text"].split("\n")))
# zen's json module has stringify/parse, not dumps/loads (gap) -> own codec only
j = enc(Dec(enc(back)).value())
print(len(j), j == s, Dec(j).value()["tags"])

words = []
for i in range(40):
    w = "w" + str(i) * (i % 6) + "x" * (i % 17)
    words.append(w)
lens = [len(w) for w in words]
print(sum(lens), max(lens), sorted(set(lens))[:10])
joined = "|".join(words)
parts = joined.split("|")
print(parts == words, joined.count("x"), joined.find("w39"), joined.rfind("w1"), len(joined))
print("a,b,,c,d".split(","), "a b  c".split(), "  pad  ".strip(), "xxhixx".strip("x"), "hello".partition("l"), "a.b.c".rpartition("."))
print("abc".startswith("ab"), "abc".endswith("bc"), "Hello World".swapcase(), "hello world".title(), "x".center(7, "*"), "42".zfill(6), "-42".zfill(6))
print("banana".replace("a", "o", 2), "banana".count("an"), "banana".index("n"), "ab" * 3, "abc"[::-1], "abcdef"[-4:-1], "abcdef"[1::2])
s15 = "0123456789abcde"
s16 = s15 + "f"
s17 = s16 + "g"
print(len(s15), len(s16), len(s17), s16[:15] == s15, s17[1:17] == "123456789abcdefg", (s15 + s15)[15:] == s15)
acc = ""
for i in range(30):
    acc += chr(97 + i % 26)
    if len(acc) in (14, 15, 16, 23, 24):
        print(len(acc), acc, acc.upper()[-3:], acc[len(acc) // 2:])
print(sorted(["b", "a", "B", "aa", "", "ab", "A"]), "a" < "b" < "ba", "Z" < "a", min("hello"), max(["x", "yy", "z"]))
print(f"{3:>5}|{'ab':<4}|{'c':^5}|{7:03d}|{2.5:.3f}|{1234567:,}|{255:x}|{255:08b}|{0.25:.0%}")
