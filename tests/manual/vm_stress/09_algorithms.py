# Known problems with known answers; loops, lists of lists, dicts with tuples as keys, recursion, strings.
import heapq, re, json, functools
def sudoku(s):
    g = [int(c) for c in s]; peers = [{j for j in range(81) if j != i and (j // 9 == i // 9 or j % 9 == i % 9 or (j // 27 == i // 27 and j % 9 // 3 == i % 9 // 3))} for i in range(81)]
    n = 0
    def solve():
        nonlocal n
        n += 1
        best = None
        for i, v in enumerate(g):
            if not v:
                c = {1, 2, 3, 4, 5, 6, 7, 8, 9} - {g[p] for p in peers[i]}
                if best is None or len(c) < len(best[1]): best = (i, c)
                if len(c) < 2: break
        if best is None: return True
        i, c = best
        for v in sorted(c):
            g[i] = v
            if solve(): return True
        g[i] = 0
        return False
    return solve(), "".join(map(str, g)), n
print(sudoku("530070000600195000098000060800060003400803001700020006060000280000419005000080079"))
def queens(n):
    def go(r, c, d, e): return 1 if r == n else sum(go(r + 1, c | {k}, d | {r - k}, e | {r + k}) for k in range(n) if k not in c and r - k not in d and r + k not in e)
    return go(0, frozenset(), frozenset(), frozenset())
print([queens(n) for n in range(1, 8)])
def huff(t):
    h = [(t.count(c), c) for c in sorted(set(t))]; heapq.heapify(h); codes = dict.fromkeys(set(t), "")
    while len(h) > 1:
        a, b = heapq.heappop(h), heapq.heappop(h)
        for c in a[1]: codes[c] = "0" + codes[c]
        for c in b[1]: codes[c] = "1" + codes[c]
        heapq.heappush(h, (a[0] + b[0], a[1] + b[1]))
    bits = "".join(codes[c] for c in t); back = {v: k for k, v in codes.items()}; out = cur = ""
    for b in bits:
        cur += b
        if cur in back: out += back[cur]; cur = ""
    return len(bits), out == t
print(huff("the quick brown fox jumps over the lazy dog " * 5))
def bigfact(n):
    d = [1]
    for k in range(2, n + 1):
        carry = 0
        for i in range(len(d)): carry, d[i] = divmod(d[i] * k + carry, 10000)
        while carry: carry, r = divmod(carry, 10000); d.append(r)
    return str(d[-1]) + "".join(f"{x:04d}" for x in d[-2::-1])
f = bigfact(200); print(len(f), f[:20], sum(map(int, f)))
def edit(a, b):
    p = [*range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1): q.append(min(p[j] + 1, q[-1] + 1, p[j - 1] + (x != y)))
        p = q
    return p[-1]
print(edit("kitten", "sitting"), edit("intention" * 9, "execution" * 9))
def det(m):
    m = [r[:] for r in m]; s = 1; prev = 1; n = len(m)
    for k in range(n - 1):
        if m[k][k] == 0:
            for i in range(k + 1, n):
                if m[i][k]: m[k], m[i] = m[i], m[k]; s = -s; break
            else: return 0
        for i in range(k + 1, n):
            for j in range(k + 1, n): m[i][j] = (m[i][j] * m[k][k] - m[i][k] * m[k][j]) // prev
        prev = m[k][k]
    return s * m[-1][-1]
print(det([[(i * j + i + j) % 7 - 3 for j in range(6)] for i in range(6)]), det([[2, 0, 1], [1, 3, 2], [1, 1, 4]]))
class Trie(dict): pass
def trie(ws):
    root = {}
    for w in ws:
        n = root
        for c in w: n = n.setdefault(c, {})
        n["$"] = w
    return root
def look(n, p):
    for c in p:
        if c not in n: return []
        n = n[c]
    out = []; st = [n]
    while st:
        n = st.pop()
        for k in sorted(n, reverse=True): out.append(n[k]) if k == "$" else st.append(n[k])
    return sorted(out)
print(look(trie("car cart care cat dog do".split()), "car"), look(trie(["a"]), "b"))
doc = {"n": [1, -2.5, 1e20, True, None], "s": "q\"\\\n\t/\u00e9", "o": {"": {}, "x": [[], [[]]]}}; j = json.dumps(doc); print(j, json.loads(j) == doc)
print(re.findall(r"\b(\w)(\w*)\2\b", "aa abab xyzyz hello"), re.sub(r"(?i)(cat)|dog", lambda m: "<%s>" % (m.group(1) or "D"), "Cat dog CATdog"), re.fullmatch(r"(a|ab)(c|bcd)(d*)", "abcd").groups())
@functools.lru_cache(maxsize=50)
def paths(r, c): return 1 if not r or not c else paths(r - 1, c) + paths(r, c - 1)
print(paths(12, 12), paths.cache_info().misses > 169)
def mat(a, b, m): return [[sum(x * y for x, y in zip(r, c)) % m for c in zip(*b)] for r in a]
def fibm(n, m):
    r, b = [[1, 0], [0, 1]], [[1, 1], [1, 0]]
    while n:
        if n & 1: r = mat(r, b, m)
        b = mat(b, b, m); n >>= 1
    return r[0][1]
print(fibm(10 ** 15, 1000007), fibm(90, 10 ** 9))
def life(c, n):
    for _ in range(n):
        k = {}
        for x, y in c:
            for i in range(-1, 2):
                for j in range(-1, 2): k[x + i, y + j] = k.get((x + i, y + j), 0) + (1 if i or j else 0)
        c = {p for p, v in k.items() if v == 3 or v == 2 and p in c}
    return len(c), min(c)
print(life({(0, 1), (1, 1), (1, 2), (2, 0), (2, 1)}, 60))
def perms(l): return [[x] + p for i, x in enumerate(l) for p in perms(l[:i] + l[i + 1:])] if l else [[]]
p = perms([1, 2, 3, 4, 5]); print(len(p), p == sorted(p), p[77], len({tuple(x) for x in p}))
seed = 7; h = 0
for i in range(200000):
    seed = seed * 48271 % 2147483647
    h = (h ^ seed) * 31 & 0xFFFFFFFF
    if seed & 7 == 0: h = h >> 3 | (h & 7) << 29
print(seed, h)
