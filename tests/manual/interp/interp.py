# A small language, run two ways: a tree-walking evaluator and a compiler to a stack VM.
# The same file runs in CPython and in zen; the output must match line by line.
#
# Guest language:
#   let x = 1;  x = x + 1;  fn f(a, b) { return a + b; }  if c { } else { }  while c { break; continue; }
#   [1, 2], {"k": v}, xs[i], xs[i] = v, fn(a) { ... } as a value, closures, try { } catch e { }, throw v;
#   builtins: print len push pop keys str int sort_by range join split upper ord chr


class GuestError(Exception):
    def __init__(self, msg, line):
        Exception.__init__(self, msg)
        self.msg = msg
        self.line = line


class Thrown(Exception):
    def __init__(self, value):
        Exception.__init__(self, "thrown")
        self.value = value


class ReturnSignal(Exception):
    def __init__(self, value):
        Exception.__init__(self, "return")
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


# ---------------------------------------------------------------- lexer

KEYWORDS = {"let": 1, "fn": 1, "if": 1, "else": 1, "while": 1, "return": 1, "break": 1, "continue": 1,
            "true": 1, "false": 1, "nil": 1, "and": 1, "or": 1, "not": 1, "try": 1, "catch": 1, "throw": 1}
TWO_CHAR = ["==", "!=", "<=", ">=", "&&", "||"]
ONE_CHAR = "+-*/%<>=(){}[],;:."


class Token:
    def __init__(self, kind, text, line):
        self.kind = kind
        self.text = text
        self.line = line

    def __repr__(self):
        return "Token(%s, %r, %d)" % (self.kind, self.text, self.line)


def tokenize(src):
    i = 0
    line = 1
    n = len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif c == " " or c == "\t" or c == "\r":
            i += 1
        elif c == "#":
            while i < n and src[i] != "\n":
                i += 1
        elif c.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            yield Token("num", src[i:j], line)
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            if word in KEYWORDS:
                yield Token(word, word, line)
            else:
                yield Token("name", word, line)
            i = j
        elif c == '"':
            j = i + 1
            parts = []
            while j < n and src[j] != '"':
                if src[j] == "\\" and j + 1 < n:
                    esc = src[j + 1]
                    if esc == "n":
                        parts.append("\n")
                    elif esc == "t":
                        parts.append("\t")
                    else:
                        parts.append(esc)
                    j += 2
                else:
                    parts.append(src[j])
                    j += 1
            if j >= n:
                raise GuestError("unterminated string", line)
            yield Token("str", "".join(parts), line)
            i = j + 1
        else:
            two = src[i:i + 2]
            if two in TWO_CHAR:
                yield Token(two, two, line)
                i += 2
            elif c in ONE_CHAR:
                yield Token(c, c, line)
                i += 1
            else:
                raise GuestError("unexpected character %r" % c, line)
    yield Token("eof", "", line)


# ---------------------------------------------------------------- AST

class Node:
    def __init__(self, kind, line, a=None, b=None, c=None):
        self.kind = kind
        self.line = line
        self.a = a
        self.b = b
        self.c = c


PRECEDENCE = {"or": 1, "||": 1, "and": 2, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
              "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


class Parser:
    def __init__(self, src):
        self.tokens = list(tokenize(src))
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos]

    def next(self):
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def at(self, kind):
        return self.tokens[self.pos].kind == kind

    def accept(self, kind):
        if self.at(kind):
            self.pos += 1
            return True
        return False

    def expect(self, kind):
        t = self.peek()
        if t.kind != kind:
            raise GuestError("expected %s, got %s %r" % (kind, t.kind, t.text), t.line)
        self.pos += 1
        return t

    def program(self):
        stmts = []
        while not self.at("eof"):
            stmts.append(self.statement())
        return Node("block", 1, stmts)

    def block(self):
        line = self.expect("{").line
        stmts = []
        while not self.at("}"):
            if self.at("eof"):
                raise GuestError("unclosed block", line)
            stmts.append(self.statement())
        self.expect("}")
        return Node("block", line, stmts)

    def statement(self):
        t = self.peek()
        k = t.kind
        if k == "let":
            self.next()
            name = self.expect("name").text
            self.expect("=")
            value = self.expression(0)
            self.expect(";")
            return Node("let", t.line, name, value)
        if k == "fn" and self.tokens[self.pos + 1].kind == "name":
            self.next()
            name = self.expect("name").text
            params, body = self.function_rest()
            return Node("let", t.line, name, Node("fn", t.line, params, body, name))
        if k == "if":
            self.next()
            cond = self.expression(0)
            then = self.block()
            other = None
            if self.accept("else"):
                if self.at("if"):
                    other = Node("block", self.peek().line, [self.statement()])
                else:
                    other = self.block()
            return Node("if", t.line, cond, then, other)
        if k == "while":
            self.next()
            cond = self.expression(0)
            return Node("while", t.line, cond, self.block())
        if k == "return":
            self.next()
            value = None
            if not self.at(";"):
                value = self.expression(0)
            self.expect(";")
            return Node("return", t.line, value)
        if k == "break" or k == "continue":
            self.next()
            self.expect(";")
            return Node(k, t.line)
        if k == "throw":
            self.next()
            value = self.expression(0)
            self.expect(";")
            return Node("throw", t.line, value)
        if k == "try":
            self.next()
            body = self.block()
            self.expect("catch")
            name = self.expect("name").text
            return Node("try", t.line, body, name, self.block())
        if k == "{":
            return self.block()
        expr = self.expression(0)
        if self.accept("="):
            value = self.expression(0)
            self.expect(";")
            if expr.kind == "var":
                return Node("assign", t.line, expr.a, value)
            if expr.kind == "index":
                return Node("setindex", t.line, expr, value)
            raise GuestError("cannot assign to %s" % expr.kind, t.line)
        self.expect(";")
        return Node("expr", t.line, expr)

    def function_rest(self):
        self.expect("(")
        params = []
        if not self.at(")"):
            params.append(self.expect("name").text)
            while self.accept(","):
                params.append(self.expect("name").text)
        self.expect(")")
        return params, self.block()

    def expression(self, min_prec):
        left = self.unary()
        while True:
            t = self.peek()
            prec = PRECEDENCE.get(t.kind, 0)
            if prec == 0 or prec <= min_prec:
                return left
            self.next()
            right = self.expression(prec)
            op = t.kind
            if op == "&&":
                op = "and"
            elif op == "||":
                op = "or"
            left = Node("binop", t.line, op, left, right)

    def unary(self):
        t = self.peek()
        if t.kind == "-" or t.kind == "not":
            self.next()
            return Node("unary", t.line, t.kind, self.unary())
        return self.postfix(self.primary())

    def postfix(self, e):
        while True:
            t = self.peek()
            if t.kind == "(":
                self.next()
                args = []
                if not self.at(")"):
                    args.append(self.expression(0))
                    while self.accept(","):
                        args.append(self.expression(0))
                self.expect(")")
                e = Node("call", t.line, e, args)
            elif t.kind == "[":
                self.next()
                index = self.expression(0)
                self.expect("]")
                e = Node("index", t.line, e, index)
            elif t.kind == ".":
                self.next()
                name = self.expect("name")
                e = Node("index", t.line, e, Node("str", name.line, name.text))
            else:
                return e

    def primary(self):
        t = self.next()
        k = t.kind
        if k == "num":
            return Node("num", t.line, int(t.text))
        if k == "str":
            return Node("str", t.line, t.text)
        if k == "true":
            return Node("const", t.line, True)
        if k == "false":
            return Node("const", t.line, False)
        if k == "nil":
            return Node("const", t.line, None)
        if k == "name":
            return Node("var", t.line, t.text)
        if k == "(":
            e = self.expression(0)
            self.expect(")")
            return e
        if k == "[":
            items = []
            if not self.at("]"):
                items.append(self.expression(0))
                while self.accept(","):
                    if self.at("]"):
                        break
                    items.append(self.expression(0))
            self.expect("]")
            return Node("list", t.line, items)
        if k == "{":
            pairs = []
            if not self.at("}"):
                while True:
                    key = self.expression(0)
                    self.expect(":")
                    pairs.append([key, self.expression(0)])
                    if not self.accept(","):
                        break
                    if self.at("}"):
                        break
            self.expect("}")
            return Node("dict", t.line, pairs)
        if k == "fn":
            params, body = self.function_rest()
            return Node("fn", t.line, params, body, "<anon>")
        raise GuestError("unexpected %s %r" % (k, t.text), t.line)


