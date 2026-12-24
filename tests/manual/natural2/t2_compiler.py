"""Expression parser, bytecode compiler and stack VM."""
class KindValue:
    def __init__(self, name, value):
        self.name = name
        self.value = value

    def __repr__(self):
        return "<Kind.%s: %d>" % (self.name, self.value)

    def __str__(self):
        return "Kind." + self.name


class Kind:
    NUM = KindValue("NUM", 1)
    NAME = KindValue("NAME", 2)
    OP = KindValue("OP", 3)
    END = KindValue("END", 4)


class Token:
    __slots__ = ("kind", "value", "pos")

    def __init__(self, kind, value, pos):
        self.kind, self.value, self.pos = kind, value, pos

    def __repr__(self):
        return f"Token({self.kind.name}, {self.value!r}@{self.pos})"


class CompileError(Exception):
    def __init__(self, message, pos=-1):
        super().__init__(message)
        self.pos = pos


class VMError(Exception):
    """Runtime error of the VM."""


class DivisionByZero(VMError):
    def __str__(self):
        return "division by zero in VM"


class UndefinedName(VMError):
    def __init__(self, name):
        super().__init__(f"undefined name '{name}'")
        self.name = name


def tokenize(text):
    pos = 0
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch.isspace():
            pos += 1
            continue
        if ch.isdigit() or ch == ".":
            start = pos
            while pos < n and (text[pos].isdigit() or text[pos] == "."):
                pos += 1
            raw = text[start:pos]
            yield Token(Kind.NUM, float(raw) if "." in raw else int(raw), start)
        elif ch.isalpha() or ch == "_":
            start = pos
            while pos < n and (text[pos].isalnum() or text[pos] == "_"):
                pos += 1
            yield Token(Kind.NAME, text[start:pos], start)
        elif text[pos:pos + 2] in ("**", "//", "<=", ">=", "=="):
            yield Token(Kind.OP, text[pos:pos + 2], pos)
            pos += 2
        elif ch in "+-*/%()=,<>;":
            yield Token(Kind.OP, ch, pos)
            pos += 1
        else:
            raise CompileError(f"bad character {ch!r} at {pos}", pos)
    yield Token(Kind.END, None, n)


class Node:
    def __repr__(self):
        fields = ", ".join("%s=%r" % (k, v) for k, v in [(f, getattr(self, f)) for f in self.fields()])
        return "%s(%s)" % (type(self).__name__, fields)


class Num(Node):
    def fields(self):
        return ['value']

    def __init__(self, value):
        self.value = value


class Var(Node):
    def fields(self):
        return ['name']

    def __init__(self, name):
        self.name = name


class BinOp(Node):
    def fields(self):
        return ['op', 'left', 'right']

    def __init__(self, op, left, right):
        self.op, self.left, self.right = op, left, right


class Neg(Node):
    def fields(self):
        return ['operand']

    def __init__(self, operand):
        self.operand = operand


class Assign(Node):
    def fields(self):
        return ['name', 'expr']

    def __init__(self, name, expr):
        self.name, self.expr = name, expr


class Call(Node):
    def fields(self):
        return ['name', 'args']

    def __init__(self, name, args):
        self.name, self.args = name, args


