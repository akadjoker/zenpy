# A tiny compiler + stack VM written in the guest language: lexer, Pratt parser
# producing nested lists, bytecode compiler with jumps/locals/calls, VM loop.
def lex(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c in " \t\n":
            i += 1
        elif c.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            toks.append(["num", int(src[i:j])])
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            w = src[i:j]
            toks.append(["kw" if w in ("fn", "let", "if", "else", "while", "return", "print") else "id", w])
            i = j
        else:
            two = src[i:i + 2]
            if two in ("==", "!=", "<=", ">=", "&&", "||"):
                toks.append(["op", two])
                i += 2
            else:
                toks.append(["op", c])
                i += 1
    toks.append(["eof", None])
    return toks

PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}

class Parser:
    def __init__(self, toks):
        self.t = toks
        self.p = 0
    def peek(self):
        return self.t[self.p]
    def next(self):
        tok = self.t[self.p]
        self.p += 1
        return tok
    def expect(self, v):
        tok = self.next()
        assert tok[1] == v, "expected " + v + " got " + str(tok[1])
    def program(self):
        out = []
        while self.peek()[0] != "eof":
            out.append(self.stmt())
        return out
    def block(self):
        self.expect("{")
        out = []
        while self.peek()[1] != "}":
            out.append(self.stmt())
        self.expect("}")
        return out
    def stmt(self):
        tok = self.peek()
        if tok[1] == "fn":
            self.next()
            name = self.next()[1]
            self.expect("(")
            params = []
            while self.peek()[1] != ")":
                params.append(self.next()[1])
                if self.peek()[1] == ",":
                    self.next()
            self.expect(")")
            return ["fn", name, params, self.block()]
        if tok[1] == "let":
            self.next()
            name = self.next()[1]
            self.expect("=")
            e = self.expr(0)
            self.expect(";")
            return ["let", name, e]
        if tok[1] == "if":
            self.next()
            c = self.expr(0)
            a = self.block()
            b = []
            if self.peek()[1] == "else":
                self.next()
                b = self.block()
            return ["if", c, a, b]
        if tok[1] == "while":
            self.next()
            c = self.expr(0)
            return ["while", c, self.block()]
        if tok[1] == "return":
            self.next()
            e = self.expr(0)
            self.expect(";")
            return ["return", e]
        if tok[1] == "print":
            self.next()
            e = self.expr(0)
            self.expect(";")
            return ["print", e]
        if tok[0] == "id" and self.t[self.p + 1][1] == "=":
            self.next()
            self.next()
            e = self.expr(0)
            self.expect(";")
            return ["set", tok[1], e]
        e = self.expr(0)
        self.expect(";")
        return ["expr", e]
    def atom(self):
        tok = self.next()
        if tok[0] == "num":
            return ["num", tok[1]]
        if tok[1] == "(":
            e = self.expr(0)
            self.expect(")")
            return e
        if tok[1] == "-":
            return ["neg", self.atom()]
        if tok[1] == "!":
            return ["not", self.atom()]
        if self.peek()[1] == "(":
            self.next()
            args = []
            while self.peek()[1] != ")":
                args.append(self.expr(0))
                if self.peek()[1] == ",":
                    self.next()
            self.expect(")")
            return ["call", tok[1], args]
        return ["var", tok[1]]
    def expr(self, minp):
        left = self.atom()
        while True:
            op = self.peek()[1]
            if op not in PREC or PREC[op] <= minp:
                return left
            self.next()
            left = ["bin", op, left, self.expr(PREC[op])]

