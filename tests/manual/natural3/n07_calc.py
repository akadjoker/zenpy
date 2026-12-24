"""A small language: tokenizer, Pratt parser, tree and evaluator."""
import math
import operator
import re
from typing import NamedTuple, Union, Callable, Dict, List


class Token(NamedTuple):
    kind: str
    text: str
    pos: int = 0


class LangError(Exception):
    def __init__(self, message, pos=None):
        super().__init__(message)
        self.pos = pos

    def __str__(self):
        text = super().__str__()
        return text if self.pos is None else f"{text} at {self.pos}"


class Return(Exception):
    def __init__(self, value):
        self.value = value


TOKENS = [
    ("number", r"\d+(?:\.\d*)?(?:[eE][+-]?\d+)?"),
    ("string", r'"(?:\\.|[^"\\])*"'),
    ("name", r"[A-Za-z_]\w*"),
    ("op", r"\*\*|[<>=!]=|&&|\|\||[-+*/%<>=!(){},;?:]"),
    ("space", r"\s+|#[^\n]*"),
    ("bad", r"."),
]
MASTER = re.compile("|".join(f"(?P<{kind}>{pattern})" for kind, pattern in TOKENS))
KEYWORDS = frozenset(["let", "fn", "if", "else", "while", "return", "true", "false"])


def tokenize(source: str) -> List[Token]:
    tokens = []
    for match in MASTER.finditer(source):
        kind, text = match.lastgroup, match.group()
        if kind == "space":
            continue
        if kind == "bad":
            raise LangError(f"unexpected {text!r}", match.start())
        tokens.append(Token("keyword" if text in KEYWORDS else kind, text, match.start()))
    return tokens + [Token("end", "", len(source))]


class Node:
    fields = ()

    def __init__(self, *values):
        for name, value in zip(self.fields, values, strict=True):
            setattr(self, name, value)

    def __repr__(self):
        inner = " ".join(repr(getattr(self, f)) for f in self.fields)
        return f"({type(self).__name__.lower()} {inner})"


class Num(Node):
    fields = ("value",)

    def __repr__(self):
        return f"{self.value:g}"


class Str(Node):
    fields = ("value",)


class Var(Node):
    fields = ("name",)

    def __repr__(self):
        return self.name


class Unary(Node):
    fields = ("op", "arg")


class Binary(Node):
    fields = ("op", "left", "right")


class Call(Node):
    fields = ("f", "args")


class Let(Node):
    fields = ("name", "value")


class Fn(Node):
    fields = ("params", "body")


class If(Node):
    fields = ("test", "yes", "no")


class While(Node):
    fields = ("test", "body")


class Block(Node):
    fields = ("items",)


class Ret(Node):
    fields = ("value",)


BINDING = {"=": 1, "?": 2, "||": 3, "&&": 4, "==": 5, "!=": 5, "<": 6, ">": 6, "<=": 6, ">=": 6,
           "+": 7, "-": 7, "*": 8, "/": 8, "%": 8, "**": 10, "(": 11}


class Parser:
    def __init__(self, source):
        self.tokens = tokenize(source)
        self.i = 0

    @property
    def token(self):
        return self.tokens[self.i]

    def advance(self):
        self.i += 1
        return self.tokens[self.i - 1]

    def accept(self, *texts):
        if self.token.text in texts and self.token.kind != "string":
            return self.advance()

    def expect(self, text):
        found = self.accept(text)
        if not found:
            raise LangError(f"expected {text!r}, found {self.token.text or 'the end'!r}", self.token.pos)
        return found

    def program(self):
        items = []
        while self.token.kind != "end":
            items.append(self.statement())
        return Block(items)

    def block(self):
        self.expect("{")
        items = []
        while not self.accept("}"):
            items.append(self.statement())
        return Block(items)

    def statement(self):
        if self.accept("let"):
            name = self.advance().text
            self.expect("=")
            result = Let(name, self.expression())
        elif self.accept("while"):
            return While(self.expression(), self.block())
        elif self.accept("return"):
            result = Ret(self.expression())
        else:
            result = self.expression()
            if isinstance(result, If) and self.tokens[self.i - 1].text == "}":
                return result
        if self.token.text != "}" and self.token.kind != "end":
            self.expect(";")
        return result

    def expression(self, power=0):
        left = self.prefix(self.advance())
        while BINDING.get(self.token.text, 0) > power and self.token.kind == "op":
            op = self.advance().text
            if op == "(":
                left = Call(left, self.arguments(")"))
            elif op == "?":
                yes = self.expression()
                self.expect(":")
                left = If(left, yes, self.expression(1))
            elif op == "=":
                if not isinstance(left, Var):
                    raise LangError("cannot assign to this")
                left = Binary("=", left, self.expression(0))
            else:
                left = Binary(op, left, self.expression(BINDING[op] - (op == "**")))
        return left

    def prefix(self, token):
        kind, text, pos = token
        if kind == "number":
            return Num(float(text))
        if kind == "string":
            return Str(text[1:-1].replace(r"\n", "\n").replace(r"\"", '"'))
        if kind == "name":
            return Var(text)
        if text in ("true", "false"):
            return Num(text == "true")
        if text in ("-", "!"):
            return Unary(text, self.expression(9))
        if text == "(":
            inner = self.expression()
            self.expect(")")
            return inner
        if text == "fn":
            self.expect("(")
            return Fn([v.name for v in self.arguments(")")], self.block())
        if text == "if":
            test, yes = self.expression(), self.block()
            return If(test, yes, self.block() if self.accept("else") else Block([]))
        raise LangError(f"unexpected {text or 'the end'!r}", pos)

    def arguments(self, close):
        items = []
        while not self.accept(close):
            items.append(self.expression())
            if self.token.text != close:
                self.expect(",")
        return items