class Parser:
    PRECEDENCE = {"<": 1, ">": 1, "<=": 1, ">=": 1, "==": 1,
                  "+": 2, "-": 2,
                  "*": 3, "/": 3, "//": 3, "%": 3,
                  "**": 5}
    RIGHT = {"**"}

    def __init__(self, text):
        self.tokens = list(tokenize(text))
        self.index = 0

    def current(self):
        return self.tokens[self.index]

    def advance(self):
        token = self.current()
        self.index += 1
        return token

    def expect(self, value):
        if self.current().value != value:
            raise CompileError("expected %r, got %r" % (value, self.current().value), self.current().pos)
        return self.advance()

    def parse_program(self):
        statements = [self.parse_statement()]
        while self.current().value == ";":
            self.advance()
            if self.current().kind is Kind.END:
                break
            statements.append(self.parse_statement())
        if self.current().kind != Kind.END:
            raise CompileError(f"unexpected {self.current()}", self.current().pos)
        return statements

    def parse_statement(self):
        if self.current().kind == Kind.NAME and self.tokens[self.index + 1].value == "=":
            name = self.advance().value
            self.advance()
            return Assign(name, self.parse_expr())
        return self.parse_expr()

    def parse_expr(self, min_prec=1):
        left = self.parse_unary()
        while True:
            tok = self.current()
            prec = self.PRECEDENCE.get(tok.value) if tok.kind == Kind.OP else None
            if prec is None or prec < min_prec:
                return left
            self.advance()
            next_min = prec if tok.value in self.RIGHT else prec + 1
            left = BinOp(tok.value, left, self.parse_expr(next_min))

    def parse_unary(self):
        if self.current().value == "-":
            self.advance()
            return Neg(self.parse_expr(4))
        return self.parse_atom()

    def parse_atom(self):
        token = self.advance()
        if token.kind == Kind.NUM:
            return Num(token.value)
        if token.kind == Kind.NAME:
            if self.current().value == "(":
                self.advance()
                args = []
                if self.current().value != ")":
                    args.append(self.parse_expr())
                    while self.current().value == ",":
                        self.advance()
                        args.append(self.parse_expr())
                self.expect(")")
                return Call(token.value, args)
            return Var(token.value)
        if token.value == "(":
            inner = self.parse_expr()
            self.expect(")")
            return inner
        raise CompileError(f"unexpected token {token.value!r}", token.pos)


class Compiler:
    BINARY = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "//": "FDIV",
              "%": "MOD", "**": "POW", "<": "LT", ">": "GT",
              "<=": "LE", ">=": "GE", "==": "EQ"}

    def __init__(self):
        self.code = []
        self.constants = []

    def emit(self, op, arg=None):
        self.code.append((op, arg))

    def constant(self, value):
        for i, c in enumerate(self.constants):
            if type(c) is type(value) and c == value:
                return i
        self.constants.append(value)
        return len(self.constants) - 1

    def compile(self, node):
        method = getattr(self, "visit_" + type(node).__name__, None)
        if method is None:
            raise CompileError(f"cannot compile {node}")
        method(node)

    def visit_Num(self, node):
        self.emit("CONST", self.constant(node.value))

    def visit_Var(self, node):
        self.emit("LOAD", node.name)

    def visit_Neg(self, node):
        self.compile(node.operand)
        self.emit("NEG")

    def visit_BinOp(self, node):
        self.compile(node.left)
        self.compile(node.right)
        self.emit(self.BINARY[node.op])

    def visit_Assign(self, node):
        self.compile(node.expr)
        self.emit("STORE", node.name)

    def visit_Call(self, node):
        for arg in node.args:
            self.compile(arg)
        self.emit("CALL", (node.name, len(node.args)))


class VM:
    def __init__(self):
        self.env = {"pi": 3.14159265, "answer": 42}
        self.functions = {
            "abs": abs,
            "max": max,
            "min": min,
            "sq": lambda x: x * x,
            "hyp": lambda a, b: (a * a + b * b) ** 0.5,
        }
        self.executed = 0
        self.ops = {
            "ADD": lambda a, b: a + b,
            "SUB": lambda a, b: a - b,
            "MUL": lambda a, b: a * b,
            "DIV": self.divide,
            "FDIV": lambda a, b: a // self.nonzero(b),
            "MOD": lambda a, b: a % self.nonzero(b),
            "POW": pow,
            "LT": lambda a, b: a < b,
            "GT": lambda a, b: a > b,
            "LE": lambda a, b: a <= b,
            "GE": lambda a, b: a >= b,
            "EQ": lambda a, b: a == b,
        }

    @staticmethod
    def nonzero(b):
        if b == 0:
            raise DivisionByZero()
        return b

    def divide(self, a, b):
        return a / self.nonzero(b)

    def execute(self, code, constants):
        stack = []
        push, pop = stack.append, stack.pop
        for op, arg in code:
            self.executed += 1
            if op == "CONST":
                push(constants[arg])
            elif op == "LOAD":
                if arg not in self.env:
                    raise UndefinedName(arg)
                push(self.env[arg])
            elif op == "STORE":
                self.env[arg] = stack[-1]
            elif op == "NEG":
                push(-pop())
            elif op == "CALL":
                name, argc = arg
                if name not in self.functions:
                    raise UndefinedName(name)
                args = stack[len(stack) - argc:]
                stack = stack[:len(stack) - argc]; push, pop = stack.append, stack.pop
                push(self.functions[name](*args))
            else:
                b, a = pop(), pop()
                push(self.ops[op](a, b))
        return stack[-1] if stack else None

    def variables(self):
        return sorted(k for k in self.env if k not in ("pi", "answer"))