# ---------------------------------------------------------------- values shared by both engines

class Env:
    def __init__(self, parent):
        self.vars = {}
        self.parent = parent

    def find(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e
            e = e.parent
        return None

    def get(self, name, line):
        e = self.find(name)
        if e is None:
            raise GuestError("undefined name '%s'" % name, line)
        return e.vars[name]

    def set(self, name, value, line):
        e = self.find(name)
        if e is None:
            raise GuestError("assignment to undeclared '%s'" % name, line)
        e.vars[name] = value


class Closure:
    def __init__(self, name, params, body, env, code):
        self.name = name
        self.params = params
        self.body = body
        self.env = env
        self.code = code


class Builtin:
    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn


def show(v):
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, str):
        return v
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join([show_inner(x) for x in v]) + "]"
    if isinstance(v, dict):
        parts = []
        for k in v:
            parts.append(show_inner(k) + ": " + show_inner(v[k]))
        return "{" + ", ".join(parts) + "}"
    if isinstance(v, Closure):
        return "<fn %s>" % v.name
    if isinstance(v, Builtin):
        return "<builtin %s>" % v.name
    return "<?>"


def show_inner(v):
    if isinstance(v, str):
        return '"' + v.replace('"', '\\"') + '"'
    return show(v)


def truthy(v):
    if v is None or v is False:
        return False
    if v is True:
        return True
    if isinstance(v, int):
        return v != 0
    if isinstance(v, str) or isinstance(v, list) or isinstance(v, dict):
        return len(v) > 0
    return True


def type_name(v):
    if v is None:
        return "nil"
    if v is True or v is False:
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "dict"
    return "function"


def guest_equal(a, b):
    if (a is True or a is False) != (b is True or b is False):
        return False
    return a == b


def binary(op, a, b, line):
    if op == "==":
        return guest_equal(a, b)
    if op == "!=":
        return not guest_equal(a, b)
    ta = type_name(a)
    tb = type_name(b)
    if op == "+":
        if ta == "int" and tb == "int":
            return a + b
        if ta == "string" and tb == "string":
            return a + b
        if ta == "list" and tb == "list":
            return a + b
        if ta == "string" or tb == "string":
            return show(a) + show(b)
    elif ta == "int" and tb == "int":
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/" or op == "%":
            if b == 0:
                raise GuestError("division by zero", line)
            # the guest divides as C does: truncate toward zero
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            if op == "/":
                return q
            return a - q * b
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        if op == ">=":
            return a >= b
    elif ta == "string" and tb == "string" and op in ["<", "<=", ">", ">="]:
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        return a >= b
    elif ta == "string" and tb == "int" and op == "*":
        return a * b
    raise GuestError("bad operands for %s: %s and %s" % (op, ta, tb), line)


def index_get(obj, key, line):
    if isinstance(obj, list):
        if not isinstance(key, int) or key is True or key is False:
            raise GuestError("list index must be int", line)
        if key < -len(obj) or key >= len(obj):
            raise GuestError("index %d out of range for length %d" % (key, len(obj)), line)
        return obj[key]
    if isinstance(obj, str):
        if key < -len(obj) or key >= len(obj):
            raise GuestError("index %d out of range for length %d" % (key, len(obj)), line)
        return obj[key]
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        raise GuestError("missing key %s" % show_inner(key), line)
    raise GuestError("cannot index %s" % type_name(obj), line)


def index_set(obj, key, value, line):
    if isinstance(obj, list):
        if key < -len(obj) or key >= len(obj):
            raise GuestError("index %d out of range for length %d" % (key, len(obj)), line)
        obj[key] = value
    elif isinstance(obj, dict):
        if isinstance(obj, list) or isinstance(key, dict):
            raise GuestError("unhashable key", line)
        obj[key] = value
    else:
        raise GuestError("cannot assign into %s" % type_name(obj), line)


# ---------------------------------------------------------------- builtins

OUTPUT = []


def b_print(engine, args, line):
    OUTPUT.append(" ".join([show(a) for a in args]))
    return None


def b_len(engine, args, line):
    v = args[0]
    if isinstance(v, str) or isinstance(v, list) or isinstance(v, dict):
        return len(v)
    raise GuestError("len of %s" % type_name(v), line)


def b_push(engine, args, line):
    args[0].append(args[1])
    return args[0]


def b_pop(engine, args, line):
    if len(args[0]) == 0:
        raise GuestError("pop from empty list", line)
    return args[0].pop()


def b_keys(engine, args, line):
    return list(args[0].keys())


def b_str(engine, args, line):
    return show(args[0])


def b_int(engine, args, line):
    try:
        return int(args[0])
    except ValueError:
        raise GuestError("not a number: %s" % show_inner(args[0]), line)


