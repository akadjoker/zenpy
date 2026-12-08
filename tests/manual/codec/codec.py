# Compression and encoding toolkit with round-trip checks: RLE, PackBits, LZSS, canonical Huffman, base64, hex
# dumps, CRC-32, Adler-32, LEB128 varints, and a big-integer library on digit lists.
# The same file runs in CPython and in zen; the output must match line by line.

import os


# ---------------------------------------------------------------- deterministic input

class Lcg:
    def __init__(self, seed):
        self.state = seed & 0x7FFFFFFF

    def next(self):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state

    def below(self, n):
        return (self.next() >> 7) % n


WORDS = ["the", "of", "and", "a", "to", "in", "is", "you", "that", "it", "he", "was", "for", "on", "are", "as",
         "with", "his", "they", "at", "be", "this", "have", "from", "or", "one", "had", "by", "word", "but",
         "not", "what", "all", "were", "we", "when", "your", "can", "said", "there", "use", "an", "each",
         "which", "she", "do", "how", "their", "if", "will", "up", "other", "about", "out", "many", "then",
         "them", "these", "so", "some", "her", "would", "make", "like", "him", "into", "time", "has", "look",
         "compression", "window", "symbol", "huffman", "checksum", "entropy", "Zebra", "quartz", "jukebox"]


def corpus_english(rng, size):
    out = []
    n = 0
    sentence = 0
    while n < size:
        w = WORDS[min(rng.below(len(WORDS)), rng.below(len(WORDS)))]
        if sentence == 0:
            w = w[0].upper() + w[1:]
        sentence += 1
        if sentence > 6 + rng.below(9):
            w += "."
            sentence = 0
            if rng.below(5) == 0:
                w += "\n"
        elif rng.below(11) == 0:
            w += ","
        out.append(w)
        n += len(w) + 1
    return " ".join(out)[:size]


def corpus_logs(rng, size):
    users = ["ana", "bruno", "carla", "duarte", "root"]
    actions = ["login ok", "logout", "GET /index.html 200", "GET /api/v1/items 200", "POST /api/v1/cart 201",
               "GET /missing 404", "disk 87% used"]
    lines = []
    n = 0
    t = 0
    while n < size:
        t += 1 + rng.below(40)
        level = ["INFO", "INFO", "INFO", "WARN", "DEBUG"][rng.below(5)]
        line = "2026-12-08 %02d:%02d:%02d %-5s user=%s %s" % (t // 3600 % 24, t // 60 % 60, t % 60, level,
                                                             users[rng.below(5)], actions[rng.below(7)])
        lines.append(line)
        n += len(line) + 1
    return "\n".join(lines)[:size]


def corpus_dna(rng, size):
    out = []
    motif = "GATTACA"
    while len(out) < size:
        if rng.below(6) == 0:
            for c in motif:
                out.append(c)
        else:
            out.append("ACGT"[rng.below(4)])
    return "".join(out[:size])


def corpus_random(rng, size):
    return "".join([chr(32 + rng.below(95)) for i in range(size)])


def corpus_runs(rng, size):
    out = []
    while len(out) < size:
        c = "abcdxyz.-#"[rng.below(10)]
        k = 1 + rng.below(40)
        if rng.below(3) == 0:
            k = 1 + rng.below(3)
        for i in range(k):
            out.append(c)
    return "".join(out[:size])


def corpus_numbers(rng, size):
    rows = []
    n = 0
    i = 0
    while n < size:
        i += 1
        row = "%d,%d.%02d,%d,%s" % (i, rng.below(5000), rng.below(100), rng.below(3) * 1000,
                                    ["yes", "no", "maybe"][rng.below(3)])
        rows.append(row)
        n += len(row) + 1
    return "\n".join(rows)[:size]


def to_bytes(s):
    return [ord(c) for c in s]


def to_text(bs):
    return "".join([chr(b) for b in bs])


# ---------------------------------------------------------------- checksums

CRC_TABLE = []
for _i in range(256):
    _c = _i
    for _k in range(8):
        if _c & 1:
            _c = 0xEDB88320 ^ (_c >> 1)
        else:
            _c = _c >> 1
    CRC_TABLE.append(_c)


def crc32(data, crc=0):
    crc = crc ^ 0xFFFFFFFF
    for b in data:
        crc = CRC_TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


def adler32(data):
    a = 1
    b = 0
    for x in data:
        a = (a + x) % 65521
        b = (b + a) % 65521
    return ((b << 16) | a) & 0xFFFFFFFF


def fnv1a(data):
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- RLE and PackBits

def rle_encode(data):
    out = []
    i = 0
    n = len(data)
    while i < n:
        j = i
        while j < n and data[j] == data[i] and j - i < 255:
            j += 1
        out.append(j - i)
        out.append(data[i])
        i = j
    return out


def rle_decode(enc):
    out = []
    for i in range(0, len(enc), 2):
        out += [enc[i + 1]] * enc[i]
    return out


