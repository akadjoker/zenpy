# A small stack machine with its own compiler, run by the VM: classes, dispatch through a dict of bound methods, strings, dicts.
class Lexer:
    def __init__(self, text):
        self.text, self.pos = text, 0

    def __iter__(self):
        return self

    def __next__(self):
        while self.pos < len(self.text) and self.text[self.pos] in " \n\t":
            self.pos += 1
        if self.pos >= len(self.text):
            raise StopIteration
        c = self.text[self.pos]
        start = self.pos
        if c.isdigit():
            while self.pos < len(self.text) and self.text[self.pos].isdigit():
                self.pos += 1
            return ("num", int(self.text[start:self.pos]))
        if c.isalpha():
            while self.pos < len(self.text) and self.text[self.pos].isalnum():
                self.pos += 1
            word = self.text[start:self.pos]
            return (word, word) if word in ("while", "if", "else", "print", "fn", "return") else ("name", word)
        two = self.text[start:start + 2]
        if two in ("==", "<=", "!=", ">="):
            self.pos += 2
            return (two, two)
        self.pos += 1
        return (c, c)


class Compiler:
    LEVELS = [("==", "!=", "<", ">", "<=", ">="), ("+", "-"), ("*", "/", "%")]

    def __init__(self, text):
        self.toks = [*Lexer(text), ("end", None)]
        self.i = 0
        self.code = []
        self.fns = {}

    @property
    def kind(self):
        return self.toks[self.i][0]

    def take(self, kind=None):
        k, v = self.toks[self.i]
        if kind is not None and k != kind:
            raise SyntaxError(f"expected {kind!r}, got {k!r} at {self.i}")
        self.i += 1
        return v

    def emit(self, *ins):
        self.code.append(list(ins))
        return len(self.code) - 1

    def expr(self, level=0):
        if level == len(self.LEVELS):
            return self.atom()
        self.expr(level + 1)
        while self.kind in self.LEVELS[level]:
            op = self.take()
            self.expr(level + 1)
            self.emit("bin", op)

    def atom(self):
        if self.kind == "num":
            self.emit("push", self.take())
        elif self.kind == "(":
            self.take()
            self.expr()
            self.take(")")
        elif self.kind == "-":
            self.take()
            self.emit("push", 0)
            self.atom()
            self.emit("bin", "-")
        else:
            name = self.take("name")
            if self.kind == "(":
                self.take()
                n = 0
                while self.kind != ")":
                    self.expr()
                    n += 1
                    if self.kind == ",":
                        self.take()
                self.take(")")
                self.emit("call", name, n)
            else:
                self.emit("load", name)

    def block(self):
        self.take("{")
        while self.kind != "}":
            self.stmt()
        self.take("}")

    def stmt(self):
        k = self.kind
        if k == "while":
            self.take()
            top = len(self.code)
            self.expr()
            out = self.emit("jz", None)
            self.block()
            self.emit("jmp", top)
            self.code[out][1] = len(self.code)
        elif k == "if":
            self.take()
            self.expr()
            out = self.emit("jz", None)
            self.block()
            if self.kind == "else":
                self.take()
                end = self.emit("jmp", None)
                self.code[out][1] = len(self.code)
                self.block()
                self.code[end][1] = len(self.code)
            else:
                self.code[out][1] = len(self.code)
        elif k == "print":
            self.take()
            self.expr()
            self.emit("print")
        elif k == "return":
            self.take()
            self.expr()
            self.emit("ret")
        elif k == "fn":
            self.take()
            name = self.take("name")
            self.take("(")
            params = []
            while self.kind != ")":
                params.append(self.take("name"))
                if self.kind == ",":
                    self.take()
            self.take(")")
            skip = self.emit("jmp", None)
            self.fns[name] = (len(self.code), params)
            self.block()
            self.emit("push", 0)
            self.emit("ret")
            self.code[skip][1] = len(self.code)
        else:
            name = self.take("name")
            self.take("=")
            self.expr()
            self.emit("store", name)


class Machine:
    def __init__(self, compiler):
        self.code, self.fns = compiler.code, compiler.fns
        self.stack, self.frames, self.env = [], [], {}
        self.pc = self.steps = 0
        self.out = []
        self.ops = {n[3:]: getattr(self, n) for n in ("op_push", "op_load", "op_store", "op_bin", "op_jz", "op_jmp", "op_call", "op_ret", "op_print")}
        self.arith = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a // b,
                      "%": lambda a, b: a % b, "==": lambda a, b: int(a == b), "!=": lambda a, b: int(a != b), "<": lambda a, b: int(a < b),
                      ">": lambda a, b: int(a > b), "<=": lambda a, b: int(a <= b), ">=": lambda a, b: int(a >= b)}

    def op_push(self, v): self.stack.append(v)
    def op_load(self, n):
        try:
            self.stack.append(self.env[n])
        except KeyError as e:
            raise NameError(f"toy: {n} at {self.pc}") from e
    def op_store(self, n): self.env[n] = self.stack.pop()
    def op_bin(self, op):
        b, a = self.stack.pop(), self.stack.pop()
        self.stack.append(self.arith[op](a, b))
    def op_jz(self, t):
        if not self.stack.pop(): self.pc = t
    def op_jmp(self, t): self.pc = t
    def op_call(self, name, n):
        entry, params = self.fns[name]
        args = [self.stack.pop() for _ in range(n)][::-1]
        self.frames.append((self.pc, self.env))
        self.env = dict(zip(params, args))
        self.pc = entry
    def op_ret(self): self.pc, self.env = self.frames.pop()
    def op_print(self): self.out.append(self.stack.pop())

    def run(self):
        while self.pc < len(self.code):
            op, *args = self.code[self.pc]
            self.pc += 1
            self.steps += 1
            self.ops[op](*args)
        return self.out


SOURCES = ["fn fib(n) { if n < 2 { return n } return fib(n-1) + fib(n-2) } print fib(15)",
           "i = 0 s = 0 while i < 3000 { if i % 3 == 0 { s = s + i * 2 } else { s = s - 1 } i = i + 1 } print s print -s % 97",
           "fn gcd(a, b) { while b != 0 { t = a % b a = b b = t } return a } print gcd(1071, 462) print gcd(2 * (3 + 4) * 11, 77)",
           "print nope", "print 1 / 0", "x = = 2"]
for src in SOURCES:
    try:
        m = Machine(Compiler(src))
        print(m.run(), m.steps, len(m.code))
    except (NameError, ZeroDivisionError, SyntaxError) as e:
        print(type(e).__name__, e, "|", repr(e.__cause__))
