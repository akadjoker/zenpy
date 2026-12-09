# In-memory SQL database: tokenizer, recursive-descent parser, typed columns with NULL semantics, B-tree
# indexes, a small query planner, transactions with an undo log, CSV export/import, and generated queries
# checked against a brute-force evaluator. The same file runs in CPython and in zen; the output must match
# line by line.

import os


LEVEL = os.getenv("SQLDB_LEVEL") or "full"
SMALL = LEVEL == "small"


# ---------------------------------------------------------------- errors

class SqlError(Exception):
    def __init__(self, msg, pos=-1):
        super().__init__(msg)
        self.msg = msg
        self.pos = pos


class SqlSyntaxError(SqlError):
    pass


class SqlNameError(SqlError):
    pass


class SqlTypeError(SqlError):
    pass


class SqlConstraintError(SqlError):
    pass


class SqlTxnError(SqlError):
    pass


# ---------------------------------------------------------------- values

def vkind(v):
    if v is None:
        return "null"
    if isinstance(v, str):
        return "text"
    if isinstance(v, float):
        return "real"
    if isinstance(v, int):
        return "int"
    return "?"


def sql_literal(v):
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def fmt_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def display(v):
    if isinstance(v, str):
        return v.replace("\n", "\\n")
    return fmt_value(v)


def sort_key(v):
    if v is None:
        return (0, 0)
    if isinstance(v, str):
        return (2, v)
    return (1, v)


def sql_compare(a, b):
    ka = vkind(a)
    kb = vkind(b)
    if (ka == "text") != (kb == "text"):
        raise SqlTypeError("cannot compare %s with %s" % (ka, kb))
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def truth(v):
    if v is None:
        return None
    if isinstance(v, str):
        raise SqlTypeError("text used as a condition: %s" % sql_literal(v))
    return 1 if v != 0 else 0


