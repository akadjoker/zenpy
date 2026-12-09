# cas.py: a small computer algebra system, diffed line by line against CPython.
# Exact fractions, polynomials over the rationals, symbolic expressions (parse, simplify, print,
# differentiate, expand, substitute, evaluate), and matrices of fractions. Everything is plain Python 3.
import math
import os


class CasError(Exception):
    pass


class ParseError(CasError):
    def __init__(self, msg, pos):
        super().__init__("%s at column %d" % (msg, pos))
        self.pos = pos


class EvalError(CasError):
    pass


# Numerators and denominators stay below 2**30, so every product two of them make fits in 64 bits.
LIMIT = 1 << 30


def igcd(a, b):
    a = abs(a)
    b = abs(b)
    while b:
        a, b = b, a % b
    return a


def check_size(n):
    if n >= LIMIT or n <= -LIMIT:
        raise OverflowError("coefficient too large (%d digits)" % len(str(abs(n))))
    return n


# --------------------------------------------------------------------------------------------
# Fractions
# --------------------------------------------------------------------------------------------

class Frac:
    def __init__(self, n, d=1):
        if d == 0:
            raise ZeroDivisionError("fraction with a zero denominator")
        if d < 0:
            n = -n
            d = -d
        g = igcd(n, d)
        if g > 1:
            n //= g
            d //= g
        self.n = check_size(n)
        self.d = check_size(d)

    def is_int(self):
        return self.d == 1

    def __add__(self, o):
        o = as_frac(o)
        return Frac(self.n * o.d + o.n * self.d, self.d * o.d)

    def __radd__(self, o):
        return as_frac(o) + self

    def __sub__(self, o):
        o = as_frac(o)
        return Frac(self.n * o.d - o.n * self.d, self.d * o.d)

    def __rsub__(self, o):
        return as_frac(o) - self

    def __mul__(self, o):
        o = as_frac(o)
        g1 = igcd(self.n, o.d)
        g2 = igcd(o.n, self.d)
        if g1 == 0:
            g1 = 1
        if g2 == 0:
            g2 = 1
        return Frac((self.n // g1) * (o.n // g2), (self.d // g2) * (o.d // g1))

    def __rmul__(self, o):
        return as_frac(o) * self

    def __truediv__(self, o):
        o = as_frac(o)
        if o.n == 0:
            raise ZeroDivisionError("division of %s by zero" % self)
        return self * Frac(o.d, o.n)

    def __neg__(self):
        return Frac(-self.n, self.d)

    def __abs__(self):
        return Frac(abs(self.n), self.d)

    def __pow__(self, k):
        if not isinstance(k, int):
            raise TypeError("a fraction takes an integer power, not %s" % type(k).__name__)
        if k < 0:
            if self.n == 0:
                raise ZeroDivisionError("0 to a negative power")
            return Frac(self.d, self.n) ** (-k)
        result = Frac(1)
        base = self
        while k:
            if k & 1:
                result = result * base
            k >>= 1
            if k:
                base = base * base
        return result

    def __eq__(self, o):
        if isinstance(o, int):
            return self.d == 1 and self.n == o
        if isinstance(o, Frac):
            return self.n == o.n and self.d == o.d
        return False

    def __hash__(self):
        if self.d == 1:
            return hash(self.n)
        return hash((self.n, self.d))

    def __lt__(self, o):
        o = as_frac(o)
        return self.n * o.d < o.n * self.d

    def __le__(self, o):
        o = as_frac(o)
        return self.n * o.d <= o.n * self.d

    def __gt__(self, o):
        o = as_frac(o)
        return self.n * o.d > o.n * self.d

    def __ge__(self, o):
        o = as_frac(o)
        return self.n * o.d >= o.n * self.d

    def __bool__(self):
        return self.n != 0

    def to_float(self):
        return self.n / self.d

    def floor(self):
        return self.n // self.d

    def __str__(self):
        if self.d == 1:
            return str(self.n)
        return "%d/%d" % (self.n, self.d)

    def __repr__(self):
        return "Frac(%d, %d)" % (self.n, self.d)


def frac_parse(text):
    text = text.strip()
    if "/" in text:
        a, b = text.split("/")
        return Frac(int(a), int(b))
    if "." in text:
        whole, frac = text.split(".")
        scale = 10 ** len(frac)
        sign = -1 if whole.startswith("-") else 1
        return Frac(int(whole or "0") * scale + sign * int(frac or "0"), scale)
    return Frac(int(text))


def as_frac(v):
    if isinstance(v, Frac):
        return v
    if isinstance(v, int):
        return Frac(v)
    raise TypeError("cannot use %s as a fraction" % type(v).__name__)


ZERO = Frac(0)
ONE = Frac(1)


# --------------------------------------------------------------------------------------------
# Polynomials over the rationals, coefficients from the constant term up
# --------------------------------------------------------------------------------------------

class Poly:
    def __init__(self, coeffs):
        cs = []
        for c in coeffs:
            cs.append(as_frac(c))
        while cs and cs[-1] == 0:
            cs.pop()
        self.cs = cs

    def degree(self):
        return len(self.cs) - 1

    def lead(self):
        if self.cs:
            return self.cs[-1]
        return ZERO

    def __len__(self):
        return len(self.cs)

    def __getitem__(self, i):
        if 0 <= i < len(self.cs):
            return self.cs[i]
        return ZERO

    def __iter__(self):
        for c in self.cs:
            yield c

    def __bool__(self):
        return len(self.cs) > 0

    def __eq__(self, o):
        if isinstance(o, int):
            o = Poly([o])
        if not isinstance(o, Poly):
            return False
        return self.cs == o.cs

    def __hash__(self):
        return hash(tuple((c.n, c.d) for c in self.cs))

    def __neg__(self):
        return Poly([-c for c in self.cs])

    def __add__(self, o):
        if not isinstance(o, Poly):
            o = Poly([o])
        n = max(len(self.cs), len(o.cs))
        return Poly([self[i] + o[i] for i in range(n)])

    def __radd__(self, o):
        return self + o

    def __sub__(self, o):
        if not isinstance(o, Poly):
            o = Poly([o])
        return self + (-o)

    def __rsub__(self, o):
        return Poly([o]) - self

    def __mul__(self, o):
        if not isinstance(o, Poly):
            o = as_frac(o)
            return Poly([c * o for c in self.cs])
        if not self.cs or not o.cs:
            return Poly([])
        out = [ZERO] * (len(self.cs) + len(o.cs) - 1)
        for i, a in enumerate(self.cs):
            if a == 0:
                continue
            for j, b in enumerate(o.cs):
                out[i + j] = out[i + j] + a * b
        return Poly(out)

    def __rmul__(self, o):
        return self * o

    def __pow__(self, k):
        r = Poly([1])
        for _ in range(k):
            r = r * self
        return r

    def divmod(self, o):
        if not o.cs:
            raise ZeroDivisionError("polynomial division by zero")
        q = [ZERO] * max(1, len(self.cs) - len(o.cs) + 1)
        r = list(self.cs)
        lead = o.lead()
        while len(r) >= len(o.cs) and r:
            shift = len(r) - len(o.cs)
            f = r[-1] / lead
            q[shift] = f
            for i, c in enumerate(o.cs):
                r[shift + i] = r[shift + i] - f * c
            while r and r[-1] == 0:
                r.pop()
        return Poly(q), Poly(r)

    def __floordiv__(self, o):
        return self.divmod(o)[0]

    def __mod__(self, o):
        return self.divmod(o)[1]

    def eval(self, x):
        acc = ZERO
        for c in reversed(self.cs):
            acc = acc * x + c
        return acc

    def eval_float(self, x):
        acc = 0.0
        for c in reversed(self.cs):
            acc = acc * x + c.to_float()
        return acc

    def deriv(self):
        return Poly([self.cs[i] * i for i in range(1, len(self.cs))])

    def monic(self):
        if not self.cs:
            return self
        return self * (ONE / self.lead())

    def compose(self, inner):
        acc = Poly([])
        for c in reversed(self.cs):
            acc = acc * inner + c
        return acc


    def __str__(self):
        if not self.cs:
            return "0"
        parts = []
        for k in range(len(self.cs) - 1, -1, -1):
            c = self.cs[k]
            if c == 0:
                continue
            neg = c < 0
            a = c.__abs__()
            if k == 0:
                body = str(a)
            else:
                mono = "x" if k == 1 else "x^%d" % k
                body = mono if a == 1 else "%s %s" % (a, mono)
            if not parts:
                parts.append("-" + body if neg else body)
            else:
                parts.append(("- " if neg else "+ ") + body)
        return " ".join(parts)

    def __repr__(self):
        return "Poly([%s])" % ", ".join(map(str, self.cs))


def poly_from_roots(roots):
    p = Poly([1])
    for r in roots:
        p = p * Poly([-as_frac(r), 1])
    return p


def poly_x():
    return Poly([0, 1])


def poly_gcd(a, b):
    while b:
        a, b = b, a % b
    return a.monic()


def squarefree(f):
    """Yun's algorithm: [(factor, multiplicity)] with monic, squarefree, pairwise coprime factors."""
    f = f.monic()
    out = []
    if f.degree() < 1:
        return out
    fp = f.deriv()
    a0 = poly_gcd(f, fp)
    b = f // a0
    c = fp // a0
    d = c - b.deriv()
    i = 1
    while b.degree() > 0:
        a = poly_gcd(b, d)
        b = b // a
        c = d // a
        d = c - b.deriv()
        if a.degree() > 0:
            out.append((a, i))
        i += 1
    return out


def lcm(a, b):
    return check_size(a // igcd(a, b) * b)


def divisors(n):
    n = abs(n)
    small = []
    large = []
    i = 1
    while i * i <= n:
        if n % i == 0:
            small.append(i)
            if i * i != n:
                large.append(n // i)
        i += 1
    return small + large[::-1]


def rational_roots(p):
    if p.degree() < 1:
        return []
    l = 1
    for c in p:
        l = lcm(l, c.d)
    ints = [(c * l).n for c in p]
    roots = []
    while ints and ints[0] == 0:
        roots.append(ZERO)
        ints = ints[1:]
    if len(ints) < 2:
        return roots
    found = []
    for num in divisors(ints[0]):
        for den in divisors(ints[-1]):
            for sign in (1, -1):
                cand = Frac(sign * num, den)
                if cand in found:
                    continue
                try:
                    if Poly(ints).eval(cand) == 0:
                        found.append(cand)
                except OverflowError:
                    pass
    roots.extend(found)
    return sorted(roots)


def sturm_chain(p):
    chain = [p, p.deriv()]
    while chain[-1].degree() > 0:
        r = -(chain[-2] % chain[-1])
        if not r:
            break
        chain.append(r)
    return chain


def sign_changes(chain, x):
    signs = []
    for q in chain:
        v = q.eval(x)
        if v != 0:
            signs.append(1 if v > 0 else -1)
    return sum(1 for i in range(1, len(signs)) if signs[i] != signs[i - 1])


def count_real_roots(p, a, b):
    chain = sturm_chain(p)
    return sign_changes(chain, a) - sign_changes(chain, b)


def interpolate(points):
    total = Poly([])
    for i, (xi, yi) in enumerate(points):
        term = Poly([yi])
        for j, (xj, _) in enumerate(points):
            if i != j:
                term = term * Poly([-xj, 1]) * (ONE / (as_frac(xi) - xj))
        total = total + term
    return total


# --------------------------------------------------------------------------------------------
# Symbolic expressions. Every node is built through make_add / make_mul / make_pow / make_fn,
# which keep it in one canonical form, so == on the structure is equality of the expressions.
# --------------------------------------------------------------------------------------------

class Expr:
    def key(self):
        raise NotImplementedError("key")

    def __eq__(self, o):
        return isinstance(o, Expr) and self.key() == o.key()

    def __hash__(self):
        return hash(self.key())

    def __str__(self):
        return fmt(self, 0)

    def __repr__(self):
        return "Expr(%s)" % fmt(self, 0)

    def children(self):
        return []

    def walk(self):
        yield self
        for c in self.children():
            for n in c.walk():
                yield n

    def size(self):
        n = 0
        for _ in self.walk():
            n += 1
        return n

    def __add__(self, o):
        return make_add([self, lift(o)])

    def __radd__(self, o):
        return make_add([lift(o), self])

    def __sub__(self, o):
        return make_add([self, make_mul([NEG_ONE, lift(o)])])

    def __rsub__(self, o):
        return make_add([lift(o), make_mul([NEG_ONE, self])])

    def __mul__(self, o):
        return make_mul([self, lift(o)])

    def __rmul__(self, o):
        return make_mul([lift(o), self])

    def __truediv__(self, o):
        return make_mul([self, make_pow(lift(o), NEG_ONE)])

    def __neg__(self):
        return make_mul([NEG_ONE, self])

    def __pow__(self, o):
        return make_pow(self, lift(o))


class Num(Expr):
    def __init__(self, v):
        self.v = as_frac(v)

    def key(self):
        return "N" + str(self.v)


class Sym(Expr):
    def __init__(self, name):
        self.name = name

    def key(self):
        return "S" + self.name


class Add(Expr):
    def __init__(self, terms):
        self.terms = terms

    def key(self):
        return "A(" + ",".join(t.key() for t in self.terms) + ")"

    def children(self):
        return self.terms


class Mul(Expr):
    def __init__(self, fs):
        self.fs = fs

    def key(self):
        return "M(" + ",".join(f.key() for f in self.fs) + ")"

    def children(self):
        return self.fs


class Pow(Expr):
    def __init__(self, b, e):
        self.b = b
        self.e = e

    def key(self):
        return "P(" + self.b.key() + "," + self.e.key() + ")"

    def children(self):
        return [self.b, self.e]


class Fn(Expr):
    NAMES = ["sin", "cos", "exp", "ln"]

    def __init__(self, name, arg):
        self.name = name
        self.arg = arg

    def key(self):
        return "F" + self.name + "(" + self.arg.key() + ")"

    def children(self):
        return [self.arg]


NEG_ONE = Num(-1)
E_ZERO = Num(0)
E_ONE = Num(1)


def lift(v):
    if isinstance(v, Expr):
        return v
    return Num(v)


def is_num(e, value=None):
    if not isinstance(e, Num):
        return False
    return value is None or e.v == value


def degree_of(e):
    if isinstance(e, Sym):
        return 1
    if isinstance(e, Pow) and isinstance(e.e, Num) and isinstance(e.b, Sym):
        return e.e.v.floor()
    if isinstance(e, Mul):
        return sum(degree_of(f) for f in e.fs)
    return 0


def rank(e):
    if isinstance(e, Num):
        return 0
    if isinstance(e, Sym):
        return 1
    if isinstance(e, Pow):
        return 2
    if isinstance(e, Fn):
        return 3
    if isinstance(e, Mul):
        return 4
    return 5


def term_order(e):
    return (-degree_of(e), rank(e), e.key())


def split_coeff(e):
    if isinstance(e, Num):
        return e.v, None
    if isinstance(e, Mul) and isinstance(e.fs[0], Num):
        rest = e.fs[1:]
        if len(rest) == 1:
            return e.fs[0].v, rest[0]
        return e.fs[0].v, Mul(rest)
    return ONE, e


def with_coeff(c, r):
    if c == 1:
        return r
    if c == 0:
        return E_ZERO
    if isinstance(r, Mul):
        return Mul([Num(c)] + r.fs)
    return Mul([Num(c), r])


def make_add(terms):
    flat = []
    for t in terms:
        if isinstance(t, Add):
            flat.extend(t.terms)
        else:
            flat.append(t)
    total_c = ZERO
    coeffs = {}
    for t in flat:
        c, r = split_coeff(t)
        if r is None:
            total_c = total_c + c
        elif r in coeffs:
            coeffs[r] = coeffs[r] + c
        else:
            coeffs[r] = c
    out = []
    for r, c in coeffs.items():
        if c != 0:
            out.append(with_coeff(c, r))
    out.sort(key=term_order)
    if total_c != 0:
        out.append(Num(total_c))
    if not out:
        return E_ZERO
    if len(out) == 1:
        return out[0]
    return Add(out)


def split_pow(e):
    if isinstance(e, Pow):
        return e.b, e.e
    return e, E_ONE


def make_mul(factors):
    flat = []
    for f in factors:
        if isinstance(f, Mul):
            flat.extend(f.fs)
        else:
            flat.append(f)
    coeff = ONE
    exps = {}
    order = []
    for f in flat:
        if isinstance(f, Num):
            coeff = coeff * f.v
            continue
        b, e = split_pow(f)
        if b in exps:
            exps[b].append(e)
        else:
            exps[b] = [e]
            order.append(b)
    if coeff == 0:
        return E_ZERO
    others = []
    for b in order:
        p = make_pow(b, make_add(exps[b]))
        if isinstance(p, Num):
            coeff = coeff * p.v
        elif isinstance(p, Mul):
            for g in p.fs:
                if isinstance(g, Num):
                    coeff = coeff * g.v
                else:
                    others.append(g)
        else:
            others.append(p)
    others.sort(key=lambda f: (rank(split_pow(f)[0]), split_pow(f)[0].key(), f.key()))
    if not others:
        return Num(coeff)
    if coeff == 1 and len(others) == 1:
        return others[0]
    if coeff == 1:
        return Mul(others)
    return Mul([Num(coeff)] + others)


def make_pow(b, e):
    if is_num(e, 0):
        return E_ONE
    if is_num(e, 1):
        return b
    if is_num(b, 1):
        return E_ONE
    if is_num(b, 0):
        if isinstance(e, Num) and e.v < 0:
            raise ZeroDivisionError("0 to a negative power")
        if isinstance(e, Num):
            return E_ZERO
    if isinstance(b, Num) and isinstance(e, Num) and e.v.is_int() and abs(e.v.n) <= 40:
        return Num(b.v ** e.v.n)
    if isinstance(b, Pow) and isinstance(e, Num) and e.v.is_int():
        return make_pow(b.b, make_mul([b.e, e]))
    if isinstance(b, Mul) and isinstance(e, Num) and e.v.is_int():
        return make_mul([make_pow(f, e) for f in b.fs])
    return Pow(b, e)


def make_fn(name, arg):
    if name not in Fn.NAMES:
        raise CasError("unknown function '%s'" % name)
    if is_num(arg, 0):
        if name == "sin":
            return E_ZERO
        if name == "cos" or name == "exp":
            return E_ONE
    if name == "ln" and is_num(arg, 1):
        return E_ZERO
    if name == "exp" and isinstance(arg, Fn) and arg.name == "ln":
        return arg.arg
    if name == "ln" and isinstance(arg, Fn) and arg.name == "exp":
        return arg.arg
    return Fn(name, arg)


# ---- printing -------------------------------------------------------------------------------

PREC_ADD = 1
PREC_MUL = 2
PREC_NEG = 3
PREC_POW = 4


def num_prec(v):
    if v < 0:
        return PREC_NEG
    if not v.is_int():
        return PREC_MUL
    return 9


def fmt(e, outer):
    if isinstance(e, Num):
        s = str(e.v)
        return "(" + s + ")" if num_prec(e.v) <= outer else s
    if isinstance(e, Sym):
        return e.name
    if isinstance(e, Fn):
        return "%s(%s)" % (e.name, fmt(e.arg, 0))
    if isinstance(e, Pow):
        s = fmt(e.b, PREC_POW) + "^" + fmt(e.e, PREC_POW - 1)
        return "(" + s + ")" if PREC_POW <= outer else s
    if isinstance(e, Mul):
        c, rest = split_coeff(e)
        fs = rest.fs if isinstance(rest, Mul) else [rest]
        body = "*".join(fmt(f, PREC_MUL) for f in fs)
        if c == 1:
            s = body
            p = PREC_MUL
        elif c == -1:
            s = "-" + body
            p = PREC_NEG
        else:
            s = fmt(Num(c), PREC_MUL - 1) + "*" + body
            p = PREC_NEG if c < 0 else PREC_MUL
        return "(" + s + ")" if p <= outer else s
    if isinstance(e, Add):
        out = fmt(e.terms[0], PREC_ADD - 1)
        for t in e.terms[1:]:
            c, r = split_coeff(t)
            if c < 0:
                neg = Num(-c) if r is None else with_coeff(-c, r)
                out += " - " + fmt(neg, PREC_ADD)
            else:
                out += " + " + fmt(t, PREC_ADD)
        return "(" + out + ")" if PREC_ADD <= outer else out
    raise CasError("cannot print %s" % type(e).__name__)


# ---- parsing --------------------------------------------------------------------------------

class Token:
    def __init__(self, kind, text, pos):
        self.kind = kind
        self.text = text
        self.pos = pos

    def __repr__(self):
        return "%s:%s@%d" % (self.kind, self.text, self.pos)


def tokenize(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == " " or ch == "\t":
            i += 1
        elif ch.isdigit() or (ch == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            while j < n and (src[j].isdigit() or src[j] == "."):
                j += 1
            text = src[i:j]
            if text.count(".") > 1:
                raise ParseError("bad number '%s'" % text, i + 1)
            toks.append(Token("num", text, i + 1))
            i = j
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            toks.append(Token("name", src[i:j], i + 1))
            i = j
        elif ch in "+-*/^(),":
            if ch == "*" and i + 1 < n and src[i + 1] == "*":
                toks.append(Token("op", "^", i + 1))
                i += 2
                continue
            toks.append(Token("op", ch, i + 1))
            i += 1
        else:
            raise ParseError("unexpected character %r" % ch, i + 1)
    toks.append(Token("end", "", n + 1))
    return toks


BINDING = {"+": 10, "-": 10, "*": 20, "/": 20, "^": 40}


class Parser:
    def __init__(self, src):
        self.toks = tokenize(src)
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, text):
        t = self.next()
        if t.text != text:
            raise ParseError("expected '%s', found '%s'" % (text, t.text or "end"), t.pos)
        return t

    def parse(self):
        e = self.expr(0)
        t = self.peek()
        if t.kind != "end":
            raise ParseError("unexpected '%s'" % t.text, t.pos)
        return e

    def lbp(self, t):
        if t.text == "(":
            return 20
        if t.kind == "op":
            return BINDING.get(t.text, 0)
        if t.kind in ("name", "num") or t.text == "(":
            return 20  # implicit product: 2x, 3(x + 1), x y
        return 0

    def expr(self, rbp):
        left = self.nud(self.next())
        while rbp < self.lbp(self.peek()):
            t = self.peek()
            if t.kind == "op" and t.text in BINDING:
                self.next()
                left = self.led(t, left)
            elif t.text == ")" or t.text == ",":
                break
            else:
                left = make_mul([left, self.expr(20)])
        return left

    def nud(self, t):
        if t.kind == "num":
            return Num(frac_parse(t.text))
        if t.kind == "name":
            if self.peek().text == "(":
                self.next()
                if t.text == "sqrt":
                    arg = self.expr(0)
                    self.expect(")")
                    return make_pow(arg, Num(Frac(1, 2)))
                if t.text not in Fn.NAMES:
                    raise ParseError("unknown function '%s'" % t.text, t.pos)
                arg = self.expr(0)
                self.expect(")")
                return make_fn(t.text, arg)
            return Sym(t.text)
        if t.text == "(":
            e = self.expr(0)
            self.expect(")")
            return e
        if t.text == "-":
            return make_mul([NEG_ONE, self.expr(30)])
        if t.text == "+":
            return self.expr(30)
        raise ParseError("expected an expression, found '%s'" % (t.text or "end"), t.pos)

    def led(self, t, left):
        op = t.text
        if op == "^":
            return make_pow(left, self.expr(39))
        right = self.expr(BINDING[op])
        if op == "+":
            return make_add([left, right])
        if op == "-":
            return make_add([left, make_mul([NEG_ONE, right])])
        if op == "*":
            return make_mul([left, right])
        return make_mul([left, make_pow(right, NEG_ONE)])


def parse(src):
    return Parser(src).parse()


# ---- calculus and rewriting -----------------------------------------------------------------

def has(e, name):
    return any(isinstance(n, Sym) and n.name == name for n in e.walk())


def symbols(e):
    names = []
    for n in e.walk():
        if isinstance(n, Sym) and n.name not in names:
            names.append(n.name)
    return sorted(names)


def diff(e, x):
    if isinstance(e, Num):
        return E_ZERO
    if isinstance(e, Sym):
        return E_ONE if e.name == x else E_ZERO
    if isinstance(e, Add):
        return make_add([diff(t, x) for t in e.terms])
    if isinstance(e, Mul):
        parts = []
        for i in range(len(e.fs)):
            d = diff(e.fs[i], x)
            if is_num(d, 0):
                continue
            parts.append(make_mul(e.fs[:i] + [d] + e.fs[i + 1:]))
        return make_add(parts)
    if isinstance(e, Pow):
        b, k = e.b, e.e
        if not has(k, x):
            return make_mul([k, make_pow(b, make_add([k, NEG_ONE])), diff(b, x)])
        if not has(b, x):
            return make_mul([e, make_fn("ln", b), diff(k, x)])
        return make_mul([e, make_add([make_mul([diff(k, x), make_fn("ln", b)]),
                                      make_mul([k, diff(b, x), make_pow(b, NEG_ONE)])])])
    if isinstance(e, Fn):
        a = e.arg
        da = diff(a, x)
        if e.name == "sin":
            return make_mul([make_fn("cos", a), da])
        if e.name == "cos":
            return make_mul([NEG_ONE, make_fn("sin", a), da])
        if e.name == "exp":
            return make_mul([e, da])
        return make_mul([da, make_pow(a, NEG_ONE)])
    raise CasError("cannot differentiate %s" % type(e).__name__)


def subs(e, name, value):
    if isinstance(e, Sym):
        return value if e.name == name else e
    if isinstance(e, Num):
        return e
    if isinstance(e, Add):
        return make_add([subs(t, name, value) for t in e.terms])
    if isinstance(e, Mul):
        return make_mul([subs(f, name, value) for f in e.fs])
    if isinstance(e, Pow):
        return make_pow(subs(e.b, name, value), subs(e.e, name, value))
    return make_fn(e.name, subs(e.arg, name, value))


def distribute(a, b):
    ta = a.terms if isinstance(a, Add) else [a]
    tb = b.terms if isinstance(b, Add) else [b]
    return make_add([make_mul([x, y]) for x in ta for y in tb])


def expand(e):
    if isinstance(e, Add):
        return make_add([expand(t) for t in e.terms])
    if isinstance(e, Mul):
        acc = E_ONE
        for f in e.fs:
            acc = distribute(acc, expand(f))
        return acc
    if isinstance(e, Pow):
        b = expand(e.b)
        if isinstance(b, Add) and isinstance(e.e, Num) and e.e.v.is_int() and 1 < e.e.v.n <= 8:
            r = E_ONE
            for _ in range(e.e.v.n):
                r = distribute(r, b)
            return r
        return make_pow(b, e.e)
    if isinstance(e, Fn):
        return make_fn(e.name, expand(e.arg))
    return e


def evalf(e, env):
    if isinstance(e, Num):
        return e.v.to_float()
    if isinstance(e, Sym):
        if e.name not in env:
            raise EvalError("no value for '%s'" % e.name)
        return env[e.name]
    if isinstance(e, Add):
        total = 0.0
        for t in e.terms:
            total += evalf(t, env)
        return total
    if isinstance(e, Mul):
        prod = 1.0
        for f in e.fs:
            prod *= evalf(f, env)
        return prod
    if isinstance(e, Pow):
        b = evalf(e.b, env)
        k = evalf(e.e, env)
        if b == 0 and k < 0:
            raise EvalError("0 to a negative power")
        if b < 0 and k != math.floor(k):
            raise EvalError("negative base to a fractional power")
        if b != 0 and abs(k * math.log(abs(b))) > 600:
            raise EvalError("power out of range")
        return b ** k
    a = evalf(e.arg, env)
    if e.name == "sin":
        return math.sin(a)
    if e.name == "cos":
        return math.cos(a)
    if e.name == "exp":
        if a > 600:
            raise EvalError("exp out of range")
        return math.exp(a)
    if a <= 0:
        raise EvalError("ln of a value <= 0")
    return math.log(a)


def to_poly(e, x):
    e = expand(e)
    terms = e.terms if isinstance(e, Add) else [e]
    coeffs = {}
    for t in terms:
        c, r = split_coeff(t)
        k = 0
        if r is not None:
            if isinstance(r, Sym) and r.name == x:
                k = 1
            elif isinstance(r, Pow) and isinstance(r.b, Sym) and r.b.name == x and is_num(r.e) \
                    and r.e.v.is_int() and r.e.v.n > 0:
                k = r.e.v.n
            else:
                raise CasError("%s is not a polynomial in %s" % (fmt(e, 0), x))
        coeffs[k] = coeffs.get(k, ZERO) + c
    top = max(coeffs.keys())
    return Poly([coeffs.get(i, ZERO) for i in range(top + 1)])


def from_poly(p, x):
    xs = Sym(x)
    return make_add([make_mul([Num(c), make_pow(xs, Num(i))]) for i, c in enumerate(p.cs)])


# --------------------------------------------------------------------------------------------
# Matrices of fractions
# --------------------------------------------------------------------------------------------

def identity(n):
    return Matrix([[1 if i == j else 0 for j in range(n)] for i in range(n)])


class Matrix:
    def __init__(self, rows):
        self.rows = [[as_frac(v) for v in r] for r in rows]
        self.n = len(self.rows)
        self.m = len(self.rows[0]) if self.rows else 0

    def copy(self):
        return Matrix([list(r) for r in self.rows])

    def __eq__(self, o):
        return isinstance(o, Matrix) and self.rows == o.rows

    def __getitem__(self, ij):
        i, j = ij
        return self.rows[i][j]

    def __mul__(self, o):
        if isinstance(o, Matrix):
            if self.m != o.n:
                raise ValueError("shapes %dx%d and %dx%d do not multiply" % (self.n, self.m, o.n, o.m))
            out = []
            for i in range(self.n):
                row = []
                for j in range(o.m):
                    acc = ZERO
                    for k in range(self.m):
                        acc = acc + self.rows[i][k] * o.rows[k][j]
                    row.append(acc)
                out.append(row)
            return Matrix(out)
        return Matrix([[v * o for v in r] for r in self.rows])

    def transpose(self):
        return Matrix([[self.rows[i][j] for i in range(self.n)] for j in range(self.m)])

    def echelon(self):
        """Row echelon form by Gaussian elimination: (matrix, rank, sign of the row swaps)."""
        a = self.copy().rows
        r = 0
        sign = 1
        for c in range(self.m):
            pivot = -1
            for i in range(r, self.n):
                if a[i][c] != 0:
                    pivot = i
                    break
            if pivot < 0:
                continue
            if pivot != r:
                a[r], a[pivot] = a[pivot], a[r]
                sign = -sign
            for i in range(r + 1, self.n):
                if a[i][c] != 0:
                    f = a[i][c] / a[r][c]
                    a[i] = [a[i][j] - f * a[r][j] for j in range(self.m)]
            r += 1
            if r == self.n:
                break
        return Matrix(a), r, sign

    def det(self):
        if self.n != self.m:
            raise ValueError("det of a %dx%d matrix" % (self.n, self.m))
        e, rnk, sign = self.echelon()
        d = Frac(sign)
        for i in range(self.n):
            d = d * e.rows[i][i]
        return d

    def rank(self):
        return self.echelon()[1]

    def inverse(self):
        n = self.n
        a = [list(self.rows[i]) + [ONE if i == j else ZERO for j in range(n)] for i in range(n)]
        for c in range(n):
            pivot = -1
            for i in range(c, n):
                if a[i][c] != 0:
                    pivot = i
                    break
            if pivot < 0:
                raise ZeroDivisionError("matrix is singular")
            a[c], a[pivot] = a[pivot], a[c]
            inv = ONE / a[c][c]
            a[c] = [v * inv for v in a[c]]
            for i in range(n):
                if i != c and a[i][c] != 0:
                    f = a[i][c]
                    a[i] = [a[i][j] - f * a[c][j] for j in range(2 * n)]
        return Matrix([row[n:] for row in a])

    def solve(self, b):
        inv = self.inverse()
        col = Matrix([[v] for v in b])
        return [r[0] for r in (inv * col).rows]

    def char_poly(self):
        """det(xI - A) by interpolation through n + 1 points."""
        pts = []
        for t in range(self.n + 1):
            shifted = Matrix([[(t if i == j else 0) - self.rows[i][j] for j in range(self.m)]
                              for i in range(self.n)])
            pts.append((t, shifted.det()))
        return interpolate(pts)

    def __str__(self):
        cells = [[str(v) for v in r] for r in self.rows]
        widths = [max(len(cells[i][j]) for i in range(self.n)) for j in range(self.m)]
        lines = []
        for r in cells:
            lines.append("[ " + "  ".join(c.rjust(widths[j]) for j, c in enumerate(r)) + " ]")
        return "\n".join(lines)


# --------------------------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------------------------

class Rng:
    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s

    def randint(self, a, b):
        return a + (self.next() >> 4) % (b - a + 1)

    def choice(self, xs):
        return xs[self.randint(0, len(xs) - 1)]


class Checksum:
    def __init__(self):
        self.h = 7
        self.count = 0

    def add(self, s):
        for ch in s:
            self.h = (self.h * 131 + ord(ch)) % 1000000007
        self.count += 1


def section(title):
    print()
    print("=" * 8, title, "=" * (60 - len(title)))


def show_fracs():
    section("fractions")
    a = Frac(3, 4)
    b = Frac(-5, 6)
    print("a =", a, " b =", b, " repr", repr(b))
    print("a+b", a + b, " a-b", a - b, " a*b", a * b, " a/b", a / b)
    print("1+a", 1 + a, " 2-a", 2 - a, " 3*b", 3 * b, " a**3", a ** 3, " b**-2", b ** -2)
    print("compare", a < b, a > b, a <= Frac(6, 8), a == Frac(6, 8), a != b, -b >= a)
    print("hash equal", hash(Frac(4, 2)) == hash(2), Frac(4, 2) == 2, Frac(1, 2) == 0)
    print("abs/neg/bool", b.__abs__(), -a, bool(Frac(0)), bool(b))
    vals = [Frac(1, 3), Frac(-2), Frac(5, 7), Frac(1, 3), Frac(0), Frac(-7, 9)]
    print("sorted", ", ".join(str(v) for v in sorted(vals)))
    total = Frac(0)
    for v in vals:
        total += v
    print("max/min", max(vals), min(vals), "sum", total)
    seen = {}
    for v in vals:
        seen[v] = seen.get(v, 0) + 1
    print("distinct", len(seen), "count 1/3:", seen[Frac(2, 6)])
    for text in ["7/21", "-0.125", "3.5", "12", ".75", "-2/-8"]:
        try:
            print("parse %-7s -> %s" % (text, frac_parse(text)))
        except (ValueError, ZeroDivisionError) as e:
            print("parse %-7s -> %s: %s" % (text, type(e).__name__, e))
    for fn in [lambda: Frac(1, 0), lambda: a / 0, lambda: Frac(0) ** -1, lambda: Frac(1 << 29, 3) * 4,
               lambda: a ** 1.5, lambda: a + "x"]:
        try:
            print("ok?", fn())
        except Exception as e:
            print("raised", type(e).__name__ + ":", e)
    h = Frac(1)
    for k in range(1, 15):
        h = h + Frac(1, k)
    print("H14 =", h, "~ %.12f" % h.to_float())


def show_polys():
    section("polynomials")
    x = poly_x()
    p = poly_from_roots([1, 2, Frac(-1, 2)])
    print("p =", p, " degree", p.degree(), " len", len(p), " p[1]", p[1], " p[9]", p[9])
    print("coeffs", list(p), " repr", repr(p))
    q = x ** 2 + 1
    print("q =", q, " p*q =", p * q)
    print("p+q", p + q, " | p-q", p - q, " | 3-q", 3 - q, " | q*2/3", q * Frac(2, 3))
    quo, rem = (p * q + x).divmod(q)
    print("(pq+x) divmod q:", quo, "|", rem)
    print("p // (x-2)", p // (x - 2), " p % (x-3)", p % (x - 3), " p(3) =", p.eval(3))
    print("p' =", p.deriv(), " p'' =", p.deriv().deriv(), " monic", (p * 4).monic())
    print("p(q(x)) =", p.compose(q))
    a = poly_from_roots([1, 1, 1, 2, 2, 3, -4])
    b = poly_from_roots([1, 2, 2, 5])
    print("gcd =", poly_gcd(a, b))
    print("squarefree of", a)
    for f, m in squarefree(a):
        print("   (%s)^%d" % (f, m))
    print("rational roots", ", ".join(map(str, rational_roots(a * Frac(3, 7)))))
    r = Poly([-6, 1, 0, Frac(9, 2)])
    print("roots of", r, ":", [str(v) for v in rational_roots(r)])
    for f, lo, hi in [(poly_from_roots([-3, Frac(1, 3), 2, 7]), -10, 10), (x ** 4 - 2, -5, 5),
                      (x ** 5 - x - 1, -3, 3), (q, -100, 100), (x ** 3 - 6 * x, 0, 3)]:
        print("real roots of %-28s in (%d, %d]: %d" % (f, lo, hi, count_real_roots(f, Frac(lo), Frac(hi))))
    pts = [(0, 1), (1, 3), (2, 11), (3, 31), (-1, 3)]
    ip = interpolate(pts)
    print("interpolate", " ".join("(%d, %d)" % (px, py) for px, py in pts), "->", ip, " ok:", all(ip.eval(px) == py for px, py in pts))
    seen = {p: "p", q: "q"}
    print("dict by poly", seen[poly_from_roots([2, Frac(-1, 2), 1])], seen.get(q * 1), Poly([0]) == 0, bool(Poly([])))
    try:
        p.divmod(Poly([]))
    except ZeroDivisionError as e:
        print("divmod by zero:", e)


SAMPLES = [
    "x + x + x",
    "2x + 3y - x + 4 - 1",
    "x*y*x^2/y",
    "(x + 1)^2",
    "(x + 1)*(x - 1)",
    "-x^2 + -(-x)^2",
    "2^10 + 2^-3",
    "(2/3)^3 * 9",
    "x^(1/2) * sqrt(x)",
    "sqrt(4)",
    "a/b/c",
    "a - (b - c)",
    "a^b^c",
    "(a^b)^c",
    "(a*b)^3",
    "sin(x)^2 + cos(x)^2",
    "exp(ln(x + 1))",
    "ln(exp(2y))",
    "3(x + 1) - 3x",
    "x y z - z y x",
    "1/(x + 1) + 2/(x + 1)",
    "x**3 - 3*x**2 + 3*x - 1",
    "0.25x + 1.5",
    "-(a + b)",
    "a*(-b)",
    "x^0 + 0^x + 1^x",
]

BAD = ["x +", "(x + 1", "sin x)", "foo(2)", "x $ 2", "1.2.3", "", "2 ^", "x, y", ")"]


def show_exprs():
    section("expressions")
    for src in SAMPLES:
        try:
            e = parse(src)
        except CasError as err:
            print("%-28s ! %s" % (src, err))
            continue
        back = parse(str(e))
        print("%-28s = %-34s size %2d %s" % (src, e, e.size(), "" if back == e else "ROUNDTRIP " + str(back)))
    section("parse errors")
    for src in BAD:
        try:
            print("%-10r -> %s" % (src, parse(src)))
        except ParseError as err:
            print("%-10r -> ParseError: %s (pos %d)" % (src, err, err.pos))
        except CasError as err:
            print("%-10r -> CasError: %s" % (src, err))
        except ZeroDivisionError as err:
            print("%-10r -> ZeroDivisionError: %s" % (src, err))
    try:
        parse("1/0")
    except ZeroDivisionError as err:
        print("1/0 ->", err)
    try:
        parse("0^-2")
    except ZeroDivisionError as err:
        print("0^-2 ->", err)


DERIVS = [
    "x^3 + 2x",
    "sin(x)*cos(x)",
    "exp(2x)*x",
    "ln(x^2 + 1)",
    "x^x",
    "1/x",
    "sqrt(x^2 + 1)",
    "sin(cos(x))",
    "a x^2 + b x + c",
    "2^x",
    "(x + 1)^5",
    "exp(-x^2/2)",
]


def show_calculus():
    section("derivatives")
    env = {"x": 0.7, "a": 1.5, "b": -2.0, "c": 0.25, "y": 1.1}
    for src in DERIVS:
        e = parse(src)
        d = diff(e, "x")
        h = 1e-5
        hi = dict(env)
        lo = dict(env)
        hi["x"] = env["x"] + h
        lo["x"] = env["x"] - h
        num = (evalf(e, hi) - evalf(e, lo)) / (2 * h)
        exact = evalf(d, env)
        print("d/dx %-16s = %s" % (src, d))
        print("     at x=0.7: %.6f numeric %.6f %s" % (exact, num, "ok" if abs(exact - num) < 1e-4 * (1 + abs(exact)) else "FAR"))
    section("expand, substitute, polynomials")
    for src in ["(x + 1)^4", "(x - y)^3", "(2x + 1)(3x - 2)(x + 5)", "(a + b + c)^2", "x*(x + 1)^2 - x^3"]:
        e = expand(parse(src))
        print("expand %-22s = %s" % (src, e))
    e = parse("x^2 + 2x y + y^2")
    print("subs y=1-x:", subs(e, "y", parse("1 - x")), " -> expanded", expand(subs(e, "y", parse("1 - x"))))
    print("subs x=2/3:", subs(parse("x^3 - x + 1"), "x", Num(Frac(2, 3))))
    print("symbols", symbols(parse("b*a + z^c - sin(y) + a")))
    p = to_poly(parse("(x - 1)^3 (2x + 1)"), "x")
    print("to_poly", p, " roots", ", ".join(map(str, rational_roots(p))))
    print("from_poly", from_poly(p, "t"))
    try:
        to_poly(parse("x^2 + sin(x)"), "x")
    except CasError as err:
        print("to_poly:", err)
    try:
        evalf(parse("x + q"), {"x": 1.0})
    except EvalError as err:
        print("evalf:", err)
    for src, val in [("ln(x)", -1.0), ("x^(1/2)", -4.0), ("exp(x)", 900.0), ("1/x", 0.0), ("x^x", 2.0)]:
        try:
            print("evalf %-8s at %6.1f = %r" % (src, val, evalf(parse(src), {"x": val})))
        except EvalError as err:
            print("evalf %-8s at %6.1f ! %s" % (src, val, err))


def show_matrices():
    section("matrices")
    a = Matrix([[2, 1, -1], [-3, -1, 2], [-2, 1, 2]])
    print(a)
    print("det", a.det(), " rank", a.rank())
    inv = a.inverse()
    print("inverse:")
    print(inv)
    print("A*inv == I", a * inv == identity(3), " inv*A == I", inv * a == identity(3))
    print("solve 8,-11,-3:", [str(v) for v in a.solve([8, -11, -3])])
    h = Matrix([[Frac(1, i + j + 1) for j in range(4)] for i in range(4)])
    print("hilbert 4:")
    print(h)
    print("det", h.det(), " inverse row 0", [str(v) for v in h.inverse().rows[0]])
    print("char poly of A:", a.char_poly())
    try:
        print("char poly of hilbert:", h.char_poly())
    except OverflowError as err:
        print("char poly of hilbert: OverflowError:", err)
    print("char poly of 2x2:", Matrix([[1, 2], [3, 4]]).char_poly())
    s = Matrix([[1, 2, 3], [2, 4, 6], [1, 0, 1]])
    print("singular det", s.det(), " rank", s.rank())
    try:
        s.inverse()
    except ZeroDivisionError as err:
        print("inverse:", err)
    r = Matrix([[1, 2], [3, 4], [5, 6]])
    print("3x2 transpose:")
    print(r.transpose())
    print("r^T r:")
    print(r.transpose() * r)
    try:
        r * r
    except ValueError as err:
        print("r*r:", err)
    print("entry", r[2, 1], " scaled", (r * Frac(1, 2)).rows[1])


def random_expr(rng, depth):
    if depth <= 0 or rng.randint(0, 9) < 3:
        k = rng.randint(0, 5)
        if k == 0:
            return Num(Frac(rng.randint(-9, 9), rng.randint(1, 4)))
        return Sym(rng.choice(["x", "x", "y", "z"]))
    k = rng.randint(0, 9)
    a = random_expr(rng, depth - 1)
    if k < 3:
        return make_add([a, random_expr(rng, depth - 1)])
    if k < 6:
        return make_mul([a, random_expr(rng, depth - 1)])
    if k < 7:
        return make_pow(a, Num(rng.randint(-2, 3)))
    if k < 8:
        return make_add([a, make_mul([NEG_ONE, random_expr(rng, depth - 1)])])
    return make_fn(rng.choice(["sin", "cos", "exp"]), a)


def random_poly(rng, deg):
    return Poly([Frac(rng.randint(-6, 6), rng.randint(1, 3)) for _ in range(deg + 1)])


def random_trials():
    trials = int(os.getenv("CAS_TRIALS") or "300")
    section("random trials (%d)" % trials)
    rng = Rng(20261209)
    ck = Checksum()
    stats = {"roundtrip": 0, "deriv_ok": 0, "deriv_far": 0, "eval_err": 0, "overflow": 0, "zerodiv": 0,
             "poly_ok": 0, "poly_bad": 0, "matrix_ok": 0, "singular": 0, "expand_ok": 0}
    env = {"x": 0.37, "y": -1.3, "z": 2.1}
    for t in range(trials):
        try:
            e = random_expr(rng, 4)
            s = str(e)
            ck.add(s)
            if parse(s) == e:
                stats["roundtrip"] += 1
            else:
                print("roundtrip lost:", s, "->", parse(s))
            d = diff(e, "x")
            ck.add(str(d))
            try:
                v = evalf(d, env)
                hi = dict(env)
                lo = dict(env)
                hi["x"] = 0.37 + 1e-6
                lo["x"] = 0.37 - 1e-6
                num = (evalf(e, hi) - evalf(e, lo)) / 2e-6
                if abs(v - num) <= 1e-3 * (1 + abs(v)):
                    stats["deriv_ok"] += 1
                else:
                    stats["deriv_far"] += 1
                ck.add("%.9g" % v)
            except EvalError:
                stats["eval_err"] += 1
            if e.size() < 12:
                x = expand(e)
                ck.add(str(x))
                try:
                    if abs(evalf(x, env) - evalf(e, env)) < 1e-6 * (1 + abs(evalf(e, env))):
                        stats["expand_ok"] += 1
                    else:
                        print("expand differs:", s, "->", x)
                except EvalError:
                    stats["eval_err"] += 1
        except OverflowError:
            stats["overflow"] += 1
        except ZeroDivisionError:
            stats["zerodiv"] += 1
        try:
            a = random_poly(rng, rng.randint(0, 4))
            b = random_poly(rng, rng.randint(1, 3))
            if not b:
                b = Poly([1])
            q, r = (a * b + a).divmod(b)
            g = poly_gcd(a * b, b * b) if a else b.monic()
            ok = q * b + r == a * b + a and r.degree() < b.degree() and ((a * b) % g == 0 if a else True)
            ck.add(str(q) + "|" + str(r) + "|" + str(g))
            stats["poly_ok" if ok else "poly_bad"] += 1
        except OverflowError:
            stats["overflow"] += 1
        try:
            n = rng.randint(2, 4)
            m = Matrix([[rng.randint(-5, 5) for _ in range(n)] for _ in range(n)])
            dt = m.det()
            if dt == 0:
                stats["singular"] += 1
            else:
                inv = m.inverse()
                if m * inv == identity(n):
                    stats["matrix_ok"] += 1
                ck.add(str(dt) + str(inv.rows[0][0]))
        except OverflowError:
            stats["overflow"] += 1
        if t % 50 == 49:
            print("  after %4d: checksum %10d over %d strings" % (t + 1, ck.h, ck.count))
    for k in sorted(stats):
        print("  %-10s %5d" % (k, stats[k]))


def main():
    show_fracs()
    show_polys()
    show_exprs()
    show_calculus()
    show_matrices()
    random_trials()


main()