class Scope(dict):
    def __init__(self, parent=None, **names):
        super().__init__(names)
        self.parent = parent

    def __missing__(self, name):
        if self.parent is None:
            raise LangError(f"unknown name {name!r}")
        return self.parent[name]

    def owner(self, name):
        scope = self
        while scope is not None:
            if name in scope:
                return scope
            scope = scope.parent
        raise LangError(f"unknown name {name!r}")


OPERATORS: Dict[str, Callable] = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "%": operator.mod, "**": operator.pow,
    "==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


class Interpreter:
    def __init__(self, output=print):
        self.calls = 0
        self.globals = Scope(pi=math.pi, sqrt=math.sqrt, max=max, print=lambda *a: output(*map(self.show, a)), len=len)

    @staticmethod
    def show(value):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def run(self, source):
        return self.eval(Parser(source).program(), self.globals)

    def eval(self, node: Node, scope: Scope) -> Union[float, str, None]:
        method = getattr(self, f"eval_{type(node).__name__.lower()}")
        return method(node, scope)

    def eval_num(self, node, scope):
        return node.value

    eval_str = eval_num

    def eval_var(self, node, scope):
        return scope[node.name]

    def eval_unary(self, node, scope):
        value = self.eval(node.arg, scope)
        return -value if node.op == "-" else not value

    def eval_binary(self, node, scope):
        if node.op == "=":
            value = self.eval(node.right, scope)
            scope.owner(node.left.name)[node.left.name] = value
            return value
        left = self.eval(node.left, scope)
        if node.op == "&&":
            return left and self.eval(node.right, scope)
        if node.op == "||":
            return left or self.eval(node.right, scope)
        try:
            return OPERATORS[node.op](left, self.eval(node.right, scope))
        except (TypeError, ZeroDivisionError) as err:
            raise LangError(str(err)) from err

    def eval_let(self, node, scope):
        scope[node.name] = self.eval(node.value, scope)

    def eval_if(self, node, scope):
        return self.eval(node.yes if self.eval(node.test, scope) else node.no, scope)

    def eval_while(self, node, scope):
        while self.eval(node.test, scope):
            self.eval(node.body, scope)

    def eval_block(self, node, scope):
        result = None
        for item in node.items:
            result = self.eval(item, scope)
        return result

    def eval_ret(self, node, scope):
        raise Return(self.eval(node.value, scope))

    def eval_fn(self, node, scope):
        def call(*args):
            self.calls += 1
            if len(args) != len(node.params):
                raise LangError(f"expected {len(node.params)} arguments, got {len(args)}")
            try:
                return self.eval(node.body, Scope(scope, **dict(zip(node.params, args))))
            except Return as r:
                return r.value
        return call

    def eval_call(self, node, scope):
        f = self.eval(node.f, scope)
        if not callable(f):
            raise LangError(f"{node.f!r} is not a function")
        return f(*[self.eval(a, scope) for a in node.args])


PROGRAM = r"""
let fact = fn(n) { if n < 2 { return 1 } n * fact(n - 1) };
let counter = fn() { let n = 0; fn() { n = n + 1; n } };   # a closure
let c = counter(); c(); c();
print("fact", fact(10), "count", c());
let i = 0; let sum = 0;
while i < 100 { i = i + 1; if i % 3 == 0 || i % 5 == 0 { sum = sum + i } }
print("sum", sum, "\"quoted\"");
let hyp = fn(a, b) { sqrt(a ** 2 + b ** 2) };
print(hyp(3, 4), 2 ** 3 ** 2, -2 ** 2, 7 / 2, 1 < 2 ? "yes" : "no");
"""


def main():
    print(tokenize("a1 >= 2.5e3")[:3])
    print(Parser("a = 1 + 2 * -b ** 2 - f(x, 3)(4)").program())
    it = Interpreter()
    it.run(PROGRAM)
    print("calls:", it.calls)
    for bad in ("1 +", "let x = 5 $ 3", "nope + 1", '"a" - 1', "1 / 0", "(fn(a) { a })(1, 2)", "3 = 4", "5(1)", "f(1", '"a" + 1'):
        try:
            print(it.run(bad))
        except LangError as err:
            cause = type(err.__cause__).__name__ if err.__cause__ else "-"
            print(f"{bad!r:24} {err} [{cause}]")


if __name__ == "__main__":
    main()
