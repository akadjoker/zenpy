# Text processing: word freq, ciphers, RLE, wrapping, templating, simple markdown table.
text = """The quick brown fox jumps over the lazy dog. The dog sleeps; the fox runs!
A journey of a thousand miles begins with a single step. Step by step, the fox
learns: quick is not always better than slow, and slow is not always worse."""

def words(t):
    out = []
    cur = ""
    for ch in t.lower():
        if ch.isalpha():
            cur += ch
        else:
            if cur:
                out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out

ws = words(text)
freq = {}
for w in ws:
    freq[w] = freq.get(w, 0) + 1
top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
print(len(ws), len(freq), top)

def caesar(s, k):
    out = []
    for ch in s:
        if "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 + k) % 26 + 97))
        elif "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 + k) % 26 + 65))
        else:
            out.append(ch)
    return "".join(out)
enc = caesar(text, 13)
print(enc[:60])
assert caesar(enc, 13) == text

def rle(s):
    if not s:
        return ""
    out = []
    prev = s[0]
    n = 1
    for ch in s[1:]:
        if ch == prev:
            n += 1
        else:
            out.append(str(n) + prev)
            prev = ch
            n = 1
    out.append(str(n) + prev)
    return "".join(out)
def unrle(s):
    out = ""
    num = ""
    for ch in s:
        if ch.isdigit():
            num += ch
        else:
            out += ch * int(num)
            num = ""
    return out
data = "aaaabbbcccccccccccdeeeeeeeeeeeeeeeeeeeeffg" * 3
r = rle(data)
print(r, unrle(r) == data)

def wrap(t, width):
    lines = []
    line = ""
    for w in t.split():
        if len(line) + len(w) + (1 if line else 0) > width:
            lines.append(line)
            line = w
        else:
            line = line + " " + w if line else w
    if line:
        lines.append(line)
    return lines
for ln in wrap(text, 32):
    print("|" + ln.ljust(32) + "|")

rows = [("name", "qty", "price"), ("apple", 3, 1.25), ("banana", 12, 0.5), ("cherry", 200, 12.75)]
widths = [max(len(str(r[i])) for r in rows) for i in range(3)]
for r in rows:
    cells = [str(r[i]).rjust(widths[i]) if i else str(r[i]).ljust(widths[i]) for i in range(3)]
    print("| " + " | ".join(cells) + " |")
total = sum([r[1] * r[2] for r in rows[1:]])
print(f"total={total:.2f} items={len(rows)-1:3d} avg={total/(len(rows)-1):8.3f} hex={255:x} pct={0.4567:.1%}")

def template(t, ctx):
    out = ""
    i = 0
    while i < len(t):
        j = t.find("{{", i)
        if j < 0:
            out += t[i:]
            break
        out += t[i:j]
        k = t.find("}}", j)
        key = t[j + 2:k].strip()
        out += str(ctx.get(key, "?"))
        i = k + 2
    return out
print(template("Hello {{ name }}, you have {{n}} new {{ what }}{{missing}}.", {"name": "Ana", "n": 5, "what": "msgs"}))
s = "  Mixed CASE  string with   spaces  "
print([s.strip(), s.upper(), s.lower().split(), s.replace(" ", ""), s.count("s"), s.find("CASE"), s.strip().title()])
print("-".join(reversed("abcdef")), "abcdef"[::-1], "abcdef"[1:5:2], "x".join(["1", "2", "3"]), "a,b,,c".split(","))
palin = [w for w in ["level", "rotor", "fox", "noon", "abca"] if w == w[::-1]]
print(palin, sorted(set(ws))[:10])