def packbits_encode(data):
    out = []
    i = 0
    n = len(data)
    while i < n:
        j = i
        while j < n and data[j] == data[i] and j - i < 128:
            j += 1
        run = j - i
        if run >= 3:
            out.append(257 - run)
            out.append(data[i])
            i = j
            continue
        lit = []
        while i < n and len(lit) < 128:
            if i + 2 < n and data[i] == data[i + 1] and data[i] == data[i + 2]:
                break
            lit.append(data[i])
            i += 1
        out.append(len(lit) - 1)
        out += lit
    return out


def packbits_decode(enc):
    out = []
    i = 0
    while i < len(enc):
        h = enc[i]
        i += 1
        if h < 128:
            out += enc[i:i + h + 1]
            i += h + 1
        elif h > 128:
            out += [enc[i]] * (257 - h)
            i += 1
    return out


# ---------------------------------------------------------------- LZSS

WINDOW = 4096
MIN_MATCH = 3
MAX_MATCH = 18


def lzss_tokens(data, chain_limit):
    tokens = []
    heads = {}
    i = 0
    n = len(data)
    while i < n:
        best_len = 0
        best_off = 0
        if i + MIN_MATCH <= n:
            k = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
            cands = heads.get(k)
            if cands is not None:
                tried = 0
                ci = len(cands) - 1
                while ci >= 0 and tried < chain_limit:
                    p = cands[ci]
                    ci -= 1
                    if i - p >= WINDOW:
                        break
                    tried += 1
                    m = 0
                    while m < MAX_MATCH and i + m < n and data[p + m] == data[i + m]:
                        m += 1
                    if m > best_len:
                        best_len = m
                        best_off = i - p
                        if m == MAX_MATCH:
                            break
        if best_len >= MIN_MATCH:
            tokens.append([best_off, best_len])
            step = best_len
        else:
            tokens.append(data[i])
            step = 1
        for q in range(i, i + step):
            if q + MIN_MATCH <= n:
                k = (data[q] << 16) | (data[q + 1] << 8) | data[q + 2]
                if k in heads:
                    heads[k].append(q)
                else:
                    heads[k] = [q]
        i += step
    return tokens


def lzss_pack(tokens):
    out = []
    i = 0
    while i < len(tokens):
        group = tokens[i:i + 8]
        flags = 0
        body = []
        for bit in range(len(group)):
            t = group[bit]
            if isinstance(t, list):
                flags |= 1 << bit
                off = t[0] - 1
                body.append((off >> 4) & 0xFF)
                body.append(((off & 0x0F) << 4) | (t[1] - MIN_MATCH))
            else:
                body.append(t)
        out.append(flags)
        out += body
        i += 8
    return out


def lzss_unpack(enc, size):
    out = []
    i = 0
    while i < len(enc) and len(out) < size:
        flags = enc[i]
        i += 1
        for bit in range(8):
            if len(out) >= size or i >= len(enc):
                break
            if flags & (1 << bit):
                off = ((enc[i] << 4) | (enc[i + 1] >> 4)) + 1
                ln = (enc[i + 1] & 0x0F) + MIN_MATCH
                i += 2
                start = len(out) - off
                for m in range(ln):
                    out.append(out[start + m])
            else:
                out.append(enc[i])
                i += 1
    return out


def token_text(t):
    if isinstance(t, list):
        return "<%d,%d>" % (t[0], t[1])
    if 32 <= t < 127:
        return repr(chr(t))
    return "\\x%02x" % t


# ---------------------------------------------------------------- Huffman

class MinHeap:
    def __init__(self):
        self.items = []

    def push(self, item):
        a = self.items
        a.append(item)
        i = len(a) - 1
        while i > 0:
            p = (i - 1) // 2
            if a[i] < a[p]:
                a[i], a[p] = a[p], a[i]
                i = p
            else:
                break

    def pop(self):
        a = self.items
        top = a[0]
        last = a.pop()
        if a:
            a[0] = last
            i = 0
            n = len(a)
            while True:
                l = 2 * i + 1
                r = l + 1
                m = i
                if l < n and a[l] < a[m]:
                    m = l
                if r < n and a[r] < a[m]:
                    m = r
                if m == i:
                    break
                a[i], a[m] = a[m], a[i]
                i = m
        return top

    def __len__(self):
        return len(self.items)


def huffman_lengths(freq):
    syms = sorted([s for s in freq if freq[s] > 0])
    if not syms:
        return {}
    if len(syms) == 1:
        return {syms[0]: 1}
    heap = MinHeap()
    order = 0
    kids = {}
    for s in syms:
        heap.push([freq[s], order, s])
        order += 1
    while len(heap) > 1:
        a = heap.pop()
        b = heap.pop()
        node = 1000 + order
        kids[node] = [a[2], b[2]]
        heap.push([a[0] + b[0], order, node])
        order += 1
    root = heap.pop()[2]
    lengths = {}
    stack = [[root, 0]]
    while stack:
        item = stack.pop()
        node = item[0]
        depth = item[1]
        if node in kids:
            stack.append([kids[node][0], depth + 1])
            stack.append([kids[node][1], depth + 1])
        else:
            lengths[node] = depth
    return lengths