class Compiler:
    def __init__(self):
        self.funcs = {}
    def compile_fn(self, name, params, body):
        code = []
        slots = {}
        for p in params:
            slots[p] = len(slots)
        self.block(body, code, slots)
        code.append(["push", 0])
        code.append(["ret"])
        self.funcs[name] = [len(params), code, len(slots)]
    def block(self, stmts, code, slots):
        for s in stmts:
            self.stmt(s, code, slots)
    def stmt(self, s, code, slots):
        k = s[0]
        if k == "fn":
            self.compile_fn(s[1], s[2], s[3])
        elif k == "let" or k == "set":
            self.expr(s[2], code, slots)
            if s[1] not in slots:
                slots[s[1]] = len(slots)
            code.append(["store", slots[s[1]]])
        elif k == "if":
            self.expr(s[1], code, slots)
            jf = len(code)
            code.append(["jz", -1])
            self.block(s[2], code, slots)
            j = len(code)
            code.append(["jmp", -1])
            code[jf][1] = len(code)
            self.block(s[3], code, slots)
            code[j][1] = len(code)
        elif k == "while":
            top = len(code)
            self.expr(s[1], code, slots)
            jf = len(code)
            code.append(["jz", -1])
            self.block(s[2], code, slots)
            code.append(["jmp", top])
            code[jf][1] = len(code)
        elif k == "return":
            self.expr(s[1], code, slots)
            code.append(["ret"])
        elif k == "print":
            self.expr(s[1], code, slots)
            code.append(["print"])
        else:
            self.expr(s[1], code, slots)
            code.append(["pop"])
    def expr(self, e, code, slots):
        k = e[0]
        if k == "num":
            code.append(["push", e[1]])
        elif k == "var":
            code.append(["load", slots[e[1]]])
        elif k == "neg":
            self.expr(e[1], code, slots)
            code.append(["neg"])
        elif k == "not":
            self.expr(e[1], code, slots)
            code.append(["not"])
        elif k == "call":
            for a in e[2]:
                self.expr(a, code, slots)
            code.append(["call", e[1], len(e[2])])
        elif e[1] == "&&":
            self.expr(e[2], code, slots)
            j = len(code)
            code.append(["jzk", -1])
            code.append(["pop"])
            self.expr(e[3], code, slots)
            code[j][1] = len(code)
        elif e[1] == "||":
            self.expr(e[2], code, slots)
            j = len(code)
            code.append(["jnzk", -1])
            code.append(["pop"])
            self.expr(e[3], code, slots)
            code[j][1] = len(code)
        else:
            self.expr(e[2], code, slots)
            self.expr(e[3], code, slots)
            code.append(["bin", e[1]])

def binop(op, a, b):
    if op == "+": return a + b
    if op == "-": return a - b
    if op == "*": return a * b
    if op == "/": return a // b if b != 0 else 0
    if op == "%": return a % b if b != 0 else 0
    if op == "==": return 1 if a == b else 0
    if op == "!=": return 1 if a != b else 0
    if op == "<": return 1 if a < b else 0
    if op == ">": return 1 if a > b else 0
    if op == "<=": return 1 if a <= b else 0
    return 1 if a >= b else 0

def run(funcs, entry, out):
    frames = [[funcs[entry][1], 0, [0] * funcs[entry][2]]]
    stack = []
    steps = 0
    while frames:
        f = frames[-1]
        code = f[0]
        ins = code[f[1]]
        f[1] += 1
        steps += 1
        op = ins[0]
        if op == "push":
            stack.append(ins[1])
        elif op == "load":
            stack.append(f[2][ins[1]])
        elif op == "store":
            f[2][ins[1]] = stack.pop()
        elif op == "bin":
            b = stack.pop()
            a = stack.pop()
            stack.append(binop(ins[1], a, b))
        elif op == "neg":
            stack.append(-stack.pop())
        elif op == "not":
            stack.append(0 if stack.pop() else 1)
        elif op == "jz":
            if not stack.pop():
                f[1] = ins[1]
        elif op == "jzk":
            if not stack[-1]:
                f[1] = ins[1]
        elif op == "jnzk":
            if stack[-1]:
                f[1] = ins[1]
        elif op == "jmp":
            f[1] = ins[1]
        elif op == "pop":
            stack.pop()
        elif op == "print":
            out.append(stack.pop())
        elif op == "call":
            fn = funcs[ins[1]]
            nargs = ins[2]
            locs = [0] * fn[2]
            for i in range(nargs - 1, -1, -1):
                locs[i] = stack.pop()
            frames.append([fn[1], 0, locs])
        elif op == "ret":
            frames.pop()
    return steps

SRC = """
fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
fn gcd(a, b) { while b != 0 { let t = b; b = a % b; a = t; } return a; }
fn is_prime(n) {
  if n < 2 { return 0; }
  let d = 2;
  while d * d <= n { if n % d == 0 { return 0; } d = d + 1; }
  return 1;
}
fn collatz(n) { let s = 0; while n != 1 { if n % 2 == 0 { n = n / 2; } else { n = 3 * n + 1; } s = s + 1; } return s; }
fn ack(m, n) {
  if m == 0 { return n + 1; }
  if n == 0 { return ack(m - 1, 1); }
  return ack(m - 1, ack(m, n - 1));
}
fn main() {
  print fib(18);
  print gcd(1071, 462);
  let c = 0; let i = 0;
  while i < 300 { c = c + is_prime(i); i = i + 1; }
  print c;
  let best = 0; let arg = 0; i = 1;
  while i < 400 { let s = collatz(i); if s > best { best = s; arg = i; } i = i + 1; }
  print arg; print best;
  print ack(2, 3);
  print -7 % 3;
  print (1 < 2) && (3 > 4) || !0;
  return 0;
}
"""
toks = lex(SRC)
ast = Parser(toks).program()
comp = Compiler()
comp.block(ast, [], {})
out = []
steps = run(comp.funcs, "main", out)
print(len(toks), len(ast), sorted(comp.funcs.keys()), [len(comp.funcs[k][1]) for k in sorted(comp.funcs)])
print(out)
print("steps", steps)