def b_sort_by(engine, args, line):
    items = args[0]
    fn = args[1]
    keyed = []
    i = 0
    for x in items:
        keyed.append([engine.call(fn, [x], line), i, x])
        i += 1
    keyed.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in keyed]


def b_range(engine, args, line):
    return list(range(args[0], args[1]))


def b_join(engine, args, line):
    return args[1].join([show(x) for x in args[0]])


def b_split(engine, args, line):
    return args[0].split(args[1])


def b_upper(engine, args, line):
    return args[0].upper()


def b_ord(engine, args, line):
    return ord(args[0])


def b_chr(engine, args, line):
    return chr(args[0])


def b_type(engine, args, line):
    return type_name(args[0])


BUILTINS = [Builtin("print", -1, b_print), Builtin("len", 1, b_len), Builtin("push", 2, b_push),
            Builtin("pop", 1, b_pop), Builtin("keys", 1, b_keys), Builtin("str", 1, b_str),
            Builtin("int", 1, b_int), Builtin("sort_by", 2, b_sort_by), Builtin("range", 2, b_range),
            Builtin("join", 2, b_join), Builtin("split", 2, b_split), Builtin("upper", 1, b_upper),
            Builtin("ord", 1, b_ord), Builtin("chr", 1, b_chr), Builtin("type", 1, b_type)]


def global_env():
    env = Env(None)
    for b in BUILTINS:
        env.vars[b.name] = b
    return env


# ---------------------------------------------------------------- engine 1: tree walker

class TreeWalker:
    def __init__(self):
        self.steps = 0
        self.depth = 0

    def run(self, tree):
        env = global_env()
        self.exec_block(tree.a, env)

    def call(self, fn, args, line):
        if isinstance(fn, Builtin):
            if fn.arity >= 0 and fn.arity != len(args):
                raise GuestError("%s takes %d arguments, got %d" % (fn.name, fn.arity, len(args)), line)
            return fn.fn(self, args, line)
        if not isinstance(fn, Closure):
            raise GuestError("cannot call %s" % type_name(fn), line)
        if len(fn.params) != len(args):
            raise GuestError("%s takes %d arguments, got %d" % (fn.name, len(fn.params), len(args)), line)
        if self.depth > 150:
            raise GuestError("stack overflow in %s" % fn.name, line)
        env = Env(fn.env)
        for i in range(len(args)):
            env.vars[fn.params[i]] = args[i]
        self.depth += 1
        try:
            self.exec_block(fn.body.a, env)
        except ReturnSignal as r:
            return r.value
        finally:
            self.depth -= 1
        return None

    def exec_block(self, stmts, env):
        for s in stmts:
            self.execute(s, env)

    def execute(self, s, env):
        self.steps += 1
        k = s.kind
        if k == "expr":
            self.eval(s.a, env)
        elif k == "let":
            env.vars[s.a] = self.eval(s.b, env)
        elif k == "assign":
            env.set(s.a, self.eval(s.b, env), s.line)
        elif k == "setindex":
            obj = self.eval(s.a.a, env)
            key = self.eval(s.a.b, env)
            index_set(obj, key, self.eval(s.b, env), s.line)
        elif k == "block":
            self.exec_block(s.a, Env(env))
        elif k == "if":
            if truthy(self.eval(s.a, env)):
                self.exec_block(s.b.a, Env(env))
            elif s.c is not None:
                self.exec_block(s.c.a, Env(env))
        elif k == "while":
            while truthy(self.eval(s.a, env)):
                try:
                    self.exec_block(s.b.a, Env(env))
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif k == "return":
            value = None
            if s.a is not None:
                value = self.eval(s.a, env)
            raise ReturnSignal(value)
        elif k == "break":
            raise BreakSignal()
        elif k == "continue":
            raise ContinueSignal()
        elif k == "throw":
            raise Thrown(self.eval(s.a, env))
        elif k == "try":
            try:
                self.exec_block(s.a.a, Env(env))
            except Thrown as t:
                inner = Env(env)
                inner.vars[s.b] = t.value
                self.exec_block(s.c.a, inner)
            except GuestError as g:
                inner = Env(env)
                inner.vars[s.b] = g.msg
                self.exec_block(s.c.a, inner)
        else:
            raise GuestError("unknown statement " + k, s.line)

    def eval(self, e, env):
        k = e.kind
        if k == "num" or k == "str" or k == "const":
            return e.a
        if k == "var":
            return env.get(e.a, e.line)
        if k == "binop":
            op = e.a
            if op == "and":
                left = self.eval(e.b, env)
                if not truthy(left):
                    return left
                return self.eval(e.c, env)
            if op == "or":
                left = self.eval(e.b, env)
                if truthy(left):
                    return left
                return self.eval(e.c, env)
            return binary(op, self.eval(e.b, env), self.eval(e.c, env), e.line)
        if k == "unary":
            v = self.eval(e.b, env)
            if e.a == "not":
                return not truthy(v)
            if type_name(v) != "int":
                raise GuestError("cannot negate %s" % type_name(v), e.line)
            return -v
        if k == "call":
            fn = self.eval(e.a, env)
            args = [self.eval(x, env) for x in e.b]
            return self.call(fn, args, e.line)
        if k == "index":
            return index_get(self.eval(e.a, env), self.eval(e.b, env), e.line)
        if k == "list":
            return [self.eval(x, env) for x in e.a]
        if k == "dict":
            d = {}
            for pair in e.a:
                d[self.eval(pair[0], env)] = self.eval(pair[1], env)
            return d
        if k == "fn":
            return Closure(e.c, e.a, e.b, env, None)
        raise GuestError("unknown expression " + k, e.line)


# ---------------------------------------------------------------- engine 2: compiler to a stack VM

class Code:
    def __init__(self, name, params):
        self.name = name
        self.params = params
        self.ops = []
        self.lines = []

    def emit(self, op, arg, line):
        self.ops.append([op, arg])
        self.lines.append(line)
        return len(self.ops) - 1

    def patch(self, at, target):
        self.ops[at][1] = target


class LoopInfo:
    def __init__(self, start, scope_depth):
        self.start = start
        self.breaks = []
        self.scope_depth = scope_depth