def int_div(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def arith(op, a, b):
    if a is None or b is None:
        return None
    if op == "||":
        return fmt_value(a) + fmt_value(b)
    if isinstance(a, str) or isinstance(b, str):
        raise SqlTypeError("cannot apply '%s' to %s and %s" % (op, vkind(a), vkind(b)))
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if b == 0:
        raise SqlError("division by zero")
    if op == "/":
        if isinstance(a, int) and isinstance(b, int):
            return int_div(a, b)
        return a / b
    if isinstance(a, float) or isinstance(b, float):
        raise SqlTypeError("'%%' needs integers, got %s and %s" % (vkind(a), vkind(b)))
    return a - b * int_div(a, b)


def like_match(text, pat):
    s = text.lower()
    p = pat.lower()
    n = len(s)
    prev = [False] * (n + 1)
    prev[0] = True
    for j in range(len(p)):
        cur = [False] * (n + 1)
        pc = p[j]
        if pc == "%":
            cur[0] = prev[0]
            for i in range(1, n + 1):
                cur[i] = cur[i - 1] or prev[i]
        else:
            for i in range(1, n + 1):
                cur[i] = prev[i - 1] and (pc == "_" or pc == s[i - 1])
        prev = cur
    return prev[n]


CMP_OPS = ["=", "<>", "<", "<=", ">", ">="]
FLIP = {"=": "=", "<": ">", "<=": ">=", ">": "<", ">=": "<="}


def cmp_result(op, c):
    if op == "=":
        return 1 if c == 0 else 0
    if op == "<>":
        return 1 if c != 0 else 0
    if op == "<":
        return 1 if c < 0 else 0
    if op == "<=":
        return 1 if c <= 0 else 0
    if op == ">":
        return 1 if c > 0 else 0
    return 1 if c >= 0 else 0


# ---------------------------------------------------------------- tokenizer

KEYWORDS = set(("SELECT FROM WHERE INSERT INTO VALUES CREATE TABLE INDEX UNIQUE ON UPDATE SET DELETE JOIN INNER "
                "LEFT OUTER AS AND OR NOT NULL IS IN BETWEEN LIKE GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET "
                "DISTINCT BEGIN COMMIT ROLLBACK INT INTEGER REAL TEXT PRIMARY KEY EXPLAIN").split())


class Token:
    def __init__(self, kind, value, pos, text):
        self.kind = kind
        self.value = value
        self.pos = pos
        self.text = text

    def __repr__(self):
        return "%s:%s@%d" % (self.kind, self.text, self.pos)


def tokenize(sql):
    toks = []
    i = 0
    n = len(sql)
    while i < n:
        c = sql[i]
        if c in " \t\r\n":
            i += 1
            continue
        if c == "-" and sql[i + 1:i + 2] == "-":
            while i < n and sql[i] != "\n":
                i += 1
            continue
        start = i
        if c.isdigit() or (c == "." and sql[i + 1:i + 2].isdigit()):
            dot = False
            while i < n and (sql[i].isdigit() or (sql[i] == "." and not dot)):
                if sql[i] == ".":
                    dot = True
                i += 1
            if i < n and (sql[i].isalpha() or sql[i] == "_"):
                raise SqlSyntaxError("malformed number", start)
            text = sql[start:i]
            toks.append(Token("NUM", float(text) if dot else int(text), start, text))
        elif c.isalpha() or c == "_":
            while i < n and (sql[i].isalnum() or sql[i] == "_"):
                i += 1
            word = sql[start:i]
            up = word.upper()
            if up in KEYWORDS:
                toks.append(Token("KW", up, start, word))
            else:
                toks.append(Token("ID", word.lower(), start, word))
        elif c == "'":
            i += 1
            parts = []
            closed = False
            while i < n:
                if sql[i] == "'":
                    if sql[i + 1:i + 2] == "'":
                        parts.append("'")
                        i += 2
                        continue
                    closed = True
                    i += 1
                    break
                parts.append(sql[i])
                i += 1
            if not closed:
                raise SqlSyntaxError("unterminated string literal", start)
            toks.append(Token("STR", "".join(parts), start, sql[start:i]))
        else:
            two = sql[i:i + 2]
            if two in ["<=", ">=", "<>", "!=", "||"]:
                toks.append(Token("OP", "<>" if two == "!=" else two, start, two))
                i += 2
            elif c in "(),*+-/%<>=.;":
                toks.append(Token("OP", c, start, c))
                i += 1
            else:
                raise SqlSyntaxError("unexpected character %r" % c, start)
    toks.append(Token("EOF", None, n, ""))
    return toks


# ---------------------------------------------------------------- expressions

PREC = {"OR": 1, "AND": 2, "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4, "+": 5, "-": 5, "||": 5,
        "*": 6, "/": 6, "%": 6}


class Expr:
    def children(self):
        return []

    def walk(self):
        yield self
        for c in self.children():
            for n in c.walk():
                yield n

    def is_agg(self):
        return False

    def contains_agg(self):
        return any(n.is_agg() for n in self.walk())

    def col_refs(self):
        return [n for n in self.walk() if isinstance(n, Col)]

    def prec(self):
        return 9


class Lit(Expr):
    def __init__(self, value):
        self.value = value

    def unparse(self):
        return sql_literal(self.value)

    def compile(self, scope):
        v = self.value
        return lambda row: v


class Col(Expr):
    def __init__(self, tname, cname):
        self.tname = tname
        self.cname = cname

    def unparse(self):
        return self.tname + "." + self.cname if self.tname else self.cname

    def compile(self, scope):
        i = scope.resolve(self.tname, self.cname)
        return lambda row: row[i]


class Unary(Expr):
    def __init__(self, op, operand):
        self.op = op
        self.operand = operand

    def children(self):
        return [self.operand]

    def prec(self):
        return 3 if self.op == "NOT" else 7

    def unparse(self):
        inner = self.operand.unparse()
        if self.operand.prec() < self.prec():
            inner = "(" + inner + ")"
        return "NOT " + inner if self.op == "NOT" else "-" + inner

    def compile(self, scope):
        f = self.operand.compile(scope)
        if self.op == "-":
            def neg(row):
                v = f(row)
                if v is None:
                    return None
                if isinstance(v, str):
                    raise SqlTypeError("cannot negate text")
                return -v
            return neg

        def inv(row):
            t = truth(f(row))
            if t is None:
                return None
            return 1 - t
        return inv


class Bin(Expr):
    def __init__(self, op, left, right):
        self.op = op
        self.left = left
        self.right = right

    def children(self):
        return [self.left, self.right]

    def prec(self):
        return PREC[self.op]

    def unparse(self):
        p = self.prec()
        a = self.left.unparse()
        b = self.right.unparse()
        if self.left.prec() < p:
            a = "(" + a + ")"
        if self.right.prec() <= p and not isinstance(self.right, Lit) and not isinstance(self.right, Col):
            b = "(" + b + ")"
        return "{} {} {}".format(a, self.op, b)

    def compile(self, scope):
        lf = self.left.compile(scope)
        rf = self.right.compile(scope)
        op = self.op
        if op == "AND":
            def f_and(row):
                a = truth(lf(row))
                if a == 0:
                    return 0
                b = truth(rf(row))
                if b == 0:
                    return 0
                if a is None or b is None:
                    return None
                return 1
            return f_and
        if op == "OR":
            def f_or(row):
                a = truth(lf(row))
                if a == 1:
                    return 1
                b = truth(rf(row))
                if b == 1:
                    return 1
                if a is None or b is None:
                    return None
                return 0
            return f_or
        if op in CMP_OPS:
            def f_cmp(row):
                a = lf(row)
                if a is None:
                    return None
                b = rf(row)
                if b is None:
                    return None
                return cmp_result(op, sql_compare(a, b))
            return f_cmp
        return lambda row: arith(op, lf(row), rf(row))


class IsNull(Expr):
    def __init__(self, operand, negated):
        self.operand = operand
        self.negated = negated

    def children(self):
        return [self.operand]

    def prec(self):
        return 4

    def unparse(self):
        return self.operand.unparse() + (" IS NOT NULL" if self.negated else " IS NULL")

    def compile(self, scope):
        f = self.operand.compile(scope)
        neg = self.negated
        return lambda row: 1 if (f(row) is None) != neg else 0


class Between(Expr):
    def __init__(self, operand, lo, hi, negated):
        self.operand = operand
        self.lo = lo
        self.hi = hi
        self.negated = negated

    def children(self):
        return [self.operand, self.lo, self.hi]

    def prec(self):
        return 4

    def unparse(self):
        word = " NOT BETWEEN " if self.negated else " BETWEEN "
        return self.operand.unparse() + word + self.lo.unparse() + " AND " + self.hi.unparse()

    def compile(self, scope):
        f = self.operand.compile(scope)
        lof = self.lo.compile(scope)
        hif = self.hi.compile(scope)
        neg = self.negated

        def f_between(row):
            v = f(row)
            lo = lof(row)
            hi = hif(row)
            if v is None or lo is None or hi is None:
                return None
            inside = sql_compare(v, lo) >= 0 and sql_compare(v, hi) <= 0
            return 1 if inside != neg else 0
        return f_between


class InList(Expr):
    def __init__(self, operand, items, negated):
        self.operand = operand
        self.items = items
        self.negated = negated

    def children(self):
        return [self.operand] + self.items

    def prec(self):
        return 4

    def unparse(self):
        word = " NOT IN (" if self.negated else " IN ("
        return self.operand.unparse() + word + ", ".join([e.unparse() for e in self.items]) + ")"

    def compile(self, scope):
        f = self.operand.compile(scope)
        fs = [e.compile(scope) for e in self.items]
        neg = self.negated

        def f_in(row):
            v = f(row)
            if v is None:
                return None
            unknown = False
            for g in fs:
                w = g(row)
                if w is None:
                    unknown = True
                elif sql_compare(v, w) == 0:
                    return 0 if neg else 1
            if unknown:
                return None
            return 1 if neg else 0
        return f_in


class InSelect(Expr):
    def __init__(self, operand, query, negated):
        self.operand = operand
        self.query = query
        self.negated = negated

    def children(self):
        return [self.operand]

    def prec(self):
        return 4

    def unparse(self):
        return self.operand.unparse() + (" NOT IN (SELECT ...)" if self.negated else " IN (SELECT ...)")

    def compile(self, scope):
        f = self.operand.compile(scope)
        res = scope.db.run_select(self.query)
        if len(res.cols) != 1:
            raise SqlError("sub-select returns %d columns - expected 1" % len(res.cols))
        for line in res.plan:
            scope.notes.append("SUBQUERY " + line)
        vals = set()
        has_null = False
        for r in res.rows:
            if r[0] is None:
                has_null = True
            else:
                vals.add(r[0])
        neg = self.negated

        def f_insel(row):
            v = f(row)
            if v is None:
                return None
            if v in vals:
                return 0 if neg else 1
            if has_null:
                return None
            return 1 if neg else 0
        return f_insel


class Like(Expr):
    def __init__(self, operand, pattern, negated):
        self.operand = operand
        self.pattern = pattern
        self.negated = negated

    def children(self):
        return [self.operand, self.pattern]

    def prec(self):
        return 4

    def unparse(self):
        return self.operand.unparse() + (" NOT LIKE " if self.negated else " LIKE ") + self.pattern.unparse()

    def compile(self, scope):
        f = self.operand.compile(scope)
        pf = self.pattern.compile(scope)
        neg = self.negated

        def f_like(row):
            v = f(row)
            p = pf(row)
            if v is None or p is None:
                return None
            if not isinstance(v, str) or not isinstance(p, str):
                raise SqlTypeError("LIKE needs text, got %s" % vkind(v if not isinstance(v, str) else p))
            return 1 if like_match(v, p) != neg else 0
        return f_like


AGG_NAMES = ["count", "sum", "avg", "min", "max", "total"]
SCALAR_ARITY = {"abs": [1, 1], "upper": [1, 1], "lower": [1, 1], "length": [1, 1], "coalesce": [1, 9],
                "ifnull": [2, 2], "round": [1, 2], "substr": [2, 3]}


def call_scalar(name, vals):
    v = vals[0]
    if v is None:
        return None
    if name == "abs":
        if isinstance(v, str):
            raise SqlTypeError("abs() of text")
        return abs(v)
    if name == "upper":
        return fmt_value(v).upper()
    if name == "lower":
        return fmt_value(v).lower()
    if name == "length":
        return len(fmt_value(v))
    if name == "round":
        if isinstance(v, str):
            raise SqlTypeError("round() of text")
        nd = vals[1] if len(vals) > 1 else 0
        if nd is None:
            return None
        return round(float(v), nd)
    start = vals[1]
    if start is None:
        return None
    s = fmt_value(v)
    first = start - 1 if start > 0 else 0
    if len(vals) > 2:
        if vals[2] is None:
            return None
        return s[first:first + vals[2]]
    return s[first:]


class Func(Expr):
    def __init__(self, fname, args, star, distinct, pos):
        self.fname = fname
        self.args = args
        self.star = star
        self.distinct = distinct
        self.pos = pos
        self.slot = -1

    def children(self):
        return self.args

    def is_agg(self):
        return self.fname in AGG_NAMES

    def unparse(self):
        inner = "*" if self.star else ", ".join([a.unparse() for a in self.args])
        return "%s(%s%s)" % (self.fname, "DISTINCT " if self.distinct else "", inner)

    def compile(self, scope):
        name = self.fname
        if self.is_agg():
            if scope.agg_base < 0 or self.slot < 0:
                raise SqlError("misuse of aggregate function %s()" % name, self.pos)
            idx = scope.agg_base + self.slot
            return lambda row: row[idx]
        arity = SCALAR_ARITY.get(name)
        if arity is None:
            raise SqlNameError("no such function: %s" % name, self.pos)
        if len(self.args) < arity[0] or len(self.args) > arity[1]:
            raise SqlError("wrong number of arguments to function %s()" % name, self.pos)
        fs = [a.compile(scope) for a in self.args]
        if name == "coalesce" or name == "ifnull":
            def f_coalesce(row):
                for g in fs:
                    v = g(row)
                    if v is not None:
                        return v
                return None
            return f_coalesce
        return lambda row: call_scalar(name, [g(row) for g in fs])


def split_and(e):
    if e is None:
        return []
    if isinstance(e, Bin) and e.op == "AND":
        return split_and(e.left) + split_and(e.right)
    return [e]


# ---------------------------------------------------------------- aggregates

class Agg:
    def __init__(self, distinct):
        self.distinct = distinct
        self.seen = set()

    def feed(self, v):
        if v is None:
            return
        if self.distinct:
            if v in self.seen:
                return
            self.seen.add(v)
        self.add(v)


class CountAgg(Agg):
    def __init__(self, distinct):
        super().__init__(distinct)
        self.n = 0

    def add(self, v):
        self.n += 1

    def result(self):
        return self.n


class CountStarAgg(CountAgg):
    def feed(self, v):
        self.n += 1


class SumAgg(Agg):
    def __init__(self, distinct):
        super().__init__(distinct)
        self.total = None
        self.n = 0

    def add(self, v):
        if isinstance(v, str):
            raise SqlTypeError("%s() of text value %s" % (self.label(), sql_literal(v)))
        self.n += 1
        self.total = v if self.total is None else self.total + v

    def label(self):
        return "sum"

    def result(self):
        return self.total


class AvgAgg(SumAgg):
    def label(self):
        return "avg"

    def result(self):
        s = super().result()
        if s is None:
            return None
        return s / self.n


class TotalAgg(SumAgg):
    def label(self):
        return "total"

    def result(self):
        s = super().result()
        return 0.0 if s is None else float(s)


class MinAgg(Agg):
    def __init__(self, distinct):
        super().__init__(distinct)
        self.best = None

    def better(self, c):
        return c < 0

    def add(self, v):
        if self.best is None or self.better(sql_compare(v, self.best)):
            self.best = v

    def result(self):
        return self.best


class MaxAgg(MinAgg):
    def better(self, c):
        return c > 0


AGG_CLASSES = {"count": CountAgg, "sum": SumAgg, "avg": AvgAgg, "total": TotalAgg, "min": MinAgg, "max": MaxAgg}


# ---------------------------------------------------------------- statements

class SelectItem:
    def __init__(self, expr, alias, star, tname):
        self.expr = expr
        self.alias = alias
        self.star = star
        self.tname = tname


class TableRef:
    def __init__(self, tname, alias):
        self.tname = tname
        self.alias = alias


class JoinClause:
    def __init__(self, ref, on, left):
        self.ref = ref
        self.on = on
        self.left = left


class OrderTerm:
    def __init__(self, expr, desc):
        self.expr = expr
        self.desc = desc


class SelectStmt:
    def __init__(self):
        self.distinct = False
        self.items = []
        self.from_ref = None
        self.joins = []
        self.where = None
        self.group_by = []
        self.having = None
        self.order = []
        self.limit = None
        self.offset = None


class InsertStmt:
    def __init__(self, tname, cols, rows):
        self.tname = tname
        self.cols = cols
        self.rows = rows


class Column:
    def __init__(self, name, ctype, pk):
        self.name = name
        self.ctype = ctype
        self.pk = pk


class CreateTableStmt:
    def __init__(self, tname, cols):
        self.tname = tname
        self.cols = cols


class CreateIndexStmt:
    def __init__(self, iname, tname, cname, unique):
        self.iname = iname
        self.tname = tname
        self.cname = cname
        self.unique = unique


class UpdateStmt:
    def __init__(self, tname, sets, where):
        self.tname = tname
        self.sets = sets
        self.where = where


class DeleteStmt:
    def __init__(self, tname, where):
        self.tname = tname
        self.where = where


class TxnStmt:
    def __init__(self, word):
        self.word = word


class ExplainStmt:
    def __init__(self, query):
        self.query = query


# ---------------------------------------------------------------- parser

class Parser:
    def __init__(self, sql):
        self.sql = sql
        self.toks = tokenize(sql)
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def advance(self):
        t = self.toks[self.i]
        if t.kind != "EOF":
            self.i += 1
        return t

    def is_kw(self, *words):
        t = self.toks[self.i]
        return t.kind == "KW" and t.value in words

    def accept_kw(self, word):
        if self.is_kw(word):
            self.i += 1
            return True
        return False

    def expect_kw(self, word):
        if not self.accept_kw(word):
            self.fail("expected %s" % word)

    def is_op(self, op):
        t = self.toks[self.i]
        return t.kind == "OP" and t.value == op

    def accept_op(self, op):
        if self.is_op(op):
            self.i += 1
            return True
        return False

    def expect_op(self, op):
        if not self.accept_op(op):
            self.fail("expected '%s'" % op)

    def fail(self, what):
        t = self.peek()
        got = "end of input" if t.kind == "EOF" else "'%s'" % t.text
        raise SqlSyntaxError("%s, got %s" % (what, got), t.pos)

    def ident(self, what):
        t = self.peek()
        if t.kind != "ID":
            self.fail("expected %s" % what)
        self.i += 1
        return t.value

    def parse_statement(self):
        t = self.peek()
        if self.is_kw("SELECT"):
            stmt = self.parse_select()
        elif self.accept_kw("EXPLAIN"):
            stmt = ExplainStmt(self.parse_select())
        elif self.accept_kw("INSERT"):
            stmt = self.parse_insert()
        elif self.accept_kw("CREATE"):
            stmt = self.parse_create()
        elif self.accept_kw("UPDATE"):
            stmt = self.parse_update()
        elif self.accept_kw("DELETE"):
            stmt = self.parse_delete()
        elif self.is_kw("BEGIN", "COMMIT", "ROLLBACK"):
            stmt = TxnStmt(self.advance().value)
        else:
            self.fail("expected a statement")
            stmt = None
        self.accept_op(";")
        if self.peek().kind != "EOF":
            self.fail("expected end of statement")
        return stmt

    def parse_select(self):
        self.expect_kw("SELECT")
        q = SelectStmt()
        q.distinct = self.accept_kw("DISTINCT")
        while True:
            q.items.append(self.parse_item())
            if not self.accept_op(","):
                break
        if self.accept_kw("FROM"):
            q.from_ref = self.parse_table_ref()
            while self.is_kw("JOIN", "INNER", "LEFT"):
                left = False
                if self.accept_kw("LEFT"):
                    left = True
                    self.accept_kw("OUTER")
                else:
                    self.accept_kw("INNER")
                self.expect_kw("JOIN")
                ref = self.parse_table_ref()
                self.expect_kw("ON")
                q.joins.append(JoinClause(ref, self.parse_expr(), left))
        if self.accept_kw("WHERE"):
            q.where = self.parse_expr()
        if self.accept_kw("GROUP"):
            self.expect_kw("BY")
            q.group_by = self.parse_expr_list()
        if self.accept_kw("HAVING"):
            q.having = self.parse_expr()
        if self.accept_kw("ORDER"):
            self.expect_kw("BY")
            while True:
                e = self.parse_expr()
                desc = False
                if self.accept_kw("DESC"):
                    desc = True
                else:
                    self.accept_kw("ASC")
                q.order.append(OrderTerm(e, desc))
                if not self.accept_op(","):
                    break
        if self.accept_kw("LIMIT"):
            q.limit = self.parse_expr()
            if self.accept_kw("OFFSET"):
                q.offset = self.parse_expr()
        return q

    def parse_item(self):
        if self.accept_op("*"):
            return SelectItem(None, None, True, None)
        t = self.peek()
        nxt = self.toks[self.i + 1]
        if t.kind == "ID" and nxt.kind == "OP" and nxt.value == "." and self.toks[self.i + 2].text == "*":
            self.i += 3
            return SelectItem(None, None, True, t.value)
        e = self.parse_expr()
        alias = None
        if self.accept_kw("AS"):
            alias = self.ident("an alias")
        elif self.peek().kind == "ID":
            alias = self.advance().value
        return SelectItem(e, alias, False, None)

    def parse_table_ref(self):
        name = self.ident("a table name")
        alias = None
        if self.accept_kw("AS"):
            alias = self.ident("an alias")
        elif self.peek().kind == "ID":
            alias = self.advance().value
        return TableRef(name, alias)

    def parse_expr_list(self):
        out = [self.parse_expr()]
        while self.accept_op(","):
            out.append(self.parse_expr())
        return out

    def parse_expr(self):
        e = self.parse_and()
        while self.accept_kw("OR"):
            e = Bin("OR", e, self.parse_and())
        return e

    def parse_and(self):
        e = self.parse_not()
        while self.accept_kw("AND"):
            e = Bin("AND", e, self.parse_not())
        return e

    def parse_not(self):
        if self.accept_kw("NOT"):
            return Unary("NOT", self.parse_not())
        return self.parse_cmp()

    def parse_cmp(self):
        e = self.parse_add()
        t = self.peek()
        if t.kind == "OP" and t.value in CMP_OPS:
            self.i += 1
            return Bin(t.value, e, self.parse_add())
        if self.accept_kw("IS"):
            neg = self.accept_kw("NOT")
            self.expect_kw("NULL")
            return IsNull(e, neg)
        neg = False
        if self.is_kw("NOT") and self.toks[self.i + 1].kind == "KW" and \
                self.toks[self.i + 1].value in ["IN", "BETWEEN", "LIKE"]:
            self.i += 1
            neg = True
        if self.accept_kw("IN"):
            self.expect_op("(")
            if self.is_kw("SELECT"):
                sub = self.parse_select()
                self.expect_op(")")
                return InSelect(e, sub, neg)
            items = self.parse_expr_list()
            self.expect_op(")")
            return InList(e, items, neg)
        if self.accept_kw("BETWEEN"):
            lo = self.parse_add()
            self.expect_kw("AND")
            return Between(e, lo, self.parse_add(), neg)
        if self.accept_kw("LIKE"):
            return Like(e, self.parse_add(), neg)
        if neg:
            self.fail("expected IN, BETWEEN or LIKE")
        return e

    def parse_add(self):
        e = self.parse_mul()
        while self.is_op("+") or self.is_op("-") or self.is_op("||"):
            op = self.advance().value
            e = Bin(op, e, self.parse_mul())
        return e

    def parse_mul(self):
        e = self.parse_unary()
        while self.is_op("*") or self.is_op("/") or self.is_op("%"):
            op = self.advance().value
            e = Bin(op, e, self.parse_unary())
        return e

    def parse_unary(self):
        if self.accept_op("-"):
            e = self.parse_unary()
            if isinstance(e, Lit) and (isinstance(e.value, int) or isinstance(e.value, float)):
                return Lit(-e.value)
            return Unary("-", e)
        if self.accept_op("+"):
            return self.parse_unary()
        return self.parse_primary()

    def parse_primary(self):
        t = self.peek()
        if t.kind == "NUM" or t.kind == "STR":
            self.i += 1
            return Lit(t.value)
        if self.accept_kw("NULL"):
            return Lit(None)
        if self.accept_op("("):
            e = self.parse_expr()
            self.expect_op(")")
            return e
        if t.kind == "ID":
            self.i += 1
            if self.accept_op("("):
                return self.parse_call(t)
            if self.accept_op("."):
                return Col(t.value, self.ident("a column name"))
            return Col(None, t.value)
        self.fail("expected an expression")

    def parse_call(self, t):
        if self.accept_op("*"):
            self.expect_op(")")
            if t.value != "count":
                raise SqlSyntaxError("only count() takes *", t.pos)
            return Func("count", [], True, False, t.pos)
        distinct = self.accept_kw("DISTINCT")
        args = []
        if not self.is_op(")"):
            args = self.parse_expr_list()
        self.expect_op(")")
        return Func(t.value, args, False, distinct, t.pos)

    def parse_insert(self):
        self.expect_kw("INTO")
        name = self.ident("a table name")
        cols = []
        if self.accept_op("("):
            cols.append(self.ident("a column name"))
            while self.accept_op(","):
                cols.append(self.ident("a column name"))
            self.expect_op(")")
        self.expect_kw("VALUES")
        rows = []
        while True:
            self.expect_op("(")
            rows.append(self.parse_expr_list())
            self.expect_op(")")
            if not self.accept_op(","):
                break
        return InsertStmt(name, cols, rows)

    def parse_create(self):
        if self.accept_kw("TABLE"):
            name = self.ident("a table name")
            self.expect_op("(")
            cols = []
            while True:
                cname = self.ident("a column name")
                t = self.peek()
                if not self.is_kw("INT", "INTEGER", "REAL", "TEXT"):
                    self.fail("expected a column type")
                self.i += 1
                ctype = "INT" if t.value == "INTEGER" else t.value
                pk = False
                if self.accept_kw("PRIMARY"):
                    self.expect_kw("KEY")
                    pk = True
                cols.append(Column(cname, ctype, pk))
                if not self.accept_op(","):
                    break
            self.expect_op(")")
            return CreateTableStmt(name, cols)
        unique = self.accept_kw("UNIQUE")
        self.expect_kw("INDEX")
        iname = self.ident("an index name")
        self.expect_kw("ON")
        tname = self.ident("a table name")
        self.expect_op("(")
        cname = self.ident("a column name")
        self.expect_op(")")
        return CreateIndexStmt(iname, tname, cname, unique)

    def parse_update(self):
        name = self.ident("a table name")
        self.expect_kw("SET")
        sets = []
        while True:
            cname = self.ident("a column name")
            self.expect_op("=")
            sets.append([cname, self.parse_expr()])
            if not self.accept_op(","):
                break
        where = self.parse_expr() if self.accept_kw("WHERE") else None
        return UpdateStmt(name, sets, where)

    def parse_delete(self):
        self.expect_kw("FROM")
        name = self.ident("a table name")
        where = self.parse_expr() if self.accept_kw("WHERE") else None
        return DeleteStmt(name, where)


# ---------------------------------------------------------------- B-tree

class BNode:
    def __init__(self, leaf):
        self.leaf = leaf
        self.keys = []
        self.vals = []
        self.kids = []


def lower_bound(keys, key):
    lo = 0
    hi = len(keys)
    while lo < hi:
        mid = (lo + hi) // 2
        if keys[mid] < key:
            lo = mid + 1
        else:
            hi = mid
    return lo


class BTree:
    def __init__(self, degree):
        self.t = degree
        self.root = BNode(True)
        self.nkeys = 0

    def get(self, key):
        node = self.root
        while True:
            i = lower_bound(node.keys, key)
            if i < len(node.keys) and node.keys[i] == key:
                return node.vals[i]
            if node.leaf:
                return None
            node = node.kids[i]

    def insert(self, key, rid):
        posting = self.get(key)
        if posting is not None:
            posting.append(rid)
            return
        if len(self.root.keys) == 2 * self.t - 1:
            top = BNode(False)
            top.kids.append(self.root)
            self.root = top
            self.split(top, 0)
        node = self.root
        while not node.leaf:
            i = lower_bound(node.keys, key)
            if len(node.kids[i].keys) == 2 * self.t - 1:
                self.split(node, i)
                if node.keys[i] < key:
                    i += 1
            node = node.kids[i]
        i = lower_bound(node.keys, key)
        node.keys.insert(i, key)
        node.vals.insert(i, [rid])
        self.nkeys += 1

    def split(self, parent, i):
        t = self.t
        full = parent.kids[i]
        right = BNode(full.leaf)
        right.keys = full.keys[t:]
        right.vals = full.vals[t:]
        if not full.leaf:
            right.kids = full.kids[t:]
            full.kids = full.kids[:t]
        mk = full.keys[t - 1]
        mv = full.vals[t - 1]
        full.keys = full.keys[:t - 1]
        full.vals = full.vals[:t - 1]
        parent.keys.insert(i, mk)
        parent.vals.insert(i, mv)
        parent.kids.insert(i + 1, right)

    def remove(self, key, rid):
        posting = self.get(key)
        if posting is None or rid not in posting:
            raise SqlError("index corrupt: key %s has no row %d" % (sql_literal(key), rid))
        posting.remove(rid)

    def walk_range(self, node, lo, lo_inc, hi, hi_inc):
        n = len(node.keys)
        i = 0 if lo is None else lower_bound(node.keys, lo)
        while i <= n:
            if not node.leaf:
                for kv in self.walk_range(node.kids[i], lo, lo_inc, hi, hi_inc):
                    yield kv
            if i == n:
                break
            k = node.keys[i]
            if hi is not None and (k > hi or (k == hi and not hi_inc)):
                return
            if lo is None or k > lo or (k == lo and lo_inc):
                yield [k, node.vals[i]]
            i += 1

    def items(self):
        return self.walk_range(self.root, None, True, None, True)

    def check(self):
        leaf_depths = set()
        counts = [0, 0]

        def visit(node, depth, lo, hi):
            counts[0] += 1
            counts[1] += len(node.keys)
            if node is not self.root and len(node.keys) < self.t - 1:
                raise SqlError("b-tree node underfull")
            if len(node.keys) > 2 * self.t - 1:
                raise SqlError("b-tree node overfull")
            for k in range(len(node.keys)):
                key = node.keys[k]
                if (lo is not None and key <= lo) or (hi is not None and key >= hi):
                    raise SqlError("b-tree key out of order")
                if k > 0 and node.keys[k - 1] >= key:
                    raise SqlError("b-tree keys not sorted")
            if node.leaf:
                leaf_depths.add(depth)
                return
            if len(node.kids) != len(node.keys) + 1:
                raise SqlError("b-tree child count")
            bounds = [lo] + node.keys + [hi]
            for k in range(len(node.kids)):
                visit(node.kids[k], depth + 1, bounds[k], bounds[k + 1])

        visit(self.root, 1, None, None)
        if len(leaf_depths) != 1:
            raise SqlError("b-tree leaves at different depths")
        return [min(leaf_depths), counts[0], counts[1]]


# ---------------------------------------------------------------- tables and indexes

class Index:
    def __init__(self, iname, table, pos, unique):
        self.iname = iname
        self.table = table
        self.pos = pos
        self.unique = unique
        self.tree = BTree(3)

    def add(self, key, rid):
        if key is not None:
            self.tree.insert(key, rid)

    def drop(self, key, rid):
        if key is not None:
            self.tree.remove(key, rid)

    def fetch_eq(self, key):
        p = self.tree.get(key)
        return sorted(p) if p else []

    def fetch_in(self, keys):
        found = set()
        for k in keys:
            for r in self.fetch_eq(k):
                found.add(r)
        return sorted(found)

    def fetch_range(self, lo, lo_inc, hi, hi_inc):
        out = []
        for kv in self.tree.walk_range(self.tree.root, lo, lo_inc, hi, hi_inc):
            out.extend(kv[1])
        out.sort()
        return out


class Table:
    def __init__(self, name, cols):
        self.name = name
        self.cols = cols
        self.rows = {}
        self.next_rid = 1
        self.indexes = {}

    def col_pos(self, cname):
        for i, c in enumerate(self.cols):
            if c.name == cname:
                return i
        raise SqlNameError("table %s has no column named %s" % (self.name, cname))

    def all_rids(self):
        return sorted(self.rows.keys())

    def all_rows(self):
        return [self.rows[r] for r in self.all_rids()]

    def index_row(self, rid, row):
        for idx in self.indexes.values():
            idx.add(row[idx.pos], rid)

    def unindex(self, rid, row):
        for idx in self.indexes.values():
            idx.drop(row[idx.pos], rid)

    def raw_put(self, rid, row):
        old = self.rows.get(rid)
        if old is not None:
            self.unindex(rid, old)
        self.rows[rid] = row
        self.index_row(rid, row)

    def raw_delete(self, rid):
        old = self.rows.get(rid)
        self.unindex(rid, old)
        del self.rows[rid]

    def check_indexes(self):
        report = []
        for cname in sorted(self.indexes.keys()):
            idx = self.indexes[cname]
            pairs = []
            for kv in idx.tree.items():
                for r in kv[1]:
                    pairs.append([kv[0], r])
            expect = [[row[idx.pos], rid] for rid, row in self.rows.items() if row[idx.pos] is not None]
            pairs.sort(key=lambda p: [sort_key(p[0]), p[1]])
            expect.sort(key=lambda p: [sort_key(p[0]), p[1]])
            shape = idx.tree.check()
            ok = "ok" if pairs == expect else "MISMATCH"
            report.append("%s(h=%d nodes=%d keys=%d entries=%d %s)" % (idx.iname, shape[0], shape[1], shape[2],
                                                                       len(pairs), ok))
        return report


def coerce(t, col, v):
    if v is None:
        if col.pk:
            raise SqlConstraintError("NOT NULL constraint failed: %s.%s" % (t.name, col.name))
        return None
    if col.ctype == "INT":
        if isinstance(v, int):
            return v
        if isinstance(v, float) and v == int(v):
            return int(v)
    elif col.ctype == "REAL":
        if isinstance(v, float):
            return v
        if isinstance(v, int):
            return float(v)
    elif isinstance(v, str):
        return v
    raise SqlTypeError("column %s.%s is %s, got %s %s" % (t.name, col.name, col.ctype, vkind(v), sql_literal(v)))


def key_compatible(col, v):
    if v is None:
        return False
    return (col.ctype == "TEXT") == isinstance(v, str)


# ---------------------------------------------------------------- query execution

class Scope:
    def __init__(self, db):
        self.db = db
        self.names = []
        self.agg_base = -1
        self.notes = []

    def add(self, alias, table):
        for c in table.cols:
            self.names.append([alias, c.name])

    def resolve(self, tname, cname):
        hits = [i for i, nm in enumerate(self.names) if nm[1] == cname and (tname is None or nm[0] == tname)]
        if not hits:
            full = tname + "." + cname if tname else cname
            raise SqlNameError("no such column: %s" % full)
        if len(hits) > 1:
            raise SqlNameError("ambiguous column name: %s" % cname)
        return hits[0]

    def grouped(self):
        s = Scope(self.db)
        s.names = self.names
        s.agg_base = len(self.names)
        s.notes = self.notes
        return s


class Result:
    def __init__(self, cols, rows, plan, message):
        self.cols = cols
        self.rows = rows
        self.plan = plan
        self.message = message


class Access:
    def __init__(self, cost, text, fetch):
        self.cost = cost
        self.text = text
        self.fetch = fetch


class JoinStep:
    def __init__(self, text, fetch, on_f, left, width):
        self.text = text
        self.fetch = fetch
        self.on_f = on_f
        self.left = left
        self.width = width


def one_row():
    yield []


def const_int(e, what):
    v = e.compile(Scope(None))([])
    if not isinstance(v, int) or v < 0:
        raise SqlError("%s must be a non-negative integer, got %s" % (what, sql_literal(v)))
    return v


class Database:
    def __init__(self):
        self.tables = {}
        self.log = []
        self.in_txn = False
        self.use_index = True
        self.counts = {"select": 0, "insert": 0, "update": 0, "delete": 0, "index": 0, "scan": 0}

    def table(self, name):
        t = self.tables.get(name)
        if t is None:
            raise SqlNameError("no such table: %s" % name)
        return t

    def execute(self, sql):
        stmt = Parser(sql).parse_statement()
        mark = len(self.log)
        try:
            res = self.run(stmt)
        except SqlError:
            self.undo_to(mark)
            if not self.in_txn:
                self.log = []
            raise
        if not self.in_txn:
            self.log = []
        return res

    def run(self, stmt):
        if isinstance(stmt, SelectStmt):
            self.counts["select"] += 1
            return self.run_select(stmt)
        if isinstance(stmt, ExplainStmt):
            res = self.run_select(stmt.query)
            return Result(["plan"], [[line] for line in res.plan], [], "EXPLAIN")
        if isinstance(stmt, InsertStmt):
            return self.run_insert(stmt)
        if isinstance(stmt, UpdateStmt):
            return self.run_update(stmt)
        if isinstance(stmt, DeleteStmt):
            return self.run_delete(stmt)
        if isinstance(stmt, CreateTableStmt):
            return self.run_create(stmt)
        if isinstance(stmt, CreateIndexStmt):
            return self.run_create_index(stmt)
        return self.run_txn(stmt)

    # -- transactions

    def run_txn(self, stmt):
        if stmt.word == "BEGIN":
            if self.in_txn:
                raise SqlTxnError("cannot start a transaction within a transaction")
            self.in_txn = True
            self.log = []
            return Result([], [], [], "BEGIN")
        if not self.in_txn:
            raise SqlTxnError("cannot %s - no transaction is active" % stmt.word.lower())
        n = len(self.log)
        if stmt.word == "ROLLBACK":
            self.undo_to(0)
        self.in_txn = False
        self.log = []
        return Result([], [], [], "%s (%d undo entries)" % (stmt.word, n))

    def undo_to(self, mark):
        while len(self.log) > mark:
            ent = self.log.pop()
            kind = ent[0]
            if kind == "create":
                del self.tables[ent[1]]
                continue
            t = self.tables[ent[1]]
            if kind == "ins":
                t.raw_delete(ent[2])
            elif kind == "del" or kind == "upd":
                t.raw_put(ent[2], ent[3])
            elif kind == "index":
                del t.indexes[ent[2]]

    # -- DDL

    def run_create(self, s):
        if self.tables.get(s.tname) is not None:
            raise SqlError("table %s already exists" % s.tname)
        names = [c.name for c in s.cols]
        for n in names:
            if names.count(n) > 1:
                raise SqlError("duplicate column name: %s" % n)
        pks = [c for c in s.cols if c.pk]
        if len(pks) > 1:
            raise SqlError("table %s has more than one primary key" % s.tname)
        t = Table(s.tname, s.cols)
        self.tables[s.tname] = t
        self.log.append(["create", s.tname])
        for c in pks:
            t.indexes[c.name] = Index("pk_" + s.tname, t, t.col_pos(c.name), True)
        return Result([], [], [], "CREATE TABLE %s (%s)" % (s.tname, ", ".join(["%s %s" % (c.name, c.ctype)
                                                                               for c in s.cols])))

    def run_create_index(self, s):
        t = self.table(s.tname)
        pos = t.col_pos(s.cname)
        if t.indexes.get(s.cname) is not None:
            raise SqlError("column %s.%s is already indexed" % (s.tname, s.cname))
        idx = Index(s.iname, t, pos, s.unique)
        for rid in t.all_rids():
            key = t.rows[rid][pos]
            if s.unique and key is not None and idx.fetch_eq(key):
                raise SqlConstraintError("UNIQUE constraint failed: %s.%s" % (s.tname, s.cname))
            idx.add(key, rid)
        t.indexes[s.cname] = idx
        self.log.append(["index", s.tname, s.cname])
        shape = idx.tree.check()
        return Result([], [], [], "CREATE INDEX %s height=%d nodes=%d keys=%d" % (s.iname, shape[0], shape[1],
                                                                                 shape[2]))

    # -- DML

    def insert_row(self, t, values):
        row = [coerce(t, t.cols[i], values[i]) for i in range(len(t.cols))]
        for idx in t.indexes.values():
            if idx.unique and row[idx.pos] is not None and idx.fetch_eq(row[idx.pos]):
                raise SqlConstraintError("UNIQUE constraint failed: %s.%s" % (t.name, t.cols[idx.pos].name))
        rid = t.next_rid
        t.next_rid += 1
        t.raw_put(rid, row)
        self.log.append(["ins", t.name, rid])
        return rid

    def run_insert(self, s):
        t = self.table(s.tname)
        positions = [t.col_pos(c) for c in s.cols] if s.cols else list(range(len(t.cols)))
        empty = Scope(self)
        n = 0
        for exprs in s.rows:
            if len(exprs) != len(positions):
                raise SqlError("%d values for %d columns" % (len(exprs), len(positions)))
            row = [None] * len(t.cols)
            for k, e in enumerate(exprs):
                row[positions[k]] = e.compile(empty)([])
            self.insert_row(t, row)
            n += 1
        self.counts["insert"] += n
        return Result([], [], [], "INSERT %d" % n)

    def target_rids(self, t, where, plan):
        scope = Scope(self)
        scope.add(t.name, t)
        acc = self.choose_access(t, t.name, split_and(where), scope, 0, len(t.cols))
        plan.append(acc.text)
        wf = where.compile(scope) if where is not None else None
        out = [rid for rid in acc.fetch([]) if wf is None or truth(wf(t.rows[rid])) == 1]
        return [out, scope]

    def run_update(self, s):
        t = self.table(s.tname)
        plan = []
        found = self.target_rids(t, s.where, plan)
        scope = found[1]
        sets = [[t.col_pos(c), e.compile(scope)] for c, e in s.sets]
        for rid in found[0]:
            old = t.rows[rid]
            new = list(old)
            for pos, f in sets:
                new[pos] = coerce(t, t.cols[pos], f(old))
            for idx in t.indexes.values():
                k = new[idx.pos]
                if idx.unique and k is not None and k != old[idx.pos] and idx.fetch_eq(k):
                    raise SqlConstraintError("UNIQUE constraint failed: %s.%s" % (t.name, t.cols[idx.pos].name))
            t.raw_put(rid, new)
            self.log.append(["upd", t.name, rid, old])
        self.counts["update"] += len(found[0])
        return Result([], [], plan, "UPDATE %d" % len(found[0]))

    def run_delete(self, s):
        t = self.table(s.tname)
        plan = []
        rids = self.target_rids(t, s.where, plan)[0]
        for rid in rids:
            self.log.append(["del", t.name, rid, t.rows[rid]])
            t.raw_delete(rid)
        self.counts["delete"] += len(rids)
        return Result([], [], plan, "DELETE %d" % len(rids))

    # -- planner

    def side_col(self, e, scope, lo_pos, hi_pos):
        if not isinstance(e, Col):
            return None
        try:
            i = scope.resolve(e.tname, e.cname)
        except SqlNameError:
            return None
        if i < lo_pos or i >= hi_pos:
            return None
        return i - lo_pos

    def refs_before(self, e, scope, start):
        for c in e.col_refs():
            try:
                if scope.resolve(c.tname, c.cname) >= start:
                    return False
            except SqlNameError:
                return False
        return True

    def index_candidate(self, t, label, c, scope, lo_pos, hi_pos):
        if isinstance(c, Bin) and c.op in CMP_OPS and c.op != "<>":
            op = c.op
            ci = self.side_col(c.left, scope, lo_pos, hi_pos)
            other = c.right
            if ci is None or not isinstance(other, Lit):
                ci = self.side_col(c.right, scope, lo_pos, hi_pos)
                other = c.left
                op = FLIP[op]
                if ci is None or not isinstance(other, Lit):
                    return None
            col = t.cols[ci]
            idx = t.indexes.get(col.name)
            v = other.value
            if idx is None or not key_compatible(col, v):
                return None
            where = "%s%s%s" % (col.name, op, sql_literal(v))
            head = "SEARCH %s USING INDEX %s " % (label, idx.iname)
            if op == "=":
                return Access(0 if idx.unique else 1, head + "(" + where + ")", lambda prefix: idx.fetch_eq(v))
            if op == "<" or op == "<=":
                inc = op == "<="
                return Access(4, head + "(" + where + ")", lambda prefix: idx.fetch_range(None, True, v, inc))
            inc = op == ">="
            return Access(4, head + "(" + where + ")", lambda prefix: idx.fetch_range(v, inc, None, True))
        if isinstance(c, Between) and not c.negated and isinstance(c.lo, Lit) and isinstance(c.hi, Lit):
            ci = self.side_col(c.operand, scope, lo_pos, hi_pos)
            if ci is None:
                return None
            col = t.cols[ci]
            idx = t.indexes.get(col.name)
            lo = c.lo.value
            hi = c.hi.value
            if idx is None or not key_compatible(col, lo) or not key_compatible(col, hi):
                return None
            return Access(3, "SEARCH %s USING INDEX %s (%s>=%s AND %s<=%s)" % (
                label, idx.iname, col.name, sql_literal(lo), col.name, sql_literal(hi)),
                lambda prefix: idx.fetch_range(lo, True, hi, True))
        if isinstance(c, InList) and not c.negated and all(isinstance(e, Lit) for e in c.items):
            ci = self.side_col(c.operand, scope, lo_pos, hi_pos)
            if ci is None:
                return None
            col = t.cols[ci]
            idx = t.indexes.get(col.name)
            keys = [e.value for e in c.items if e.value is not None]
            if idx is None or not all(key_compatible(col, k) for k in keys):
                return None
            return Access(2, "SEARCH %s USING INDEX %s (%s IN %d values)" % (label, idx.iname, col.name, len(keys)),
                          lambda prefix: idx.fetch_in(keys))
        return None

    def choose_access(self, t, alias, conj, scope, lo_pos, hi_pos):
        label = t.name if alias == t.name else "%s AS %s" % (t.name, alias)
        best = None
        if self.use_index:
            for c in conj:
                cand = self.index_candidate(t, label, c, scope, lo_pos, hi_pos)
                if cand is not None and (best is None or cand.cost < best.cost):
                    best = cand
        if best is None:
            self.counts["scan"] += 1
            return Access(9, "SCAN " + label, lambda prefix: t.all_rids())
        self.counts["index"] += 1
        return best

    def plan_join(self, j, alias, t, scope, start):
        width = len(t.cols)
        end = start + width
        on_f = j.on.compile(scope)
        label = t.name if alias == t.name else "%s AS %s" % (t.name, alias)
        kind = "LEFT JOIN" if j.left else "JOIN"
        if self.use_index:
            for c in split_and(j.on):
                if not isinstance(c, Bin) or c.op != "=":
                    continue
                for pair in [[c.left, c.right], [c.right, c.left]]:
                    ci = self.side_col(pair[0], scope, start, end)
                    if ci is None or not self.refs_before(pair[1], scope, start):
                        continue
                    col = t.cols[ci]
                    idx = t.indexes.get(col.name)
                    if idx is None:
                        continue
                    of = pair[1].compile(scope)

                    def fetch(prefix, idx=idx, of=of, col=col):
                        v = of(prefix)
                        if v is None:
                            return []
                        if not key_compatible(col, v):
                            raise SqlTypeError("cannot compare %s with %s" % (col.ctype.lower(), vkind(v)))
                        return [t.rows[r] for r in idx.fetch_eq(v)]
                    self.counts["index"] += 1
                    return JoinStep("%s %s USING INDEX %s (%s=%s)" % (kind, label, idx.iname, col.name,
                                                                     pair[1].unparse()), fetch, on_f, j.left, width)
        self.counts["scan"] += 1
        return JoinStep("%s %s SCAN" % (kind, label), lambda prefix: t.all_rows(), on_f, j.left, width)

    def make_source(self, q, scope, tables, plan):
        if not tables:
            plan.append("CONSTANT ROW")
            return one_row()
        first_alias = tables[0][0]
        first = tables[0][1]
        fw = len(first.cols)
        access = self.choose_access(first, first_alias, split_and(q.where), scope, 0, fw)
        plan.append(access.text)
        steps = []
        start = fw
        for k in range(1, len(tables)):
            step = self.plan_join(q.joins[k - 1], tables[k][0], tables[k][1], scope, start)
            plan.append(step.text)
            steps.append(step)
            start += len(tables[k][1].cols)
        nsteps = len(steps)

        def level(k, prefix):
            if k == nsteps:
                yield prefix
                return
            step = steps[k]
            matched = False
            for inner in step.fetch(prefix):
                row = prefix + inner
                if truth(step.on_f(row)) == 1:
                    matched = True
                    for r in level(k + 1, row):
                        yield r
            if not matched and step.left:
                for r in level(k + 1, prefix + [None] * step.width):
                    yield r

        def gen():
            for rid in access.fetch([]):
                for r in level(0, first.rows[rid]):
                    yield r
        return gen()

    def run_select(self, q):
        scope = Scope(self)
        tables = []
        if q.from_ref is not None:
            refs = [q.from_ref] + [j.ref for j in q.joins]
            for ref in refs:
                t = self.table(ref.tname)
                alias = ref.alias or ref.tname
                if alias in [a[0] for a in tables]:
                    raise SqlNameError("duplicate table alias: %s" % alias)
                tables.append([alias, t])
                scope.add(alias, t)
        plan = []
        width = len(scope.names)
        where_f = q.where.compile(scope) if q.where is not None else None
        rows_gen = self.make_source(q, scope, tables, plan)

        out_exprs = []
        headers = []
        aliases = {}
        for it in q.items:
            if it.star:
                if not tables:
                    raise SqlError("no tables specified")
                found = False
                for nm in scope.names:
                    if it.tname is None or nm[0] == it.tname:
                        out_exprs.append(Col(nm[0], nm[1]))
                        headers.append(nm[1])
                        found = True
                if not found:
                    raise SqlNameError("no such table: %s" % it.tname)
            else:
                if it.alias:
                    aliases[it.alias] = len(out_exprs)
                out_exprs.append(it.expr)
                headers.append(it.alias or it.expr.unparse())

        order_specs = []
        for term in q.order:
            e = term.expr
            if isinstance(e, Lit) and isinstance(e.value, int):
                if e.value < 1 or e.value > len(out_exprs):
                    raise SqlError("ORDER BY term out of range - should be between 1 and %d" % len(out_exprs))
                order_specs.append(["pos", e.value - 1, term.desc])
            elif isinstance(e, Col) and e.tname is None and aliases.get(e.cname) is not None:
                order_specs.append(["pos", aliases.get(e.cname), term.desc])
            else:
                order_specs.append(["expr", e, term.desc])

        aggs = []

        def collect(e):
            if e.is_agg():
                for a in e.args:
                    if a.contains_agg():
                        raise SqlError("misuse of aggregate function %s()" % e.fname, e.pos)
                e.slot = len(aggs)
                aggs.append(e)
                return
            for c in e.children():
                collect(c)

        for e in out_exprs:
            collect(e)
        if q.having is not None:
            collect(q.having)
        for spec in order_specs:
            if spec[0] == "expr":
                collect(spec[1])
        grouped = len(aggs) > 0 or len(q.group_by) > 0

        if where_f is not None:
            # zen: a bare generator expression "(row for row in ...)" does not compile
            def keep():
                for row in rows_gen:
                    if truth(where_f(row)) == 1:
                        yield row
            filtered = keep()
        else:
            filtered = rows_gen

        if grouped:
            for g in q.group_by:
                if g.contains_agg():
                    raise SqlError("aggregate functions are not allowed in the GROUP BY clause")
            key_fns = [g.compile(scope) for g in q.group_by]
            arg_fns = [(None if a.star else a.args[0].compile(scope)) for a in aggs]
            for a in aggs:
                if not a.star and len(a.args) != 1:
                    raise SqlError("wrong number of arguments to function %s()" % a.fname, a.pos)
            makers = [(CountStarAgg if a.star else AGG_CLASSES[a.fname]) for a in aggs]
            escope = scope.grouped()
            out_fns = [e.compile(escope) for e in out_exprs]
            having_f = q.having.compile(escope) if q.having is not None else None
            groups = {}
            order_keys = []
            for row in filtered:
                key = tuple([f(row) for f in key_fns])
                entry = groups.get(key)
                if entry is None:
                    entry = [row, [makers[k](aggs[k].distinct) for k in range(len(aggs))]]
                    groups[key] = entry
                    order_keys.append(key)
                states = entry[1]
                for k in range(len(aggs)):
                    fn = arg_fns[k]
                    states[k].feed(1 if fn is None else fn(row))
            if not q.group_by and not order_keys:
                order_keys.append(())
                groups[()] = [[None] * width, [makers[k](aggs[k].distinct) for k in range(len(aggs))]]
            source = []
            for key in order_keys:
                entry = groups[key]
                source.append(entry[0] + [s.result() for s in entry[1]])
            if having_f is not None:
                source = [r for r in source if truth(having_f(r)) == 1]
            plan.append("GROUP BY %d keys, %d aggregates, %d groups" % (len(key_fns), len(aggs), len(order_keys)))
            sort_scope = escope
        else:
            if q.having is not None:
                raise SqlError("a GROUP BY clause is required before HAVING")
            out_fns = [e.compile(scope) for e in out_exprs]
            source = filtered
            sort_scope = scope

        key_fns2 = []
        for spec in order_specs:
            if spec[0] == "expr":
                key_fns2.append(spec[1].compile(sort_scope))
            else:
                key_fns2.append(None)

        entries = []
        for srow in source:
            out = [f(srow) for f in out_fns]
            keys = []
            for k in range(len(order_specs)):
                fn = key_fns2[k]
                keys.append(out[order_specs[k][1]] if fn is None else fn(srow))
            entries.append([out, keys])

        if q.distinct:
            seen = set()
            kept = []
            for e in entries:
                sig = tuple(e[0])
                if sig not in seen:
                    seen.add(sig)
                    kept.append(e)
            entries = kept
            plan.append("DISTINCT")

        if order_specs:
            for k in range(len(order_specs) - 1, -1, -1):
                entries.sort(key=lambda e: sort_key(e[1][k]), reverse=order_specs[k][2])
            plan.append("ORDER BY " + ", ".join(["%d%s" % (k + 1, " DESC" if s[2] else "")
                                                 for k, s in enumerate(order_specs)]))
        rows = [e[0] for e in entries]
        if q.limit is not None:
            lim = const_int(q.limit, "LIMIT")
            off = const_int(q.offset, "OFFSET") if q.offset is not None else 0
            rows = rows[off:off + lim]
            plan.append("LIMIT %d OFFSET %d" % (lim, off))
        return Result(headers, rows, plan + scope.notes, "SELECT %d" % len(rows))


# ---------------------------------------------------------------- CSV

def csv_field(v):
    if v is None:
        return ""
    s = fmt_value(v)
    if s == "" or s != s.strip() or any(ch in s for ch in ',"\n'):
        return '"' + s.replace('"', '""') + '"'
    return s


def to_csv(cols, rows):
    lines = [",".join([csv_field(c) for c in cols])]
    for r in rows:
        lines.append(",".join([csv_field(v) for v in r]))
    return "\n".join(lines) + "\n"


def parse_csv(text):
    records = []
    fields = []
    buf = []
    quoted = False
    i = 0
    n = len(text)
    at_start = True
    while i < n:
        c = text[i]
        if at_start and c == '"':
            quoted = True
            at_start = False
            i += 1
            while i < n:
                if text[i] == '"':
                    if text[i + 1:i + 2] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(text[i])
                i += 1
            continue
        if c == ",":
            fields.append(["".join(buf), quoted])
            buf = []
            quoted = False
            at_start = True
        elif c == "\n":
            fields.append(["".join(buf), quoted])
            records.append(fields)
            fields = []
            buf = []
            quoted = False
            at_start = True
        else:
            buf.append(c)
            at_start = False
        i += 1
    if buf or fields:
        fields.append(["".join(buf), quoted])
        records.append(fields)
    return records


def load_csv(db, tname, text):
    t = db.table(tname)
    records = parse_csv(text)
    header = [f[0] for f in records[0]]
    positions = [t.col_pos(h) for h in header]
    n = 0
    for rec in records[1:]:
        if len(rec) != len(header):
            raise SqlError("CSV line %d has %d fields, expected %d" % (n + 2, len(rec), len(header)))
        row = [None] * len(t.cols)
        for k in range(len(rec)):
            text = rec[k][0]
            col = t.cols[positions[k]]
            if text == "" and not rec[k][1]:
                v = None
            elif col.ctype == "INT":
                v = int(text)
            elif col.ctype == "REAL":
                v = float(text)
            else:
                v = text
            row[positions[k]] = v
        db.insert_row(t, row)
        n += 1
    db.log = [] if not db.in_txn else db.log
    return n


# ---------------------------------------------------------------- output helpers

def checksum(rows):
    h = 17
    for r in rows:
        for v in r:
            for ch in fmt_value(v):
                h = (h * 31 + ord(ch)) % 1000000007
            h = (h * 131 + 7) % 1000000007
        h = (h * 257 + 1) % 1000000007
    return h


def render(cols, rows, maxrows=12):
    shown = rows[:maxrows]
    cells = [[display(v) for v in r] for r in shown]
    widths = [len(c) for c in cols]
    for r in cells:
        for i, c in enumerate(r):
            if len(c) > widths[i]:
                widths[i] = len(c)
    sep = "+" + "+".join(["-" * (w + 2) for w in widths]) + "+"
    print(sep)
    print("| " + " | ".join([c.ljust(widths[i]) for i, c in enumerate(cols)]) + " |")
    print(sep)
    for k in range(len(cells)):
        parts = []
        for i in range(len(cols)):
            raw = shown[k][i]
            if raw is None or isinstance(raw, str):
                parts.append(cells[k][i].ljust(widths[i]))
            else:
                parts.append(cells[k][i].rjust(widths[i]))
        print("| " + " | ".join(parts) + " |")
    print(sep)
    if len(rows) > maxrows:
        print("... %d more rows" % (len(rows) - maxrows))


def show_error(sql, e):
    print("  %s: %s" % (type(e).__name__, e))
    if e.pos >= 0:
        print("    " + sql)
        print("    " + " " * e.pos + "^")


def run_show(db, sql, maxrows=12):
    print("sql> " + sql)
    try:
        res = db.execute(sql)
    except SqlError as e:
        show_error(sql, e)
        return None
    for line in res.plan:
        print("  plan: " + line)
    if res.cols:
        render(res.cols, res.rows, maxrows)
        print("(%d rows, checksum %d)" % (len(res.rows), checksum(res.rows)))
    else:
        print("  " + res.message)
    return res


# ---------------------------------------------------------------- data

class Lcg:
    def __init__(self, seed):
        self.state = seed % 2147483648

    def step(self):
        self.state = (self.state * 1103515245 + 12345) % 2147483648
        return self.state

    def below(self, n):
        return (self.step() >> 7) % n

    def chance(self, pct):
        return self.below(100) < pct

    def pick(self, xs):
        return xs[self.below(len(xs))]


CITIES = ["Lisboa", "Porto", "Braga", "Faro", "Coimbra", "Evora", "Aveiro"]
FIRST = ["Ana", "Rui", "Ines", "Joao", "Marta", "Pedro", "Sofia", "Tiago", "Rita", "Nuno", "Carla", "Luis"]
LAST = ["Silva", "Costa", "Santos", "Pereira", "Oliveira", "Martins", "Sousa", "Ferreira"]
ITEMS = ["disk", "cable", "mouse", "screen", "chair", "desk", "lamp", "phone"]
DEPTS = ["Eng", "Sales", "Ops", "R&D", "Legal", "Support", "O'Brien Lab", "HQ, North"]
NOTES = ["urgent", 'say "hi", ok', "two\nlines", " padded ", "", "plain", "a,b,c", "it's fine"]
EMP_COLS = ["id", "name", "dept", "age", "salary", "boss", "city"]
N_EMP = 120 if SMALL else 240
N_ORD = 300 if SMALL else 700


def make_data(rng):
    depts = []
    for i in range(len(DEPTS)):
        budget = None if i == 5 else float(100000 + rng.below(900000)) + rng.below(100) / 4
        depts.append([i + 1, DEPTS[i], budget])
    emps = []
    for i in range(1, N_EMP + 1):
        name = rng.pick(FIRST) + " " + rng.pick(LAST)
        dept = None if rng.chance(5) else 1 + rng.below(len(DEPTS) + 1)
        age = None if rng.chance(8) else 20 + rng.below(45)
        salary = None if rng.chance(6) else (1000 + rng.below(5000)) + rng.below(100) / 100
        boss = None if i < 4 or rng.chance(10) else 1 + rng.below(i - 1)
        city = None if rng.chance(7) else rng.pick(CITIES)
        emps.append([i, name, dept, age, salary, boss, city])
    orders = []
    for i in range(1, N_ORD + 1):
        note = None if rng.chance(50) else rng.pick(NOTES)
        orders.append([i, 1 + rng.below(N_EMP + 10), 5 + rng.below(2000), rng.pick(ITEMS), note])
    return [depts, emps, orders]


def insert_sql(tname, rows):
    vals = ", ".join(["(" + ", ".join([sql_literal(v) for v in r]) + ")" for r in rows])
    return f"INSERT INTO {tname} VALUES {vals}"


def chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def load(db, data):
    run_show(db, "CREATE TABLE dept (id INT PRIMARY KEY, name TEXT, budget REAL)")
    run_show(db, "CREATE TABLE emp (id INTEGER PRIMARY KEY, name TEXT, dept INT, age INT, salary REAL, "
                 "boss INT, city TEXT)")
    run_show(db, "CREATE TABLE orders (id INT PRIMARY KEY, emp INT, amount INT, item TEXT, note TEXT)")
    names = ["dept", "emp", "orders"]
    for k in range(3):
        total = 0
        for part in chunks(data[k], 25):
            total += int(db.execute(insert_sql(names[k], part)).message.split()[1])
        print("loaded %-6s %4d rows, checksum %d" % (names[k], total, checksum(db.table(names[k]).all_rows())))
    for sql in ["CREATE INDEX emp_age ON emp (age)", "CREATE INDEX emp_city ON emp (city)",
                "CREATE INDEX emp_dept ON emp (dept)", "CREATE INDEX ord_emp ON orders (emp)",
                "CREATE INDEX ord_amount ON orders (amount)", "CREATE UNIQUE INDEX dept_name ON dept (name)"]:
        run_show(db, sql)


# ---------------------------------------------------------------- fixed queries

SHOWCASE = [
    "SELECT * FROM dept ORDER BY id",
    "SELECT name, age, salary FROM emp WHERE id = 17",
    "SELECT name, age FROM emp WHERE age BETWEEN 30 AND 32 ORDER BY age DESC, name",
    "SELECT city, COUNT(*) AS n, AVG(salary) AS avg_sal, MIN(age), MAX(age) FROM emp GROUP BY city "
    "ORDER BY n DESC, city",
    "SELECT d.name, COUNT(e.id) AS staff, SUM(e.salary) FROM dept d LEFT JOIN emp e ON e.dept = d.id "
    "GROUP BY d.name ORDER BY 2 DESC, 1",
    "SELECT DISTINCT city FROM emp ORDER BY city",
    "SELECT id, name FROM emp WHERE name LIKE 'ana%' ORDER BY id LIMIT 5",
    "SELECT id, name, dept FROM emp WHERE dept IN (SELECT id FROM dept WHERE budget > 500000.0) "
    "ORDER BY id LIMIT 8 OFFSET 2",
    "SELECT e.id, e.name, b.name AS boss_name FROM emp e JOIN emp b ON b.id = e.boss WHERE e.id < 12 ORDER BY e.id",
    "SELECT COUNT(*), COUNT(age), COUNT(DISTINCT city), SUM(age), TOTAL(salary), AVG(age) FROM emp",
    "SELECT age / 10 * 10 AS decade, COUNT(*), MIN(salary), MAX(salary) FROM emp GROUP BY age / 10 ORDER BY decade",
    "SELECT -7 / 2, -7 % 2, 7 / -2, 7 % -3, 7.0 / 2, 'a' || 'b' || 3, 2 + 3 * 4, (2 + 3) * 4, 10 - 4 - 3",
    "SELECT ROUND(2.675, 2), ROUND(-2.5), ROUND(0.125, 2), ABS(-3), UPPER('mixed Case'), LENGTH('hello'), "
    "SUBSTR('database', 2, 4), COALESCE(NULL, NULL, 5), IFNULL(NULL, 'x')",
    "SELECT NULL = NULL, NULL IS NULL, 1 IN (2, NULL), 1 IN (1, NULL), NOT NULL, NULL AND 0, NULL OR 1, "
    "3 BETWEEN 1 AND 5, 'abc' < 'abd', 2 <> 2.0",
    "SELECT o.item, COUNT(*), SUM(o.amount) AS total FROM orders o GROUP BY o.item HAVING SUM(o.amount) > 1000 "
    "ORDER BY total DESC",
    "SELECT id, name, salary FROM emp WHERE salary IS NULL ORDER BY id",
    "SELECT id, name, age, salary FROM emp WHERE city = 'Porto' AND age > 40 ORDER BY salary DESC, id LIMIT 4",
    "EXPLAIN SELECT e.name, o.amount FROM emp e JOIN orders o ON o.emp = e.id WHERE e.age = 33 AND o.amount > 1500",
    "SELECT e.city, d.name, COUNT(*) FROM emp e JOIN dept d ON d.id = e.dept GROUP BY e.city, d.name "
    "ORDER BY 3 DESC, 1, 2 LIMIT 6",
    "SELECT id, emp, note FROM orders WHERE note IS NOT NULL ORDER BY id LIMIT 8",
    "SELECT MAX(amount), MIN(item), COUNT(*), SUM(amount) FROM orders WHERE amount > 100000",
    "SELECT COUNT(*) FROM emp WHERE age IN (20, 30, 40)",
    "SELECT e.id, e.name, d.name FROM emp e LEFT JOIN dept d ON d.id = e.dept WHERE e.dept IS NULL OR e.dept > 8 "
    "ORDER BY e.id LIMIT 6",
    "SELECT dept, city, COUNT(*) FROM emp WHERE dept < 3 GROUP BY dept, city HAVING COUNT(*) >= 3 "
    "ORDER BY dept, 3 DESC, city",
    "SELECT name FROM emp WHERE id NOT IN (SELECT boss FROM emp WHERE boss IS NOT NULL) AND id < 15 ORDER BY id",
    "SELECT item, amount FROM orders WHERE amount >= 1990 ORDER BY amount DESC, item",
    "SELECT name, salary * 12 AS yearly, salary / 3 FROM emp WHERE id <= 4 ORDER BY id",
]


ERRORS = [
    "SELEC * FROM emp",
    "SELECT name FROM emp WHERE agee > 3",
    "SELECT * FROM nope",
    "SELECT name, FROM emp",
    "INSERT INTO dept VALUES (1, 'Dup', 2.0)",
    "INSERT INTO dept VALUES ('a', 'x', 2.0)",
    "SELECT 'abc",
    "SELECT 1 / 0",
    "SELECT name FROM emp JOIN dept ON id = id",
    "SELECT SUM(name) FROM emp",
    "COMMIT",
    "SELECT * FROM emp WHERE id IN (SELECT id, name FROM emp)",
    "SELECT name FROM emp WHERE COUNT(*) > 1",
    "UPDATE emp SET nope = 1",
    "SELECT * FROM emp LIMIT -1",
    "SELECT name FROM emp ORDER BY 9",
    "CREATE TABLE emp (x INT)",
    "SELECT # FROM emp",
    "SELECT name FROM emp WHERE name > 3",
    "SELECT nosuch(1)",
    "SELECT COUNT(MAX(age)) FROM emp",
    "SELECT name FROM emp WHERE age BETWEEN 1",
    "SELECT name FROM emp WHERE name NOT 'x'",
    "INSERT INTO emp (id, name) VALUES (9000, 'A'), (9001, 'B'), (9000, 'C')",
    "UPDATE emp SET id = id + 1 WHERE id <= 3",
    "SELECT 12abc FROM emp",
    "SELECT x.* FROM emp",
    "SELECT name FROM emp HAVING age > 3",
    "INSERT INTO emp (id, name) VALUES (NULL, 'nobody')",
    "SELECT ROUND(1, 2, 3)",
    "CREATE UNIQUE INDEX emp_city2 ON emp (city)",
    "SELECT 'a' + 1",
    "SELECT name FROM emp e JOIN dept e ON e.id = 1",
]


# ---------------------------------------------------------------- brute force

def null_first_cmp(a, b):
    if a is None:
        return 0 if b is None else -1
    if b is None:
        return 1
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def make_row_cmp(keys):
    def cmp(r1, r2):
        for k in keys:
            c = null_first_cmp(r1[k[0]], r2[k[0]])
            if c != 0:
                return -c if k[1] else c
        return 0
    return cmp


def merge_sort(xs, cmp):
    if len(xs) <= 1:
        return list(xs)
    mid = len(xs) // 2
    a = merge_sort(xs[:mid], cmp)
    b = merge_sort(xs[mid:], cmp)
    out = []
    i = 0
    j = 0
    while i < len(a) and j < len(b):
        if cmp(b[j], a[i]) < 0:
            out.append(b[j])
            j += 1
        else:
            out.append(a[i])
            i += 1
    out.extend(a[i:])
    out.extend(b[j:])
    return out


def bf_eval(p, row):
    kind = p[0]
    if kind == "and" or kind == "or":
        a = bf_eval(p[1], row)
        b = bf_eval(p[2], row)
        if kind == "and":
            if a is False or b is False:
                return False
            return None if a is None or b is None else True
        if a is True or b is True:
            return True
        return None if a is None or b is None else False
    if kind == "not":
        a = bf_eval(p[1], row)
        return None if a is None else not a
    v = row[EMP_COLS.index(p[1])]
    if kind == "null":
        return (v is None) != p[2]
    if v is None:
        return None
    if kind == "cmp":
        w = p[3]
        if w is None:
            return None
        op = p[2]
        if op == "=":
            return v == w
        if op == "<>":
            return v != w
        if op == "<":
            return v < w
        if op == "<=":
            return v <= w
        if op == ">":
            return v > w
        return v >= w
    if kind == "between":
        return p[2] <= v <= p[3]
    if kind == "in":
        if v in [w for w in p[2] if w is not None]:
            return True
        return None if None in p[2] else False
    if kind == "like":
        s = v.lower()
        pat = p[2].lower()
        if pat.startswith("%") and pat.endswith("%"):
            return pat[1:-1] in s
        if pat.startswith("%"):
            return s.endswith(pat[1:])
        if pat.endswith("%"):
            return s.startswith(pat[:-1])
        return s == pat
    raise SqlError("bad predicate " + kind)


def pred_sql(p):
    kind = p[0]
    if kind == "and" or kind == "or":
        return "(%s %s %s)" % (pred_sql(p[1]), kind.upper(), pred_sql(p[2]))
    if kind == "not":
        return "NOT (%s)" % pred_sql(p[1])
    if kind == "null":
        return "%s IS %sNULL" % (p[1], "NOT " if p[2] else "")
    if kind == "cmp":
        return "{} {} {}".format(p[1], p[2], sql_literal(p[3]))
    if kind == "between":
        return "%s BETWEEN %s AND %s" % (p[1], sql_literal(p[2]), sql_literal(p[3]))
    if kind == "in":
        return "%s IN (%s)" % (p[1], ", ".join([sql_literal(v) for v in p[2]]))
    return "%s LIKE %s" % (p[1], sql_literal(p[2]))


def rand_literal(rng, col, names):
    if col == "id" or col == "boss":
        return 1 + rng.below(N_EMP + 5)
    if col == "dept":
        return rng.below(11)
    if col == "age":
        return 15 + rng.below(56)
    if col == "salary":
        if rng.chance(30):
            return 1000 + rng.below(5000)
        return 1000 + rng.below(5000) + rng.below(4) / 4
    if col == "city":
        return rng.pick(CITIES + ["Zurich", "Amadora"])
    return rng.pick(names)


def rand_pred(rng, names, depth):
    r = rng.below(11)
    col = rng.pick(EMP_COLS)
    if r < 4:
        op = rng.pick(CMP_OPS)
        lit = None if rng.chance(3) else rand_literal(rng, col, names)
        return ["cmp", col, op, lit]
    if r == 4:
        a = rand_literal(rng, col, names)
        b = rand_literal(rng, col, names)
        return ["between", col, min(a, b), max(a, b)]
    if r == 5:
        vals = [rand_literal(rng, col, names) for _ in range(2 + rng.below(3))]
        if rng.chance(15):
            vals.append(None)
        return ["in", col, vals]
    if r == 6:
        return ["null", col, rng.chance(50)]
    if r == 7:
        col = rng.pick(["name", "city"])
        base = rand_literal(rng, col, names) or "x"
        cut = 1 + rng.below(3)
        form = rng.below(4)
        if form == 0:
            pat = base[:cut] + "%"
        elif form == 1:
            pat = "%" + base[-cut:]
        elif form == 2:
            pat = "%" + base[1:1 + cut] + "%"
        else:
            pat = base.upper()
        return ["like", col, pat]
    if depth < 2 and r < 10:
        return ["or", rand_pred(rng, names, depth + 1), rand_pred(rng, names, depth + 1)]
    if depth < 2:
        return ["not", rand_pred(rng, names, depth + 1)]
    return ["null", col, False]


def section(title):
    print("")
    print("=" * 8 + " " + title + " " + "=" * (60 - len(title)))


def gen_select_tests(db, rng, emps, count):
    names = [r[1] for r in emps]
    fails = 0
    plans = {}
    for qn in range(count):
        conds = [rand_pred(rng, names, 0) for _ in range(1 + rng.below(3))]
        distinct = rng.chance(12)
        if distinct:
            proj = sorted(set([rng.pick(["dept", "city", "age"]) for _ in range(2)]), key=lambda c: EMP_COLS.index(c))
            order = [[c, rng.chance(50)] for c in proj]
        else:
            proj = EMP_COLS if rng.chance(20) else [rng.pick(EMP_COLS) for _ in range(1 + rng.below(4))]
            order = [[rng.pick(EMP_COLS), rng.chance(40)] for _ in range(rng.below(3))]
            if "id" not in [o[0] for o in order]:
                order.append(["id", False])
        limit = None
        offset = 0
        if not distinct and rng.chance(30):
            limit = 1 + rng.below(15)
            offset = rng.below(10)
        where = " AND ".join([pred_sql(c) for c in conds])
        cols = "*" if proj is EMP_COLS else ", ".join(proj)
        sql = "SELECT %s%s FROM emp WHERE %s ORDER BY %s" % ("DISTINCT " if distinct else "", cols, where,
                                                              ", ".join([o[0] + (" DESC" if o[1] else "")
                                                                         for o in order]))
        if limit is not None:
            sql += " LIMIT %d OFFSET %d" % (limit, offset)
        # brute force
        whole = conds[0]
        for c in conds[1:]:
            whole = ["and", whole, c]
        picked = [r for r in emps if bf_eval(whole, r) is True]
        if distinct:
            projected = [[r[EMP_COLS.index(c)] for c in proj] for r in picked]
            keys = [[proj.index(o[0]), o[1]] for o in order]
            uniq = []
            seen = set()
            for r in projected:
                if tuple(r) not in seen:
                    seen.add(tuple(r))
                    uniq.append(r)
            expect = merge_sort(uniq, make_row_cmp(keys))
        else:
            keys = [[EMP_COLS.index(o[0]), o[1]] for o in order]
            ordered = merge_sort(picked, make_row_cmp(keys))
            expect = [[r[EMP_COLS.index(c)] for c in proj] for r in ordered]
        if limit is not None:
            expect = expect[offset:offset + limit]
        try:
            res = db.execute(sql)
            db.use_index = False
            res2 = db.execute(sql)
            db.use_index = True
        except SqlError as e:
            db.use_index = True
            print("q%03d %s" % (qn, sql))
            show_error(sql, e)
            fails += 1
            continue
        same = res.rows == expect and res2.rows == expect
        head = res.plan[0].split(" (")[0]
        plans[head.split()[0]] = plans.get(head.split()[0], 0) + 1
        if not same:
            fails += 1
        if not same or qn % 10 == 0:
            print("q%03d %s" % (qn, sql))
            print("     plan: %s" % " | ".join(res.plan))
        print("q%03d rows=%-3d sum=%-10d %s" % (qn, len(res.rows), checksum(res.rows), "ok" if same else "MISMATCH"))
        if not same:
            print("     got   " + str(res.rows[:4]))
            print("     noidx " + str(res2.rows[:4]))
            print("     want  " + str(expect[:4]))
    print("select tests: %d run, %d failed, plans %s" % (count, fails, ", ".join(["%s=%d" % (k, plans[k])
                                                                                  for k in sorted(plans.keys())])))
    return fails


def gen_group_tests(db, rng, emps, count):
    names = [r[1] for r in emps]
    fails = 0
    for qn in range(count):
        gname = rng.pick(["dept", "city", "age / 10", "boss IS NULL"])
        m = rng.pick(["salary", "age"])
        mi = EMP_COLS.index(m)
        cond = rand_pred(rng, names, 1) if rng.chance(60) else None
        min_count = rng.below(6) if rng.chance(40) else None
        desc = rng.chance(30)
        sql = "SELECT {g} AS g, COUNT(*), COUNT({m}), SUM({m}), MIN({m}), MAX({m}), AVG({m}) FROM emp".format(
            g=gname, m=m)
        if cond is not None:
            sql += " WHERE " + pred_sql(cond)
        sql += " GROUP BY " + gname
        if min_count is not None:
            sql += " HAVING COUNT(*) >= %d" % min_count
        sql += " ORDER BY g" + (" DESC" if desc else "")
        groups = {}
        order = []
        for r in emps:
            if cond is not None and bf_eval(cond, r) is not True:
                continue
            if gname == "age / 10":
                g = None if r[3] is None else int_div(r[3], 10)
            elif gname == "boss IS NULL":
                g = 1 if r[5] is None else 0
            else:
                g = r[EMP_COLS.index(gname)]
            if g not in groups:
                groups[g] = []
                order.append(g)
            groups[g].append(r)
        expect = []
        for g in order:
            rs = groups[g]
            vals = [r[mi] for r in rs if r[mi] is not None]
            s = None
            for v in vals:
                s = v if s is None else s + v
            row = [g, len(rs), len(vals), s, min(vals) if vals else None, max(vals) if vals else None,
                   s / len(vals) if vals else None]
            if min_count is None or len(rs) >= min_count:
                expect.append(row)
        expect = merge_sort(expect, make_row_cmp([[0, desc]]))
        try:
            res = db.execute(sql)
        except SqlError as e:
            print("g%03d %s" % (qn, sql))
            show_error(sql, e)
            fails += 1
            continue
        same = res.rows == expect
        if not same:
            fails += 1
        if not same or qn % 8 == 0:
            print("g%03d %s" % (qn, sql))
            render(res.cols, res.rows, 4)
        print("g%03d groups=%-3d sum=%-10d %s" % (qn, len(res.rows), checksum(res.rows), "ok" if same else "MISMATCH"))
        if not same:
            print("     got  " + str(res.rows[:3]))
            print("     want " + str(expect[:3]))
    print("group tests: %d run, %d failed" % (count, fails))
    return fails


def gen_join_tests(db, rng, data, count):
    depts = data[0]
    emps = data[1]
    orders = data[2]
    fails = 0
    for qn in range(count):
        kind = qn % 5
        if kind == 0:
            a = 20 + rng.below(40)
            lo = rng.below(1500)
            hi = lo + rng.below(600)
            n = 5 + rng.below(20)
            sql = ("SELECT e.id, e.name, o.id, o.amount FROM emp e JOIN orders o ON o.emp = e.id "
                   "WHERE e.age >= %d AND o.amount BETWEEN %d AND %d ORDER BY o.amount DESC, o.id LIMIT %d"
                   % (a, lo, hi, n))
            rows = [[e[0], e[1], o[0], o[2]] for e in emps for o in orders
                    if o[1] == e[0] and e[3] is not None and e[3] >= a and lo <= o[2] <= hi]
            expect = merge_sort(rows, make_row_cmp([[3, True], [2, False]]))[:n]
        elif kind == 1:
            city = rng.pick(CITIES)
            sql = ("SELECT e.id, e.name, d.name FROM emp e LEFT JOIN dept d ON d.id = e.dept "
                   "WHERE e.city = '%s' ORDER BY e.id" % city)
            expect = []
            for e in emps:
                if e[6] != city:
                    continue
                hits = [d for d in depts if e[2] is not None and d[0] == e[2]]
                expect.append([e[0], e[1], hits[0][1] if hits else None])
        elif kind == 2:
            item = rng.pick(ITEMS)
            sql = ("SELECT d.name, COUNT(o.id), SUM(o.amount) FROM dept d JOIN emp e ON e.dept = d.id "
                   "JOIN orders o ON o.emp = e.id WHERE o.item = '%s' GROUP BY d.name ORDER BY 2 DESC, 1" % item)
            agg = {}
            for d in depts:
                for e in emps:
                    if e[2] != d[0]:
                        continue
                    for o in orders:
                        if o[1] == e[0] and o[3] == item:
                            cur = agg.get(d[1]) or [0, 0]
                            agg[d[1]] = [cur[0] + 1, cur[1] + o[2]]
            expect = merge_sort([[k, v[0], v[1]] for k, v in agg.items()], make_row_cmp([[1, True], [0, False]]))
        elif kind == 3:
            b = 100000 + rng.below(900000)
            a = 25 + rng.below(40)
            sql = ("SELECT id, name FROM emp WHERE dept IN (SELECT id FROM dept WHERE budget > %d) AND age < %d "
                   "ORDER BY name, id" % (b, a))
            good = set([d[0] for d in depts if d[2] is not None and d[2] > b])
            rows = [[e[0], e[1]] for e in emps if e[2] in good and e[3] is not None and e[3] < a]
            expect = merge_sort(rows, make_row_cmp([[1, False], [0, False]]))
        else:
            city = rng.pick(CITIES)
            a = 20 + rng.below(45)
            sql = ("SELECT id FROM emp WHERE id NOT IN (SELECT boss FROM emp WHERE city = '%s' AND age > %d) "
                   "AND id <= 60 ORDER BY id DESC" % (city, a))
            subs = [e[5] for e in emps if e[6] == city and e[3] is not None and e[3] > a]
            if None in subs:
                expect = []
            else:
                expect = [[e[0]] for e in reversed(emps) if e[0] <= 60 and e[0] not in subs]
        try:
            res = db.execute(sql)
            db.use_index = False
            res2 = db.execute(sql) if kind != 2 else res
            db.use_index = True
        except SqlError as e:
            db.use_index = True
            print("j%03d %s" % (qn, sql))
            show_error(sql, e)
            fails += 1
            continue
        same = res.rows == expect and res2.rows == expect
        if not same:
            fails += 1
        if not same or qn < 5:
            print("j%03d %s" % (qn, sql))
            for line in res.plan:
                print("     plan: " + line)
        print("j%03d rows=%-3d sum=%-10d %s" % (qn, len(res.rows), checksum(res.rows), "ok" if same else "MISMATCH"))
        if not same:
            print("     got  " + str(res.rows[:4]))
            print("     want " + str(expect[:4]))
    print("join tests: %d run, %d failed" % (count, fails))
    return fails


def table_state(db):
    return db.execute("SELECT * FROM emp ORDER BY id").rows


def gen_txn_tests(db, rng, emps, count):
    shadow = {}
    for r in emps:
        shadow[r[0]] = list(r)
    next_id = N_EMP + 1
    fails = 0
    for tn in range(count):
        snapshot = {k: list(v) for k, v in shadow.items()}
        db.execute("BEGIN")
        log = []
        for _ in range(2 + rng.below(4)):
            op = rng.below(6)
            if op == 0:
                d = rng.below(11)
                delta = rng.below(200) - 100
                sql = "UPDATE emp SET salary = salary + %d WHERE dept = %d" % (delta, d)
                for r in shadow.values():
                    if r[2] == d and r[4] is not None:
                        r[4] = r[4] + delta
            elif op == 1:
                lo = 20 + rng.below(40)
                hi = lo + rng.below(6)
                city = rng.pick(CITIES)
                sql = "UPDATE emp SET city = '%s', age = age + 1 WHERE age BETWEEN %d AND %d" % (city, lo, hi)
                for r in shadow.values():
                    if r[3] is not None and lo <= r[3] <= hi:
                        r[6] = city
                        r[3] = r[3] + 1
            elif op == 2:
                city = rng.pick(CITIES)
                a = 30 + rng.below(30)
                sql = "DELETE FROM emp WHERE city = '%s' AND age > %d" % (city, a)
                gone = [k for k, r in shadow.items() if r[6] == city and r[3] is not None and r[3] > a]
                for k in gone:
                    del shadow[k]
            elif op == 3:
                rows = []
                for _ in range(1 + rng.below(3)):
                    row = [next_id, "New %d" % next_id, 1 + rng.below(8), 20 + rng.below(40),
                           float(2000 + rng.below(100)), None, rng.pick(CITIES)]
                    next_id += 1
                    rows.append(row)
                    shadow[row[0]] = list(row)
                sql = insert_sql("emp", rows)
            elif op == 4:
                ids = sorted(shadow.keys())
                old = rng.pick(ids)
                new = old + 5000
                sql = "UPDATE emp SET id = %d, boss = NULL WHERE id = %d" % (new, old)
                r = shadow[old]
                del shadow[old]
                r[0] = new
                r[5] = None
                shadow[new] = r
            else:
                ids = sorted(shadow.keys())
                dup = rng.pick(ids)
                sql = "INSERT INTO emp (id, name) VALUES (%d, 'ok'), (%d, 'dup')" % (next_id + 900, dup)
            try:
                res = db.execute(sql)
                log.append(res.message)
            except SqlError as e:
                log.append(type(e).__name__)
        state = table_state(db)
        expect = [shadow[k] for k in sorted(shadow.keys())]
        mid_ok = state == expect
        end = "COMMIT" if rng.chance(50) else "ROLLBACK"
        db.execute(end)
        if end == "ROLLBACK":
            shadow = snapshot
        state = table_state(db)
        expect = [shadow[k] for k in sorted(shadow.keys())]
        end_ok = state == expect
        checks = db.table("emp").check_indexes()
        idx_ok = all(c.endswith("ok)") for c in checks)
        ok = mid_ok and end_ok and idx_ok
        if not ok:
            fails += 1
        print("t%03d %-8s [%s] rows=%d sum=%d %s" % (tn, end, ", ".join(log), len(state), checksum(state),
                                                    "ok" if ok else "MISMATCH"))
        if not ok or tn % 10 == 9:
            print("     indexes: " + " ".join(checks))
    print("transaction tests: %d run, %d failed" % (count, fails))
    return [fails, [shadow[k] for k in sorted(shadow.keys())]]


def btree_stress(rng):
    fails = 0
    for degree in [2, 3, 5]:
        tree = BTree(degree)
        model = {}
        for i in range(1500 if not SMALL else 500):
            k = rng.below(800)
            tree.insert(k, i)
            model[k] = (model.get(k) or []) + [i]
        removed = 0
        for i in range(0, 1500 if not SMALL else 500, 3):
            k = rng.below(800)
            p = model.get(k)
            if p:
                r = p[len(p) // 2]
                tree.remove(k, r)
                p.remove(r)
                removed += 1
        shape = tree.check()
        bad = 0
        for _ in range(60):
            lo = rng.below(820) - 10
            hi = lo + rng.below(120)
            li = rng.chance(50)
            hinc = rng.chance(50)
            got = [[kv[0], list(kv[1])] for kv in tree.walk_range(tree.root, lo, li, hi, hinc) if kv[1]]
            want = [[k, model[k]] for k in sorted(model.keys())
                    if model[k] and (k > lo or (li and k == lo)) and (k < hi or (hinc and k == hi))]
            if got != want:
                bad += 1
        allk = [kv[0] for kv in tree.items()]
        if allk != sorted(model.keys()):
            bad += 1
        fails += bad
        print("btree t=%d height=%d nodes=%d keys=%d removed=%d ranges %s" % (
            degree, shape[0], shape[1], shape[2], removed, "ok" if bad == 0 else "%d MISMATCH" % bad))
    return fails


def csv_tests(db, rng, final_emps):
    fails = 0
    res = db.execute("SELECT * FROM orders WHERE note IS NOT NULL ORDER BY id LIMIT 12")
    text = to_csv(res.cols, res.rows)
    print("orders csv, %d bytes, %d lines:" % (len(text), text.count("\n")))
    for line in text.split("\n")[:9]:
        print("  | " + line)
    db.execute("CREATE TABLE orders2 (id INT PRIMARY KEY, emp INT, amount INT, item TEXT, note TEXT)")
    n = load_csv(db, "orders2", text)
    back = db.execute("SELECT * FROM orders2 ORDER BY id").rows
    ok = back == res.rows
    fails += 0 if ok else 1
    print("orders2 imported %d rows, checksum %d vs %d %s" % (n, checksum(back), checksum(res.rows),
                                                              "ok" if ok else "MISMATCH"))
    res = db.execute("SELECT * FROM emp ORDER BY id")
    text = to_csv(res.cols, res.rows)
    db.execute("CREATE TABLE emp2 (city TEXT, boss INT, salary REAL, age INT, dept INT, name TEXT, id INT)")
    n = load_csv(db, "emp2", text)
    back = db.execute("SELECT id, name, dept, age, salary, boss, city FROM emp2 ORDER BY id").rows
    ok = back == res.rows and back == final_emps
    fails += 0 if ok else 1
    print("emp csv %d bytes -> emp2 %d rows, checksum %d %s" % (len(text), n, checksum(back),
                                                               "ok" if ok else "MISMATCH"))
    tricky = [[1, 'quote "inside"'], [2, "comma, here"], [3, "line\nbreak"], [4, ""], [5, None], [6, "  sp"],
              [7, '"'], [8, ',,'], [9, "trail\n"]]
    db.execute("CREATE TABLE tricky (k INT, v TEXT)")
    text = to_csv(["k", "v"], tricky)
    print("tricky csv: " + repr(text))
    load_csv(db, "tricky", text)
    back = db.execute("SELECT k, v FROM tricky ORDER BY k").rows
    ok = back == tricky
    fails += 0 if ok else 1
    print("tricky round trip %s: %s" % ("ok" if ok else "MISMATCH", [display(r[1]) for r in back]))
    try:
        load_csv(db, "tricky", "k,v\n1,a,b\n")
    except SqlError as e:
        print("bad csv: %s" % e)
    return fails


# ---------------------------------------------------------------- main

def main():
    rng = Lcg(20261208)
    data = make_data(rng)
    db = Database()
    section("load")
    load(db, data)
    same = [db.table("dept").all_rows() == data[0], db.table("emp").all_rows() == data[1],
            db.table("orders").all_rows() == data[2]]
    print("stored rows equal generated rows: " + str(same))

    section("showcase")
    for sql in SHOWCASE:
        run_show(db, sql)

    section("errors")
    before = checksum(db.table("emp").all_rows())
    for sql in ERRORS:
        run_show(db, sql)
    after = checksum(db.table("emp").all_rows())
    print("emp unchanged by failed statements: %s (%d)" % (before == after, after))

    section("transaction demo")
    for sql in ["BEGIN", "BEGIN", "INSERT INTO dept VALUES (20, 'Temp', 1.5), (21, 'Temp2', NULL)",
                "CREATE TABLE scratch (a INT, b TEXT)", "INSERT INTO scratch VALUES (1, 'x'), (2, NULL)",
                "UPDATE dept SET budget = budget * 2 WHERE id <= 3", "DELETE FROM dept WHERE id = 8",
                "SELECT id, name, budget FROM dept ORDER BY id", "ROLLBACK",
                "SELECT id, name, budget FROM dept ORDER BY id", "SELECT * FROM scratch", "ROLLBACK"]:
        run_show(db, sql)
    for sql in ["BEGIN", "UPDATE emp SET age = age + 100 WHERE age > 60", "DELETE FROM orders WHERE amount < 10",
                "COMMIT", "SELECT id, age FROM emp WHERE age > 150 ORDER BY id",
                "SELECT COUNT(*) FROM orders WHERE amount < 10"]:
        run_show(db, sql)
    run_show(db, "UPDATE emp SET age = age - 100 WHERE age > 150")
    print("indexes: " + " ".join(db.table("emp").check_indexes() + db.table("orders").check_indexes()))
    data[2] = db.table("orders").all_rows()

    total_fail = 0
    section("generated selects")
    total_fail += gen_select_tests(db, rng, db.table("emp").all_rows(), 100 if SMALL else 260)
    section("generated groups")
    total_fail += gen_group_tests(db, rng, db.table("emp").all_rows(), 30 if SMALL else 80)
    section("generated joins")
    total_fail += gen_join_tests(db, rng, data, 25 if SMALL else 60)
    section("generated transactions")
    out = gen_txn_tests(db, rng, db.table("emp").all_rows(), 20 if SMALL else 50)
    total_fail += out[0]
    section("b-tree")
    total_fail += btree_stress(rng)
    section("csv")
    total_fail += csv_tests(db, rng, out[1])

    section("summary")
    for name in sorted(db.tables.keys()):
        t = db.tables[name]
        print("{:<8} rows={:<4} indexes={:<2} checksum={}".format(name, len(t.rows), len(t.indexes),
                                                                checksum(t.all_rows())))
    print("counters: " + ", ".join(["%s=%d" % (k, db.counts[k]) for k in sorted(db.counts.keys())]))
    print("failures: %d" % total_fail)


main()