def disassemble(code, constants):
    lines = []
    for i, (op, arg) in enumerate(code):
        extra = ""
        if op == "CONST":
            extra = f"{arg} ({constants[arg]})"
        elif arg is not None:
            extra = str(arg)
        lines.append(f"{i:4d}  {op:<6} {extra}".rstrip())
    return "\n".join(lines)


def evaluate(vm, source, verbose=False):
    parser = Parser(source)
    compiler = Compiler()
    for statement in parser.parse_program():
        compiler.compile(statement)
    if verbose:
        print(disassemble(compiler.code, compiler.constants))
    return vm.execute(compiler.code, compiler.constants)


class Random:
    MOD = 2147483647

    def __init__(self, seed=1):
        self._seed = seed % self.MOD or 1

    def randint(self, a, b):
        self._seed = self._seed * 48271 % self.MOD
        return a + self._seed % (b - a + 1)

    def choice(self, seq):
        return seq[self.randint(0, len(seq) - 1)]


def random_expr(rng, depth):
    if depth == 0 or rng.randint(0, 3) == 0:
        return str(rng.randint(1, 20))
    op = rng.choice("+-*%")
    left = random_expr(rng, depth - 1)
    right = random_expr(rng, depth - 1)
    return f"({left} {op} {right})"


def main():
    vm = VM()
    programs = [
        "1 + 2 * 3",
        "x = 10; y = x ** 2 - 1; y // 7",
        "2 ** 3 ** 2",
        "-2 ** 2 + (-3) * 4",
        "7 / 2 + 7 % 3",
        "sq(x) + hyp(3, 4)",
        "max(1, x, 3) - min(y, 2.5)",
        "1 < 2",
        "z = answer * pi;",
        "10 / (x - 10)",
        "foo + 1",
        "bar(2)",
        "(1 + 2",
        "1 $ 2",
        "x = = 2",
        "1000000007 * 998244353",
        "0.1 + 0.2",
        "100.0 / 4",
    ]
    for number, source in enumerate(programs, start=1):
        try:
            result = evaluate(vm, source, verbose=number == 2)
        except CompileError as e:
            print(f"{number:2}. {source!r}: compile error: {e} (pos {e.pos})")
        except UndefinedName as e:
            print(f"{number:2}. {source!r}: {type(e).__name__}: {e}; name={e.name!r}")
        except VMError as e:
            print("%2d. %r: runtime: %s" % (number, source, e))
        else:
            print(f"{number:2}. {source!r} -> {result!r}")
        finally:
            pass
    print("variables:", vm.variables())
    print("env:", {k: vm.env[k] for k in vm.variables()})
    print("executed:", vm.executed)

    print(Parser("a = 1 + f(2, -b)").parse_program())
    print(list(tokenize("x<=3.5")))
    print(isinstance(DivisionByZero(), (VMError, CompileError)), issubclass(UndefinedName, Exception))
    print(Kind.NUM, Kind.OP.value, [k.name for k in [Kind.NUM, Kind.NAME, Kind.OP, Kind.END]])

    rng = Random(2024)
    total = 0
    for i in range(200):
        source = random_expr(rng, 4)
        try:
            value = evaluate(vm, source)
        except VMError as e:
            value = -1
        total = (total + value) % 1000003
        if i % 40 == 0:
            print(i, source[:50], "=", value)
    print("checksum", total, "executed", vm.executed)
    print(DivisionByZero.__name__, VMError.__name__, "Runtime error of the VM.")


main()