class Compiler:
    def __init__(self):
        self.loops = []
        self.scope_depth = 0
        self.try_depth = 0

    def compile_function(self, name, params, body):
        saved = [self.loops, self.scope_depth, self.try_depth]
        self.loops = []
        self.scope_depth = 0
        self.try_depth = 0
        code = Code(name, params)
        for s in body.a:
            self.stmt(code, s)
        code.emit("const", None, body.line)
        code.emit("return", None, body.line)
        self.loops = saved[0]
        self.scope_depth = saved[1]
        self.try_depth = saved[2]
        return code

    def scoped_block(self, code, block):
        code.emit("push_scope", None, block.line)
        self.scope_depth += 1
        for s in block.a:
            self.stmt(code, s)
        self.scope_depth -= 1
        code.emit("pop_scope", 1, block.line)

    def stmt(self, code, s):
        k = s.kind
        line = s.line
        if k == "expr":
            self.expr(code, s.a)
            code.emit("pop", None, line)
        elif k == "let":
            self.expr(code, s.b)
            code.emit("define", s.a, line)
        elif k == "assign":
            self.expr(code, s.b)
            code.emit("store", s.a, line)
        elif k == "setindex":
            self.expr(code, s.a.a)
            self.expr(code, s.a.b)
            self.expr(code, s.b)
            code.emit("setindex", None, line)
        elif k == "block":
            self.scoped_block(code, s)
        elif k == "if":
            self.expr(code, s.a)
            jf = code.emit("jump_false", -1, line)
            self.scoped_block(code, s.b)
            if s.c is None:
                code.patch(jf, len(code.ops))
            else:
                j = code.emit("jump", -1, line)
                code.patch(jf, len(code.ops))
                self.scoped_block(code, s.c)
                code.patch(j, len(code.ops))
        elif k == "while":
            start = len(code.ops)
            self.expr(code, s.a)
            jf = code.emit("jump_false", -1, line)
            info = LoopInfo(start, self.scope_depth)
            self.loops.append(info)
            self.scoped_block(code, s.b)
            code.emit("jump", start, line)
            self.loops.pop()
            end = len(code.ops)
            code.patch(jf, end)
            for b in info.breaks:
                code.patch(b, end)
        elif k == "break" or k == "continue":
            if len(self.loops) == 0:
                raise GuestError("%s outside a loop" % k, line)
            info = self.loops[-1]
            depth = self.scope_depth - info.scope_depth
            if depth > 0:
                code.emit("pop_scope", depth, line)
            if k == "break":
                info.breaks.append(code.emit("jump", -1, line))
            else:
                code.emit("jump", info.start, line)
        elif k == "return":
            if s.a is None:
                code.emit("const", None, line)
            else:
                self.expr(code, s.a)
            code.emit("return", None, line)
        elif k == "throw":
            self.expr(code, s.a)
            code.emit("throw", None, line)
        elif k == "try":
            setup = code.emit("try", -1, line)
            self.try_depth += 1
            self.scoped_block(code, s.a)
            self.try_depth -= 1
            code.emit("end_try", None, line)
            j = code.emit("jump", -1, line)
            code.patch(setup, len(code.ops))
            code.emit("push_scope", None, line)
            code.emit("define", s.b, line)
            self.scope_depth += 1
            for inner in s.c.a:
                self.stmt(code, inner)
            self.scope_depth -= 1
            code.emit("pop_scope", 1, line)
            code.patch(j, len(code.ops))
        else:
            raise GuestError("cannot compile " + k, line)

    def expr(self, code, e):
        k = e.kind
        line = e.line
        if k == "num" or k == "str" or k == "const":
            code.emit("const", e.a, line)
        elif k == "var":
            code.emit("load", e.a, line)
        elif k == "binop":
            if e.a == "and" or e.a == "or":
                self.expr(code, e.b)
                code.emit("dup", None, line)
                if e.a == "and":
                    j = code.emit("jump_false", -1, line)
                else:
                    j = code.emit("jump_true", -1, line)
                code.emit("pop", None, line)
                self.expr(code, e.c)
                code.patch(j, len(code.ops))
            else:
                self.expr(code, e.b)
                self.expr(code, e.c)
                code.emit("binary", e.a, line)
        elif k == "unary":
            self.expr(code, e.b)
            code.emit("not" if e.a == "not" else "neg", None, line)
        elif k == "call":
            self.expr(code, e.a)
            for x in e.b:
                self.expr(code, x)
            code.emit("call", len(e.b), line)
        elif k == "index":
            self.expr(code, e.a)
            self.expr(code, e.b)
            code.emit("index", None, line)
        elif k == "list":
            for x in e.a:
                self.expr(code, x)
            code.emit("list", len(e.a), line)
        elif k == "dict":
            for pair in e.a:
                self.expr(code, pair[0])
                self.expr(code, pair[1])
            code.emit("dict", len(e.a), line)
        elif k == "fn":
            code.emit("closure", self.compile_function(e.c, e.a, e.b), line)
        else:
            raise GuestError("cannot compile expression " + k, line)


def truncate(xs, n):
    # zen has no `del xs[n:]`
    while len(xs) > n:
        xs.pop()


class Frame:
    def __init__(self, code, env, base):
        self.code = code
        self.env = env
        self.pc = 0
        self.base = base
        self.handlers = []


class Handler:
    def __init__(self, target, stack_size, env):
        self.target = target
        self.stack_size = stack_size
        self.env = env