def canonical_codes(lengths):
    syms = sorted(lengths.keys(), key=lambda s: [lengths[s], s])
    codes = {}
    code = 0
    prev = 0
    for s in syms:
        L = lengths[s]
        code <<= (L - prev)
        codes[s] = code
        code += 1
        prev = L
    return codes


def bits_of(code, n):
    s = ""
    for i in range(n - 1, -1, -1):
        if (code >> i) & 1:
            s += "1"
        else:
            s += "0"
    return s


class BitWriter:
    def __init__(self):
        self.words = []
        self.acc = 0
        self.nbits = 0
        self.total = 0

    def put(self, code, n):
        for i in range(n - 1, -1, -1):
            self.acc = ((self.acc << 1) | ((code >> i) & 1)) & 0xFFFFFFFF
            self.nbits += 1
            self.total += 1
            if self.nbits == 32:
                self.words.append(self.acc)
                self.acc = 0
                self.nbits = 0

    def finish(self):
        if self.nbits:
            self.words.append((self.acc << (32 - self.nbits)) & 0xFFFFFFFF)
            self.acc = 0
            self.nbits = 0
        return self.words


def words_to_bytes(words, nbits):
    out = []
    for w in words:
        out.append((w >> 24) & 0xFF)
        out.append((w >> 16) & 0xFF)
        out.append((w >> 8) & 0xFF)
        out.append(w & 0xFF)
    return out[:(nbits + 7) // 8]


def huffman_encode(data, codes, lengths):
    bw = BitWriter()
    for b in data:
        bw.put(codes[b], lengths[b])
    words = bw.finish()
    return [words, bw.total]


def huffman_decode(words, nbits, lengths, count):
    maxlen = 0
    for s in lengths:
        maxlen = max(maxlen, lengths[s])
    by_len = {}
    for s in sorted(lengths.keys(), key=lambda s: [lengths[s], s]):
        L = lengths[s]
        if L not in by_len:
            by_len[L] = []
        by_len[L].append(s)
    first = {}
    code = 0
    for L in range(1, maxlen + 1):
        first[L] = code
        code = (code + len(by_len.get(L, []))) << 1
    out = []
    pos = 0
    while len(out) < count:
        code = 0
        L = 0
        while True:
            if pos >= nbits:
                raise ValueError("ran out of bits at symbol %d" % len(out))
            bit = (words[pos >> 5] >> (31 - (pos & 31))) & 1
            pos += 1
            code = (code << 1) | bit
            L += 1
            group = by_len.get(L, [])
            idx = code - first[L]
            if 0 <= idx < len(group):
                out.append(group[idx])
                break
            if L > maxlen:
                raise ValueError("bad code")
    return out


def entropy_bits(freq, total):
    import math
    h = 0.0
    for s in sorted(freq):
        p = freq[s] / total
        h -= p * math.log2(p)
    return h


# ---------------------------------------------------------------- base64, hex, varints

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
B64_INDEX = {}
for _i in range(64):
    B64_INDEX[B64[_i]] = _i


def b64encode(data):
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        v = 0
        for b in chunk:
            v = (v << 8) | b
        v <<= 8 * (3 - len(chunk))
        for k in range(4):
            if k <= len(chunk):
                out.append(B64[(v >> (18 - 6 * k)) & 63])
            else:
                out.append("=")
    return "".join(out)


def b64decode(text):
    if len(text) % 4 != 0:
        raise ValueError("base64 length %d is not a multiple of 4" % len(text))
    out = []
    for i in range(0, len(text), 4):
        quad = text[i:i + 4]
        pad = 0
        v = 0
        for k in range(4):
            c = quad[k]
            if c == "=":
                if i + 4 != len(text) or k < 2:
                    raise ValueError("misplaced padding at %d" % (i + k))
                pad += 1
                v <<= 6
            else:
                if pad:
                    raise ValueError("data after padding at %d" % (i + k))
                if c not in B64_INDEX:
                    raise ValueError("bad base64 character %r at %d" % (c, i + k))
                v = (v << 6) | B64_INDEX[c]
        for k in range(3 - pad):
            out.append((v >> (16 - 8 * k)) & 0xFF)
    return out


def hexdump(data, limit):
    lines = []
    for off in range(0, min(len(data), limit), 16):
        row = data[off:off + 16]
        hx = " ".join(["%02x" % b for b in row])
        asc = "".join([chr(b) if 32 <= b < 127 else "." for b in row])
        lines.append("%08x  %-47s  |%s|" % (off, hx, asc))
    return lines


def zigzag(v):
    if v >= 0:
        return v * 2
    return -v * 2 - 1


def unzigzag(z):
    if z & 1:
        return -((z + 1) >> 1)
    return z >> 1


def varint_pack(values):
    out = []
    for v in values:
        z = zigzag(v)
        while True:
            b = z & 0x7F
            z >>= 7
            if z:
                out.append(b | 0x80)
            else:
                out.append(b)
                break
    return out


def varint_unpack(data):
    out = []
    z = 0
    shift = 0
    for b in data:
        z |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            out.append(unzigzag(z))
            z = 0
            shift = 0
    return out


# ---------------------------------------------------------------- big integers on digit lists

BASE = 10000


def trim(d):
    while d and d[-1] == 0:
        d.pop()
    return d


def cmp_mag(a, b):
    if len(a) != len(b):
        if len(a) < len(b):
            return -1
        return 1
    for i in range(len(a) - 1, -1, -1):
        if a[i] != b[i]:
            if a[i] < b[i]:
                return -1
            return 1
    return 0


def add_mag(a, b):
    out = []
    carry = 0
    for i in range(max(len(a), len(b))):
        s = carry
        if i < len(a):
            s += a[i]
        if i < len(b):
            s += b[i]
        out.append(s % BASE)
        carry = s // BASE
    if carry:
        out.append(carry)
    return out


def sub_mag(a, b):
    out = []
    borrow = 0
    for i in range(len(a)):
        s = a[i] - borrow
        if i < len(b):
            s -= b[i]
        if s < 0:
            s += BASE
            borrow = 1
        else:
            borrow = 0
        out.append(s)
    return trim(out)


def mul_mag(a, b):
    if not a or not b:
        return []
    out = [0] * (len(a) + len(b))
    for i in range(len(a)):
        carry = 0
        ai = a[i]
        for j in range(len(b)):
            t = out[i + j] + ai * b[j] + carry
            out[i + j] = t % BASE
            carry = t // BASE
        k = i + len(b)
        while carry:
            t = out[k] + carry
            out[k] = t % BASE
            carry = t // BASE
            k += 1
    return trim(out)


def mul_small_mag(a, m):
    out = []
    carry = 0
    for x in a:
        t = x * m + carry
        out.append(t % BASE)
        carry = t // BASE
    while carry:
        out.append(carry % BASE)
        carry //= BASE
    return trim(out)


def divmod_small_mag(a, m):
    out = [0] * len(a)
    rem = 0
    for i in range(len(a) - 1, -1, -1):
        cur = rem * BASE + a[i]
        out[i] = cur // m
        rem = cur % m
    return [trim(out), rem]


class Big:
    def __init__(self, digits, neg):
        self.d = trim(digits)
        self.neg = neg and len(self.d) > 0

    def is_zero(self):
        return len(self.d) == 0

    def __add__(self, other):
        other = big(other)
        if self.neg == other.neg:
            return Big(add_mag(self.d, other.d), self.neg)
        c = cmp_mag(self.d, other.d)
        if c == 0:
            return Big([], False)
        if c > 0:
            return Big(sub_mag(self.d, other.d), self.neg)
        return Big(sub_mag(other.d, self.d), other.neg)

    def __neg__(self):
        return Big(list(self.d), not self.neg)

    def __sub__(self, other):
        return self + (-big(other))

    def __mul__(self, other):
        other = big(other)
        return Big(mul_mag(self.d, other.d), self.neg != other.neg)

    def __eq__(self, other):
        other = big(other)
        return self.neg == other.neg and self.d == other.d

    def __lt__(self, other):
        other = big(other)
        if self.neg != other.neg:
            return self.neg
        c = cmp_mag(self.d, other.d)
        if self.neg:
            return c > 0
        return c < 0

    def divmod_big(self, other):
        # floor division on magnitudes (both operands non-negative here)
        other = big(other)
        if other.is_zero():
            raise ZeroDivisionError("big division by zero")
        if self.neg or other.neg:
            raise ValueError("divmod_big takes non-negative numbers")
        if cmp_mag(self.d, other.d) < 0:
            return [Big([], False), Big(list(self.d), False)]
        if len(other.d) == 1:
            r = divmod_small_mag(self.d, other.d[0])
            return [Big(r[0], False), Big([r[1]], False)]
        q = [0] * len(self.d)
        rem = []
        for i in range(len(self.d) - 1, -1, -1):
            rem = trim([self.d[i]] + rem)
            lo = 0
            hi = BASE - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if cmp_mag(mul_small_mag(other.d, mid), rem) <= 0:
                    lo = mid
                else:
                    hi = mid - 1
            q[i] = lo
            if lo:
                rem = sub_mag(rem, mul_small_mag(other.d, lo))
        return [Big(q, False), Big(rem, False)]

    def __floordiv__(self, other):
        return self.divmod_big(other)[0]

    def __mod__(self, other):
        return self.divmod_big(other)[1]

    def __pow__(self, e):
        result = Big([1], False)
        base = self
        while e > 0:
            if e & 1:
                result = result * base
            base = base * base
            e >>= 1
        return result

    def __str__(self):
        if not self.d:
            return "0"
        s = str(self.d[-1])
        for i in range(len(self.d) - 2, -1, -1):
            s += "%04d" % self.d[i]
        if self.neg:
            return "-" + s
        return s

    def __repr__(self):
        return "Big(" + str(self) + ")"

    def hex(self):
        if not self.d:
            return "0x0"
        parts = []
        mag = list(self.d)
        while mag:
            r = divmod_small_mag(mag, 65536)
            parts.append(r[1])
            mag = r[0]
        s = "%x" % parts[-1]
        for i in range(len(parts) - 2, -1, -1):
            s += "%04x" % parts[i]
        if self.neg:
            return "-0x" + s
        return "0x" + s

    def digit_sum(self):
        total = 0
        for c in str(self):
            if c != "-":
                total += ord(c) - 48
        return total

    def ndigits(self):
        return len(str(self).lstrip("-"))


def big(v):
    if isinstance(v, Big):
        return v
    neg = v < 0
    v = abs(v)
    d = []
    while v:
        d.append(v % BASE)
        v //= BASE
    return Big(d, neg)


def big_from_str(s):
    neg = s.startswith("-")
    s = s.lstrip("-")
    d = []
    end = len(s)
    while end > 0:
        start = max(0, end - 4)
        d.append(int(s[start:end]))
        end = start
    return Big(d, neg)


def big_gcd(a, b):
    while not b.is_zero():
        a, b = b, a % b
    return a


def big_isqrt(n):
    x = big(1) * (big(10) ** ((n.ndigits() + 1) // 2))
    while True:
        y = (x + n // x) // 2
        if not (y < x):
            return x
        x = y


def short(s, keep):
    if len(s) <= 2 * keep + 3:
        return s
    return s[:keep] + "..." + s[-keep:] + " (%d chars)" % len(s)


# ---------------------------------------------------------------- container with validation

class CorruptError(ValueError):
    def __init__(self, what, pos):
        ValueError.__init__(self, "%s at byte %d" % (what, pos))
        self.what = what
        self.pos = pos


MAGIC = [0x5A, 0x43, 0x31]


def u32(v):
    return [(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF]


def read_u32(data, pos):
    if pos + 4 > len(data):
        raise CorruptError("truncated u32", pos)
    return (data[pos] << 24) | (data[pos + 1] << 16) | (data[pos + 2] << 8) | data[pos + 3]


def read_varint(data, pos):
    z = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise CorruptError("truncated varint", pos)
        b = data[pos]
        pos += 1
        z |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            return [unzigzag(z), pos]
        if shift > 56:
            raise CorruptError("varint too long", pos)


def container_pack(data):
    payload = lzss_pack(lzss_tokens(data, 16))
    return MAGIC + varint_pack([len(data), len(payload)]) + u32(crc32(data)) + payload + u32(adler32(payload))


def container_unpack(blob):
    if blob[:3] != MAGIC:
        raise CorruptError("bad magic", 0)
    r = read_varint(blob, 3)
    size = r[0]
    r = read_varint(blob, r[1])
    plen = r[0]
    pos = r[1]
    if size < 0 or plen < 0 or size > 1 << 20:
        raise CorruptError("bad length", pos)
    want = read_u32(blob, pos)
    pos += 4
    if pos + plen + 4 != len(blob):
        raise CorruptError("length mismatch %d vs %d" % (pos + plen + 4, len(blob)), pos)
    payload = blob[pos:pos + plen]
    if adler32(payload) != read_u32(blob, pos + plen):
        raise CorruptError("payload adler32 mismatch", pos + plen)
    try:
        data = lzss_unpack(payload, size)
    except IndexError:
        raise CorruptError("match points outside output", pos)
    if len(data) != size:
        raise CorruptError("short output %d of %d" % (len(data), size), pos)
    if crc32(data) != want:
        raise CorruptError("crc32 mismatch %08x != %08x" % (crc32(data), want), pos)
    return data


def bit_stream(words, nbits):
    for pos in range(nbits):
        yield (words[pos >> 5] >> (31 - (pos & 31))) & 1


def huffman_decode_gen(words, nbits, codes, lengths, count):
    table = {}
    for s in codes:
        table[bits_of(codes[s], lengths[s])] = s
    out = []
    cur = ""
    for bit in bit_stream(words, nbits):
        cur += "1" if bit else "0"
        if cur in table:
            out.append(table[cur])
            cur = ""
            if len(out) == count:
                break
    return out


def demo_container():
    section("container, corruption and generators")
    rng = Lcg(4242)
    text = corpus_logs(rng, 900)
    data = to_bytes(text)
    blob = container_pack(data)
    print("container %d bytes for %d, header %s" % (len(blob), len(data), " ".join(["%02x" % b for b in blob[:12]])))
    print("unpacks ok:", container_unpack(blob) == data)
    pstart = len(blob) - 4 - len(lzss_pack(lzss_tokens(data, 16)))
    kinds = {}
    for trial in range(60):
        bad = list(blob)
        mode = trial % 5
        if mode == 0:
            p = rng.below(len(bad))
            bad[p] ^= 1 << rng.below(8)
        elif mode == 1:
            bad = bad[:rng.below(len(bad))]
        elif mode == 2:
            p = rng.below(len(bad))
            bad = bad[:p] + [rng.below(256)] + bad[p:]
        elif mode == 3:
            p = 3 + rng.below(3)
            bad[p] = 0xFF
        else:
            p = pstart + rng.below(len(bad) - 4 - pstart)
            bad[p] = (bad[p] + 1 + rng.below(255)) & 0xFF
            bad = bad[:len(bad) - 4] + u32(adler32(bad[pstart:len(bad) - 4]))
        try:
            out = container_unpack(bad)
            what = "accepted" if out == data else "WRONG DATA ACCEPTED"
        except CorruptError as e:
            what = e.what.split(" ")[0] + " " + e.what.split(" ")[1]
            if trial < 15 or mode == 4:
                print("  trial %2d mode %d: %s" % (trial, mode, e))
        except ValueError as e:
            what = "ValueError"
        kinds[what] = kinds.get(what, 0) + 1
    for k in sorted(kinds):
        print("  %-28s %d" % (k, kinds[k]))
    freq = {}
    for b in data:
        freq[b] = freq.get(b, 0) + 1
    lengths = huffman_lengths(freq)
    codes = canonical_codes(lengths)
    enc = huffman_encode(data, codes, lengths)
    g = huffman_decode_gen(enc[0], enc[1], codes, lengths, len(data))
    print("generator decode equals table decode:", g == huffman_decode(enc[0], enc[1], lengths, len(data)),
          "bits", enc[1], "ones", sum(bit_stream(enc[0], enc[1])))
    first = []
    for bit in bit_stream(enc[0], enc[1]):
        first.append(str(bit))
        if len(first) == 48:
            break
    print("first bits", "".join(first))
    deltas = [data[i] - data[i - 1] for i in range(1, 40)]
    # "%x" % negative prints the 64-bit two's complement in zen (bug), format() is right in both
    print("signed hex deltas:", " ".join([format(d, "x") for d in deltas]))
    print("hex via format:", " ".join([format(d, "+04x") for d in deltas[:12]]), "| %s" % hex(-sum(deltas)))


# ---------------------------------------------------------------- demos

def section(title):
    print("")
    print("=" * 6 + " " + title + " " + "=" * (62 - len(title)))


def ratio(a, b):
    if b == 0:
        return "  n/a"
    return "%.3f" % (a / b)


def demo_checksums():
    section("checksums")
    vectors = ["", "a", "abc", "123456789", "Wikipedia", "The quick brown fox jumps over the lazy dog",
               "message digest", "a" * 1000]
    for v in vectors:
        data = to_bytes(v)
        print("%-46s crc32 %08x adler32 %08x fnv1a %08x" % (short(repr(v), 18), crc32(data), adler32(data),
                                                           fnv1a(data)))
    data = []
    for i in range(8):
        data += [0, 1, 2, 255]
    print("%-46s crc32 %08x adler32 %08x fnv1a %08x" % ("[0, 1, 2, 255] * 8", crc32(data), adler32(data),
                                                       fnv1a(data)))
    data = to_bytes("The quick brown fox jumps over the lazy dog")
    part = crc32(data[:10])
    print("incremental crc32 %08x == %08x" % (crc32(data[10:], part), crc32(data)))
    print("table[1]=%08x table[128]=%08x table[255]=%08x" % (CRC_TABLE[1], CRC_TABLE[128], CRC_TABLE[255]))


def demo_base64():
    section("base64 and hex")
    for s in ["", "f", "fo", "foo", "foob", "fooba", "foobar", "Man", "any carnal pleas", "any carnal pleasure."]:
        e = b64encode(to_bytes(s))
        back = to_text(b64decode(e))
        print("%-22r -> %-30s %s" % (s, e, "ok" if back == s else "FAIL"))
    allb = list(range(256))
    e = b64encode(allb)
    print("all 256 bytes:", short(e, 24), "len", len(e), "round trip", b64decode(e) == allb)
    for bad in ["abc", "ab=c", "a===", "ab!d", "Zm9v=Zm9v", "Zg==Zg=="]:
        try:
            print("%-10s decoded %r" % (bad, b64decode(bad)))
        except ValueError as e:
            print("%-10s ValueError: %s" % (bad, e))
    for line in hexdump(allb[200:] + to_bytes("Hello, hexdump!\n\tTabs & such."), 200):
        print(line)


def demo_varints():
    section("zigzag LEB128 varints")
    vals = [0, 1, -1, 63, -64, 64, 127, 128, 300, -300, 16383, 16384, 2 ** 31 - 1, -2 ** 31, 2 ** 40 + 5,
            -(2 ** 52), 2 ** 61, -(2 ** 61)]
    enc = varint_pack(vals)
    print("bytes", len(enc), "for", len(vals), "values")
    pos = 0
    for v in vals:
        one = varint_pack([v])
        print("%22d zigzag %-20d %s" % (v, zigzag(v), " ".join(["%02x" % b for b in one])))
        pos += len(one)
    print("round trip", varint_unpack(enc) == vals, "consumed", pos)
    rng = Lcg(99)
    series = []
    x = 1000
    for i in range(200):
        x += rng.below(41) - 20
        series.append(x)
    deltas = [series[0]] + [series[i] - series[i - 1] for i in range(1, len(series))]
    enc = varint_pack(deltas)
    back = varint_unpack(enc)
    acc = 0
    rebuilt = []
    for d in back:
        acc += d
        rebuilt.append(acc)
    print("delta series: %d values -> %d bytes (%s), ok %s, crc %08x" % (len(series), len(enc),
                                                                        ratio(len(enc), 8 * len(series)),
                                                                        rebuilt == series, crc32(enc)))


def huffman_report(name, data, verbose):
    freq = {}
    for b in data:
        freq[b] = freq.get(b, 0) + 1
    lengths = huffman_lengths(freq)
    codes = canonical_codes(lengths)
    enc = huffman_encode(data, codes, lengths)
    words = enc[0]
    nbits = enc[1]
    back = huffman_decode(words, nbits, lengths, len(data))
    packed = words_to_bytes(words, nbits)
    h = 0.0
    if data:
        h = entropy_bits(freq, len(data))
    avg = 0.0
    if data:
        avg = nbits / len(data)
    print("  huffman %-8s syms %3d bits %6d bytes %5d avg %.4f entropy %.4f ok %s crc %08x" % (
        name, len(lengths), nbits, len(packed), avg, h, back == data, crc32(packed)))
    if verbose:
        syms = sorted(lengths.keys(), key=lambda s: [lengths[s], s])
        for s in syms[:14]:
            print("     %-6s freq %5d len %2d code %s" % (token_text(s), freq[s], lengths[s],
                                                          bits_of(codes[s], lengths[s])))
        if len(syms) > 14:
            print("     ... %d more, longest %d bits" % (len(syms) - 14, lengths[syms[-1]]))
        print("     first words:", " ".join(["%08x" % w for w in words[:6]]))
        kraft = 0.0
        for s in lengths:
            kraft += 2.0 ** -lengths[s]
        print("     kraft sum %r" % kraft)
    return len(packed)


def demo_corpora(scale):
    section("corpora")
    rng = Lcg(20261208)
    corpora = [["english", corpus_english(rng, 3000 * scale)], ["logs", corpus_logs(rng, 2500 * scale)],
               ["dna", corpus_dna(rng, 2000 * scale)], ["random", corpus_random(rng, 1500 * scale)],
               ["runs", corpus_runs(rng, 2000 * scale)], ["numbers", corpus_numbers(rng, 1800 * scale)],
               ["empty", ""], ["one", "x"], ["two", "ab"], ["same", "q" * 300], ["abcabc", "abc" * 40]]
    totals = [0, 0, 0, 0, 0]
    for item in corpora:
        name = item[0]
        text = item[1]
        data = to_bytes(text)
        print("")
        print("%s: %d bytes crc %08x adler %08x first %s" % (name, len(data), crc32(data), adler32(data),
                                                            repr(text[:40])))
        rle = rle_encode(data)
        pb = packbits_encode(data)
        ok_rle = rle_decode(rle) == data
        ok_pb = packbits_decode(pb) == data
        print("  rle      %6d bytes ratio %s ok %s | packbits %6d ratio %s ok %s" % (
            len(rle), ratio(len(rle), len(data)), ok_rle, len(pb), ratio(len(pb), len(data)), ok_pb))
        toks = lzss_tokens(data, 24)
        packed = lzss_pack(toks)
        back = lzss_unpack(packed, len(data))
        nmatch = 0
        covered = 0
        longest = 0
        for t in toks:
            if isinstance(t, list):
                nmatch += 1
                covered += t[1]
                longest = max(longest, t[1])
        print("  lzss     %6d bytes ratio %s ok %s tokens %d matches %d covering %d longest %d crc %08x" % (
            len(packed), ratio(len(packed), len(data)), back == data, len(toks), nmatch, covered, longest,
            crc32(packed)))
        print("    first tokens:", " ".join([token_text(t) for t in toks[:12]]))
        hs = huffman_report("raw", data, name in ["english", "dna", "two", "same"])
        hl = huffman_report("lzss", packed, name == "logs")
        b64 = b64encode(packed)
        print("  base64 of lzss: %d chars, %s, back ok %s" % (len(b64), short(b64, 20), b64decode(b64) == packed))
        if name in ["logs", "runs"]:
            for line in hexdump(packed, 48):
                print("   ", line)
        totals[0] += len(data)
        totals[1] += len(rle)
        totals[2] += len(packed)
        totals[3] += hs
        totals[4] += hl
    print("")
    print("totals: input %d rle %d lzss %d huffman %d lzss+huffman %d" % (totals[0], totals[1], totals[2],
                                                                         totals[3], totals[4]))
    print("overall ratios: rle %s lzss %s huffman %s both %s" % (ratio(totals[1], totals[0]),
                                                                ratio(totals[2], totals[0]),
                                                                ratio(totals[3], totals[0]),
                                                                ratio(totals[4], totals[0])))
    for limit in [1, 4, 64]:
        data = to_bytes(corpora[1][1])
        packed = lzss_pack(lzss_tokens(data, limit))
        print("chain limit %2d: logs -> %d bytes (%.3f)" % (limit, len(packed), len(packed) / len(data)))


def demo_bigint():
    section("big integers")
    two200 = big(2) ** 200
    print("2**200 =", two200)
    print("2**200 hex", two200.hex(), "digits", two200.ndigits(), "digit sum", two200.digit_sum())
    f = big(1)
    for i in range(1, 61):
        f = f * i
        if i in [10, 20, 21, 25, 40, 60]:
            print("%2d! = %s" % (i, f))
    print("60! hex", f.hex())
    print("60! digit sum", f.digit_sum(), "trailing zeros", len(str(f)) - len(str(f).rstrip("0")))
    a = big(0)
    b = big(1)
    fibs = {}
    for i in range(1, 301):
        a, b = b, a + b
        if i in [1, 2, 10, 50, 90, 92, 93, 100, 200, 300]:
            fibs[i] = a
            print("fib(%3d) = %s" % (i, a))
    print("fib(300) hex", fibs[300].hex())
    g = big_gcd(fibs[300], fibs[200])
    print("gcd(fib300, fib200) =", g, "== fib(100):", g == fibs[100])
    q = f // fibs[200]
    r = f % fibs[200]
    print("60! // fib(200) =", q)
    print("60! %  fib(200) =", r)
    print("check q*d + r == n:", q * fibs[200] + r == f, "r < d:", r < fibs[200])
    print("100!/98! =", (big(1) * 100 * 99 * 98 * 97) // (big(98) * 97))
    n = big(2) * (big(10) ** 60)
    s = big_isqrt(n)
    print("isqrt(2e60) =", s, "check", s * s < n + 1, n < (s + 1) * (s + 1))
    x = big_from_str("-123456789012345678901234567890")
    y = big_from_str("987654321098765432109876543210")
    print("x+y =", x + y)
    print("x-y =", x - y)
    print("y-x =", y - x)
    print("x*y =", x * y)
    print("y//12345 =", y // 12345, "y%12345 =", y % 12345)
    print("3**100 =", big(3) ** 100)
    print("7**77 hex =", (big(7) ** 77).hex())
    vals = [big(5) ** 30, big(-3) ** 41, big(2) ** 64, -(big(2) ** 64), big(0), big(10) ** 19, big(123456789)]
    vals.sort()
    print("sorted:", " ".join([str(v) for v in vals]))
    acc = big(0)
    for v in vals:
        acc += v
    print("sum of sorted:", acc)
    mixed = big(2) ** 62 - 1
    print("2**62-1 big %s native %d equal %s" % (mixed, 2 ** 62 - 1, str(mixed) == str(2 ** 62 - 1)))
    rng = Lcg(31337)
    bad = 0
    for t in range(40):
        da = "".join([str(rng.below(10)) for i in range(1 + rng.below(40))])
        db = "".join([str(rng.below(10)) for i in range(1 + rng.below(25))])
        ba = big_from_str(da)
        bb = big_from_str(db)
        if bb.is_zero():
            bb = big(7)
        qr = ba.divmod_big(bb)
        if not (qr[0] * bb + qr[1] == ba and qr[1] < bb):
            bad += 1
        if (ba + bb) - bb != ba or (ba * bb) // bb != ba:
            bad += 1
        if t % 8 == 0:
            print("  %s / %s = %s r %s" % (short(str(ba), 10), short(str(bb), 10), short(str(qr[0]), 10),
                                           short(str(qr[1]), 10)))
    print("random divmod checks failed:", bad)


def main():
    scale = 1
    arg = os.getenv("CODEC_SCALE")
    if arg:
        scale = int(arg)
    demo_checksums()
    demo_base64()
    demo_varints()
    demo_corpora(scale)
    demo_container()
    demo_bigint()


main()