class StackVM:
    def __init__(self):
        self.stack = []
        self.steps = 0
        self.max_stack = 0

    def run(self, tree):
        main = Compiler().compile_function("<main>", [], tree)
        self.call(Closure("<main>", [], None, global_env(), main), [], 1)

    def call(self, fn, args, line):
        if isinstance(fn, Builtin):
            if fn.arity >= 0 and fn.arity != len(args):
                raise GuestError("%s takes %d arguments, got %d" % (fn.name, fn.arity, len(args)), line)
            return fn.fn(self, args, line)
        if not isinstance(fn, Closure):
            raise GuestError("cannot call %s" % type_name(fn), line)
        if fn.code is None:
            raise GuestError("closure without code", line)
        if len(fn.params) != len(args):
            raise GuestError("%s takes %d arguments, got %d" % (fn.name, len(fn.params), len(args)), line)
        env = Env(fn.env)
        for i in range(len(args)):
            env.vars[fn.params[i]] = args[i]
        return self.execute(Frame(fn.code, env, len(self.stack)))

    def unwind(self, frame, value):
        # A guest exception: jump to the innermost handler of this frame or re-raise to the caller.
        if len(frame.handlers) == 0:
            truncate(self.stack, frame.base)
            raise Thrown(value)
        h = frame.handlers.pop()
        truncate(self.stack, h.stack_size)
        frame.env = h.env
        self.stack.append(value)
        frame.pc = h.target

    def execute(self, frame):
        stack = self.stack
        while True:
            op, arg = frame.code.ops[frame.pc]
            line = frame.code.lines[frame.pc]
            frame.pc += 1
            self.steps += 1
            if len(stack) > self.max_stack:
                self.max_stack = len(stack)
            try:
                if op == "const":
                    stack.append(arg)
                elif op == "load":
                    stack.append(frame.env.get(arg, line))
                elif op == "define":
                    frame.env.vars[arg] = stack.pop()
                elif op == "store":
                    frame.env.set(arg, stack.pop(), line)
                elif op == "pop":
                    stack.pop()
                elif op == "dup":
                    stack.append(stack[-1])
                elif op == "binary":
                    b = stack.pop()
                    a = stack.pop()
                    stack.append(binary(arg, a, b, line))
                elif op == "not":
                    stack.append(not truthy(stack.pop()))
                elif op == "neg":
                    v = stack.pop()
                    if type_name(v) != "int":
                        raise GuestError("cannot negate %s" % type_name(v), line)
                    stack.append(-v)
                elif op == "jump":
                    frame.pc = arg
                elif op == "jump_false":
                    if not truthy(stack.pop()):
                        frame.pc = arg
                elif op == "jump_true":
                    if truthy(stack.pop()):
                        frame.pc = arg
                elif op == "push_scope":
                    frame.env = Env(frame.env)
                elif op == "pop_scope":
                    for _ in range(arg):
                        frame.env = frame.env.parent
                elif op == "call":
                    args = stack[len(stack) - arg:]
                    truncate(stack, len(stack) - arg)
                    fn = stack.pop()
                    if isinstance(fn, Closure) and len(self.stack) > 4000:
                        raise GuestError("stack overflow in %s" % fn.name, line)
                    stack.append(self.call(fn, args, line))
                elif op == "return":
                    value = stack.pop()
                    truncate(stack, frame.base)
                    return value
                elif op == "index":
                    key = stack.pop()
                    obj = stack.pop()
                    stack.append(index_get(obj, key, line))
                elif op == "setindex":
                    value = stack.pop()
                    key = stack.pop()
                    obj = stack.pop()
                    index_set(obj, key, value, line)
                elif op == "list":
                    items = stack[len(stack) - arg:]
                    truncate(stack, len(stack) - arg)
                    stack.append(items)
                elif op == "dict":
                    flat = stack[len(stack) - 2 * arg:]
                    truncate(stack, len(stack) - 2 * arg)
                    d = {}
                    for i in range(0, len(flat), 2):
                        d[flat[i]] = flat[i + 1]
                    stack.append(d)
                elif op == "closure":
                    stack.append(Closure(arg.name, arg.params, None, frame.env, arg))
                elif op == "try":
                    frame.handlers.append(Handler(arg, len(stack), frame.env))
                elif op == "end_try":
                    frame.handlers.pop()
                elif op == "throw":
                    self.unwind(frame, stack.pop())
                else:
                    raise GuestError("bad op " + op, line)
            except Thrown as t:
                self.unwind(frame, t.value)
            except GuestError as g:
                if len(frame.handlers) == 0:
                    truncate(stack, frame.base)
                    raise
                self.unwind(frame, g.msg)


# ---------------------------------------------------------------- programs

PROGRAMS = []

PROGRAMS.append(["fib and loops", """
fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
let xs = [];
let i = 0;
while i < 15 { push(xs, fib(i)); i = i + 1; }
print(xs);
let total = 0;
i = 0;
while true {
    i = i + 1;
    if i % 3 == 0 { continue; }
    if i > 20 { break; }
    total = total + i;
}
print("total", total);
"""])

PROGRAMS.append(["closures", """
fn counter(start) {
    let n = start;
    return fn() { n = n + 1; return n; };
}
let a = counter(10);
let b = counter(100);
a(); a(); b();
print(a(), b());
fn compose(f, g) { return fn(x) { return f(g(x)); }; }
let inc = fn(x) { return x + 1; };
let dbl = fn(x) { return x * 2; };
print(compose(inc, dbl)(5), compose(dbl, inc)(5));
let adders = [];
let k = 0;
while k < 4 {
    let j = k;
    push(adders, fn(x) { return x + j; });
    k = k + 1;
}
let out = [];
let m = 0;
while m < len(adders) { push(out, adders[m](100)); m = m + 1; }
print(out);
"""])

PROGRAMS.append(["strings and dicts", """
let text = "the quick brown fox jumps over the lazy dog the end";
let words = split(text, " ");
let counts = {};
let i = 0;
while i < len(words) {
    let w = words[i];
    if type(counts) == "dict" {
        let seen = 0;
        let ks = keys(counts);
        let j = 0;
        while j < len(ks) { if ks[j] == w { seen = 1; break; } j = j + 1; }
        if seen { counts[w] = counts[w] + 1; } else { counts[w] = 1; }
    }
    i = i + 1;
}
print(counts);
let sorted = sort_by(keys(counts), fn(w) { return 0 - counts[w]; });
print(join(sorted, ","));
let caesar = "";
let p = 0;
let msg = "Hello, World";
while p < len(msg) {
    let c = ord(msg[p]);
    if c >= 97 and c <= 122 { c = (c - 97 + 3) % 26 + 97; }
    if c >= 65 and c <= 90 { c = (c - 65 + 3) % 26 + 65; }
    caesar = caesar + chr(c);
    p = p + 1;
}
print(caesar, upper(caesar), "len=" + str(len(caesar)));
print("ab" * 3, "x" + 1 + [1, "two"], {"k": [1, {"n": nil}]});
"""])

PROGRAMS.append(["errors and try", """
fn risky(n) {
    if n == 0 { throw "zero!"; }
    if n == 1 { return 10 / (n - 1); }
    if n == 2 { return [1, 2][5]; }
    if n == 3 { throw {"code": 3, "why": "custom"}; }
    return n * 2;
}
let n = 0;
while n < 5 {
    try { print("ok", risky(n)); } catch e { print("caught", n, e); }
    n = n + 1;
}
fn deep(d) { if d == 0 { throw "bottom"; } return deep(d - 1) + 1; }
try { deep(30); } catch e { print("from deep:", e); }
fn nested() {
    let log = [];
    try {
        try { throw "inner"; } catch e { push(log, "1:" + e); throw "rethrown"; }
    } catch e { push(log, "2:" + e); }
    return log;
}
print(nested());
let i = 0;
let got = [];
while i < 6 {
    try {
        if i % 2 == 0 { throw i; }
        push(got, i);
    } catch e {
        if e == 4 { break; }
        push(got, 0 - e);
    }
    i = i + 1;
}
print(got, i);
print(-7 / 2, -7 % 2, 7 / -2, 7 % -2);
"""])

PROGRAMS.append(["sort and data", """
fn qsort(xs) {
    if len(xs) <= 1 { return xs; }
    let pivot = xs[0];
    let lo = []; let hi = []; let eq = [];
    let i = 0;
    while i < len(xs) {
        let x = xs[i];
        if x < pivot { push(lo, x); } else { if x > pivot { push(hi, x); } else { push(eq, x); } }
        i = i + 1;
    }
    return qsort(lo) + eq + qsort(hi);
}
let seed = 12345;
fn rnd() { seed = (seed * 1103515245 + 12345) % 2147483648; return seed; }
let data = [];
let i = 0;
while i < 200 { push(data, rnd() % 1000); i = i + 1; }
let s = qsort(data);
let ok = true;
i = 1;
while i < len(s) { if s[i - 1] > s[i] { ok = false; } i = i + 1; }
print(len(s), ok, s[0], s[99], s[199]);
let people = [{"name": "ana", "age": 31}, {"name": "rui", "age": 25}, {"name": "eva", "age": 31},
              {"name": "zé", "age": 19}];
let by_age = sort_by(people, fn(p) { return p.age; });
let names = [];
i = 0;
while i < len(by_age) { push(names, by_age[i].name + "/" + str(by_age[i].age)); i = i + 1; }
print(join(names, " "));
let grid = [];
let y = 0;
while y < 5 {
    let row = [];
    let x = 0;
    while x < 5 { push(row, (x * y) % 4); x = x + 1; }
    push(grid, row);
    y = y + 1;
}
grid[2][3] = 9;
print(grid);
"""])

PROGRAMS.append(["guest errors", """
print("before");
let x = [1, 2, 3];
print(x[1] + undefined_name);
"""])

PROGRAMS.append(["bad arity", """
fn two(a, b) { return a + b; }
print(two(1));
"""])

PROGRAMS.append(["uncaught throw", """
fn f() { throw ["boom", 42]; }
f();
"""])

PROGRAMS.append(["syntax error", """
let a = (1 + ;
"""])



# ---------------------------------------------------------------- tools over the compiled code (host features)

def disassemble(code, out, depth):
    pad = "  " * depth
    out.append(f"{pad}code {code.name!r} params={code.params} ops={len(code.ops)}")
    for i in range(len(code.ops)):
        op = code.ops[i][0]
        arg = code.ops[i][1]
        if isinstance(arg, Code):
            out.append(f"{pad}{i:4d} {op:<11}<code {arg.name}>  ; line {code.lines[i]}")
            disassemble(arg, out, depth + 1)
        elif arg is None:
            out.append("%s%4d %-11s ; line %d" % (pad, i, op, code.lines[i]))
        else:
            out.append("{0}{1:>4} {2:<11}{3!r:>8} ; line {4}".format(pad, i, op, arg, code.lines[i]))


def op_profile(code, counts):
    for pair in code.ops:
        counts[pair[0]] = counts.get(pair[0], 0) + 1
        if isinstance(pair[1], Code):
            op_profile(pair[1], counts)
    return counts


def peephole(code):
    # fold `const a; const b; binary op` into one const when both are ints; jumps are renumbered
    changed = 0
    keep = []
    i = 0
    n = len(code.ops)
    targets = set()
    for pair in code.ops:
        if pair[0].startswith("jump") or pair[0] == "try":
            targets.add(pair[1])
    new_index = {}
    while i < n:
        new_index[i] = len(keep)
        a = code.ops[i]
        if (i + 2 < n and a[0] == "const" and code.ops[i + 1][0] == "const" and code.ops[i + 2][0] == "binary"
                and (i + 1) not in targets and (i + 2) not in targets
                and type_name(a[1]) == "int" and type_name(code.ops[i + 1][1]) == "int"
                and code.ops[i + 2][1] in ["+", "-", "*"]):
            v = binary(code.ops[i + 2][1], a[1], code.ops[i + 1][1], code.lines[i])
            keep.append([["const", v], code.lines[i]])
            new_index[i + 1] = len(keep) - 1
            new_index[i + 2] = len(keep) - 1
            i += 3
            changed += 1
            continue
        keep.append([[a[0], a[1]], code.lines[i]])
        i += 1
    new_index[n] = len(keep)
    code.ops = []
    code.lines = []
    for item in keep:
        pair = item[0]
        if pair[0].startswith("jump") or pair[0] == "try":
            pair[1] = new_index[pair[1]]
        elif isinstance(pair[1], Code):
            changed += peephole(pair[1])
        code.ops.append(pair)
        code.lines.append(item[1])
    return changed


def host_features():
    print("== host features")
    tree = Parser("""
fn area(w, h) { return w * h + 2 * 3 - 1; }
let k = 10;
while k > 0 { k = k - 3; if k == 4 { break; } }
print(area(k, 2 + 5), [1 + 2, "s"], {"a": 4 * 4});
""").program()
    code = Compiler().compile_function("<main>", [], tree)
    lines = []
    disassemble(code, lines, 0)
    for l in lines[:14]:
        print("  " + l)
    prof = op_profile(code, {})
    ranked = sorted(prof.items(), key=lambda kv: (-kv[1], kv[0]))
    print("  profile:", ", ".join([f"{k}={v}" for k, v in ranked[:6]]))
    before = len(code.ops)
    folded = peephole(code)
    print(f"  peephole folded {folded}, ops {before} -> {len(code.ops)}")
    truncate(OUTPUT, 0)
    vm = StackVM()
    vm.call(Closure("<main>", [], None, global_env(), code), [], 1)
    print("  after peephole:", OUTPUT[0])
    tw_out = run_engine(TreeWalker(), tree)[0]
    print("  same as tree walker:", tw_out[0] == OUTPUT[0])

    # strings, formatting, numbers
    words = "  Alpha,beta;;Gamma , delta  ".strip()
    parts = [w.strip().lower() for w in words.replace(";", ",").split(",") if w.strip()]
    print("  parts", parts, "|".join(parts).center(31, "*"))
    print("  find", words.find("beta"), words.rfind("a"), words.count("a"), "Gamma" in words, words.partition(";;"))
    print("  pad [%-6s] [%6s] [%06d] [%+d] [%x] [%o] [%.3e]" % ("ab", "cd", 42, 7, 255, 8, 12345.678))
    print(f"  f [{'x':^7}] [{3.14159:8.3f}] [{-5:>4}] [{1234567:,}] [{0.25:.0%}] [{255:#x}] [{5:b}]")
    print("  slices", "abcdefg"[::-1], "abcdefg"[1:6:2], "abcdefg"[-3:], [1, 2, 3, 4, 5][::-2], "abc"[5:])
    print("  ints", int("ff", 16), int("-101", 2), hex(-255), bin(10), oct(64), divmod(-17, 5), divmod(17, -5))
    print("  round", round(2.5), round(3.5), round(-0.5), round(2.675, 2), round(1234.5678, -2), abs(-3.5))
    print("  minmax", min([3, 1, 2]), max("hello"), max([[1, 2], [1, 3]]), min([5, -9, 3], key=abs),
          sorted(["bb", "a", "ccc", "dd"], key=len, reverse=True))
    print("  anyall", any([0, "", None]), all([1, "x", [0]]), any(x > 3 for x in [1, 5]), sum(x * x for x in range(5)))
    s1 = {1, 2, 3, 4}
    s2 = {3, 4, 5}
    print("  sets", sorted(s1 & s2), sorted(s1 | s2), sorted(s1 - s2), sorted(s1 ^ s2), {3, 4} <= s1, len(s1))
    pairs = list(zip("abc", range(10), [True, False, True]))
    print("  zip", pairs, list(enumerate("xy", 5)), dict(zip(["a", "b"], [1, 2])))
    grid = {(x, y): x * 10 + y for x in range(3) for y in range(3) if x != y}
    print("  dictcomp", len(grid), grid[(2, 1)], sorted(grid.items())[:3], {v: k for k, v in {"a": 1, "b": 2}.items()})
    nested = [[c * r for c in range(r)] for r in range(1, 5)]
    print("  nested", nested, [x for row in nested for x in row if x % 2 == 0])

    # exceptions through frames, finally, re-raise with a different type
    def level3(x):
        if x == 0:
            raise ValueError("zero")
        if x == 1:
            return {"a": 1}.pop("missing")
        return 10 // (x - 2)

    def level2(x, log):
        try:
            return level3(x)
        finally:
            log.append("f%d" % x)

    def level1(x):
        log = []
        try:
            r = level2(x, log)
            log.append("r=" + str(r))
        except ValueError as e:
            log.append("VE:" + str(e))
        except KeyError as e:
            log.append("KE:" + repr(e.args[0]))
        except ZeroDivisionError:
            log.append("ZD")
        else:
            log.append("else")
        return log

    for x in range(4):
        print("  exc", x, level1(x))

    def wraps():
        try:
            try:
                raise KeyError("k")
            except KeyError:
                raise RuntimeError("wrapped")
        except RuntimeError as e:
            return "got " + str(e)

    print("  rewrap", wraps())

    def finally_wins():
        for i in range(3):
            try:
                if i == 1:
                    return "from try %d" % i
            finally:
                if i == 1:
                    print("  finally runs before the return")
        return "end"

    print("  finally", finally_wins())

    # generators feeding generators
    def numbers(n):
        for i in range(n):
            yield i

    def evens(src):
        for v in src:
            if v % 2 == 0:
                yield v

    def windows(src, size):
        buf = []
        for v in src:
            buf.append(v)
            if len(buf) == size:
                yield list(buf)
                buf.pop(0)

    print("  gens", list(windows(evens(numbers(15)), 3)))
    toks = tokenize("let a = [1, \"x\"];")
    first = next(toks)
    rest = [t.kind for t in toks]
    print("  lazy tokens", first, rest)


# ---------------------------------------------------------------- random programs: both engines and the host must agree

class Lcg:
    def __init__(self, seed):
        self.state = seed

    def next(self, n):
        self.state = (self.state * 1103515245 + 12345) % 2147483648
        return (self.state >> 8) % n


def gen_expr(rng, depth, names):
    r = rng.next(10)
    if depth <= 0 or r < 3:
        if len(names) > 0 and rng.next(2) == 0:
            return names[rng.next(len(names))]
        return str(rng.next(50))
    if r < 8:
        op = ["+", "-", "*", "/", "%", "+", "-", "*", "and", "or"][rng.next(10)]
        return "(" + gen_expr(rng, depth - 1, names) + " " + op + " " + gen_expr(rng, depth - 1, names) + ")"
    if r == 8:
        return "-" + gen_expr(rng, depth - 1, names)
    return "[" + gen_expr(rng, depth - 1, names) + ", " + gen_expr(rng, depth - 1, names) + "][" + str(rng.next(2)) + "]"


def host_value(src, env):
    # evaluate the guest expression with the host language, as a third opinion
    node = Parser(src + ";").statement().a
    return host_eval(node, env)


def host_eval(e, env):
    k = e.kind
    if k == "num":
        return e.a
    if k == "var":
        return env[e.a]
    if k == "unary":
        v = host_eval(e.b, env)
        if type_name(v) != "int":
            raise GuestError("cannot negate %s" % type_name(v), e.line)
        return -v
    if k == "list":
        return [host_eval(x, env) for x in e.a]
    if k == "index":
        return index_get(host_eval(e.a, env), host_eval(e.b, env), e.line)
    if k == "binop":
        if e.a == "and":
            l = host_eval(e.b, env)
            return host_eval(e.c, env) if truthy(l) else l
        if e.a == "or":
            l = host_eval(e.b, env)
            return l if truthy(l) else host_eval(e.c, env)
        return binary(e.a, host_eval(e.b, env), host_eval(e.c, env), e.line)
    raise GuestError("host cannot eval " + k, e.line)


def fuzz(count):
    print("== random programs")
    rng = Lcg(2026)
    agree = 0
    errors = 0
    for case in range(count):
        names = ["a", "b", "c"]
        env = {"a": rng.next(100) - 50, "b": rng.next(7), "c": rng.next(1000)}
        exprs = [gen_expr(rng, 4, names) for _ in range(3)]
        exprs[1] = "(%s %s %s)" % (exprs[1], ["<", "==", "!=", ">="][rng.next(4)], gen_expr(rng, 2, names))
        src = "let a = %d; let b = %d; let c = %d;\n" % (env["a"], env["b"], env["c"])
        src += "let i = 0; let acc = [];\n"
        src += "while i < 3 { push(acc, %s); a = a + i; i = i + 1; }\n" % exprs[0]
        src += "fn f(a, b) { if %s { return %s; } return %s; }\n" % (exprs[1], exprs[2], exprs[0])
        src += "print(acc, f(b, c), f(c, a));\n"
        expected = []
        status = "ok"
        try:
            host_env = dict(env)
            acc = []
            for i in range(3):
                acc.append(host_value(exprs[0], host_env))
                host_env["a"] = binary("+", host_env["a"], i, 0)
            def hf(x, y):
                local = {"a": x, "b": y, "c": host_env["c"]}
                if truthy(host_value(exprs[1], local)):
                    return host_value(exprs[2], local)
                return host_value(exprs[0], local)
            expected = [" ".join([show(acc), show(hf(host_env["b"], host_env["c"])), show(hf(host_env["c"], host_env["a"]))])]
        except GuestError as g:
            status = "error"
        tree = Parser(src).program()
        r1 = run_engine(TreeWalker(), tree)
        r2 = run_engine(StackVM(), tree)
        code = Compiler().compile_function("<main>", [], tree)
        peephole(code)
        truncate(OUTPUT, 0)
        try:
            StackVM().call(Closure("<main>", [], None, global_env(), code), [], 1)
            r3 = [list(OUTPUT), "ok"]
        except GuestError as g:
            r3 = [list(OUTPUT), "error at line %d: %s" % (g.line, g.msg)]
        s1 = "ok" if r1[1] == "ok" else "error"
        same = r1 == r2 and r2 == r3 and s1 == status and (status == "error" or r1[0] == expected)
        if same:
            agree += 1
        else:
            print("  case %d differs" % case)
            print("  " + src.replace("\n", "\n  "))
            print("  host:", expected, status)
            print("  tree:", r1)
            print("  vm:  ", r2)
            print("  peep:", r3)
        if status == "error":
            errors += 1
        if case % 250 == 0:
            print("  case %d: %s" % (case, (r1[0] + [r1[1]])[0]))
    print("  %d of %d agree (%d raise a guest error)" % (agree, count, errors))



# ---------------------------------------------------------------- value objects with dunders

class Span:
    def __init__(self, lo, hi):
        if lo > hi:
            raise ValueError("bad span %d..%d" % (lo, hi))
        self.lo = lo
        self.hi = hi

    def __eq__(self, other):
        return isinstance(other, Span) and self.lo == other.lo and self.hi == other.hi

    def __hash__(self):
        return hash((self.lo, self.hi))

    def __lt__(self, other):
        return (self.lo, self.hi) < (other.lo, other.hi)

    def __len__(self):
        return self.hi - self.lo

    def __contains__(self, x):
        return self.lo <= x < self.hi

    def __iter__(self):
        i = self.lo
        while i < self.hi:
            yield i
            i += 1

    def __getitem__(self, i):
        if i < 0:
            i += len(self)
        if i < 0 or i >= len(self):
            raise IndexError("span index")
        return self.lo + i

    def __bool__(self):
        return self.hi > self.lo

    def __add__(self, other):
        if isinstance(other, int):
            return Span(self.lo + other, self.hi + other)
        return Span(min(self.lo, other.lo), max(self.hi, other.hi))

    def __radd__(self, other):
        if other == 0:
            return self
        return self.__add__(other)

    def __repr__(self):
        return "Span(%d, %d)" % (self.lo, self.hi)

    def __str__(self):
        return "[%d..%d)" % (self.lo, self.hi)


class NamedSpan(Span):
    KIND = "named"

    def __init__(self, name, lo, hi):
        super().__init__(lo, hi)
        self.name = name

    def __repr__(self):
        return "%s:%s" % (self.name, Span.__repr__(self))

    def describe(self):
        return "%s %s %s len=%d" % (self.KIND, self.name, str(self), len(self))


class Marker(NamedSpan):
    KIND = "marker"

    def __init__(self, name, at):
        NamedSpan.__init__(self, name, at, at)

    def describe(self):
        return "marker " + self.name + " @" + str(self.lo) + " / " + NamedSpan.describe(self)


def objects():
    print("== objects")
    spans = [Span(5, 9), NamedSpan("b", 1, 4), Span(1, 4), Marker("m", 7), NamedSpan("a", 5, 9), Span(0, 0)]
    print("  sorted", sorted(spans), sorted(spans, reverse=True)[0])
    print("  eq", Span(1, 4) == NamedSpan("x", 1, 4), Span(1, 4) != Span(1, 5), spans.index(Span(1, 4)),
          spans.count(Span(5, 9)), Span(1, 2) in spans)
    table = {}
    for sp in spans:
        table[sp] = table.get(sp, 0) + 1
    print("  dict keys", len(table), table[Span(1, 4)], table[Span(5, 9)], sorted(table.values()))
    uniq = set(spans)
    print("  set", len(uniq), Span(7, 7) in uniq, sorted(uniq)[:2])
    print("  len/iter", len(spans[0]), list(spans[0]), 6 in spans[0], 9 in spans[0], spans[0][-1], spans[0][1])
    try:
        print(spans[0][4])
    except IndexError as e:
        print("  IndexError", e)
    print("  bool", [bool(x) for x in spans], [str(x) for x in spans if x])
    print("  add", Span(1, 2) + Span(5, 6), Span(1, 2) + 10, 0 + Span(3, 4) + Span(1, 2) + Span(8, 9))
    print("  describe", [x.describe() for x in spans if isinstance(x, NamedSpan)])
    print("  kinds", type(Span(0, 1)).__name__, type(spans[3]).__name__, isinstance(spans[3], Span),
          isinstance(spans[0], NamedSpan), NamedSpan.KIND, Marker.KIND, spans[3].KIND)
    print("  repr in containers", [spans[1], {"k": spans[3]}], "%r / %s" % (spans[1], spans[1]))
    try:
        Span(3, 1)
    except ValueError as e:
        print("  ValueError", e)
    total = 0
    for sp in sorted(uniq):
        for x in sp:
            total += x
    print("  walk", total, max(spans), min(spans, key=len), sorted(spans, key=lambda s: (-len(s), repr(s)))[:3])


def run_engine(engine, tree):
    truncate(OUTPUT, 0)
    try:
        engine.run(tree)
        status = "ok"
    except GuestError as g:
        status = "error at line %d: %s" % (g.line, g.msg)
    except Thrown as t:
        status = "uncaught throw: " + show(t.value)
    return [list(OUTPUT), status]


def main():
    total_steps = 0
    for prog in PROGRAMS:
        title = prog[0]
        print("== " + title)
        try:
            tree = Parser(prog[1]).program()
        except GuestError as g:
            print("parse error at line %d: %s" % (g.line, g.msg))
            continue
        tw = TreeWalker()
        r1 = run_engine(tw, tree)
        vm = StackVM()
        r2 = run_engine(vm, tree)
        for line in r1[0]:
            print("  " + line)
        print("  -> " + r1[1])
        if r1[0] != r2[0] or r1[1] != r2[1]:
            print("  MISMATCH between engines")
            for line in r2[0]:
                print("  vm: " + line)
            print("  vm -> " + r2[1])
        total_steps += tw.steps + vm.steps
        print("  steps: tree %d, vm %d, vm stack %d" % (tw.steps, vm.steps, vm.max_stack))
    print("total steps", total_steps)
    host_features()
    objects()
    fuzz(1500)


main()
