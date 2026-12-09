# Small Lisp interpreter: tokenizer, recursive parser, env chain, closures, recursion.
class Env:
    def __init__(self, params, args, outer):
        self.vars = {}
        self.outer = outer
        i = 0
        while i < len(params):
            self.vars[params[i]] = args[i]
            i += 1
    def find(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e
            e = e.outer
        return None
    def get(self, name):
        e = self.find(name)
        if e is None:
            return None
        return e.vars[name]
    def set(self, name, v):
        e = self.find(name)
        if e is None:
            self.vars[name] = v
        else:
            e.vars[name] = v

class Lambda:
    def __init__(self, params, body, env):
        self.params = params
        self.body = body
        self.env = env
    def show(self):
        return "<lambda/" + str(len(self.params)) + ">"

def tokenize(src):
    return src.replace("(", " ( ").replace(")", " ) ").split()

def parse(tokens, pos):
    tok = tokens[pos]
    if tok == "(":
        out = []
        pos += 1
        while tokens[pos] != ")":
            node, pos = parse(tokens, pos)
            out.append(node)
        return out, pos + 1
    if tok.lstrip("-").isdigit():
        return int(tok), pos + 1
    return tok, pos + 1

def parse_all(src):
    toks = tokenize(src)
    pos = 0
    out = []
    while pos < len(toks):
        node, pos = parse(toks, pos)
        out.append(node)
    return out

def make_global():
    g = Env([], [], None)
    g.vars["+"] = lambda a: sum(a)
    g.vars["-"] = lambda a: a[0] - a[1] if len(a) > 1 else -a[0]
    g.vars["*"] = lambda a: a[0] * a[1]
    g.vars["<"] = lambda a: a[0] < a[1]
    g.vars["="] = lambda a: a[0] == a[1]
    g.vars["list"] = lambda a: list(a)
    g.vars["car"] = lambda a: a[0][0]
    g.vars["cdr"] = lambda a: a[0][1:]
    g.vars["cons"] = lambda a: [a[0]] + a[1]
    g.vars["null?"] = lambda a: len(a[0]) == 0
    g.vars["len"] = lambda a: len(a[0])
    return g

def evaluate(x, env):
    while True:
        if isinstance(x, str):
            return env.get(x)
        if isinstance(x, int):
            return x
        op = x[0]
        if op == "quote":
            return x[1]
        if op == "if":
            if evaluate(x[1], env):
                x = x[2]
            else:
                x = x[3]
            continue
        if op == "define":
            env.vars[x[1]] = evaluate(x[2], env)
            return None
        if op == "set!":
            env.set(x[1], evaluate(x[2], env))
            return None
        if op == "lambda":
            return Lambda(x[1], x[2], env)
        if op == "begin":
            for e in x[1:-1]:
                evaluate(e, env)
            x = x[-1]
            continue
        f = evaluate(op, env)
        args = [evaluate(a, env) for a in x[1:]]
        if isinstance(f, Lambda):
            env = Env(f.params, args, f.env)
            x = f.body
            continue
        return f(args)

def lisp_str(v):
    if isinstance(v, list):
        return "(" + " ".join([lisp_str(e) for e in v]) + ")"
    if v is True:
        return "#t"
    if v is False:
        return "#f"
    return str(v)

program = """
(define fact (lambda (n) (if (< n 2) 1 (* n (fact (- n 1))))))
(fact 10)
(fact 20)
(define fib (lambda (n) (if (< n 2) n (+ (fib (- n 1)) (fib (- n 2))))))
(fib 15)
(define make-counter (lambda () (begin (define c 0) (lambda () (begin (set! c (+ c 1)) c)))))
(define c1 (make-counter))
(define c2 (make-counter))
(c1) (c1) (c1) (c2)
(define map (lambda (f xs) (if (null? xs) (quote ()) (cons (f (car xs)) (map f (cdr xs))))))
(map (lambda (x) (* x x)) (list 1 2 3 4 5 6))
(define filter (lambda (p xs) (if (null? xs) (quote ()) (if (p (car xs)) (cons (car xs) (filter p (cdr xs))) (filter p (cdr xs))))))
(filter (lambda (x) (< x 4)) (list 5 1 7 3 2 9 0))
(define loop (lambda (i acc) (if (= i 0) acc (loop (- i 1) (+ acc i)))))
(loop 5000 0)
(define compose (lambda (f g) (lambda (x) (f (g x)))))
((compose (lambda (x) (* x 2)) (lambda (x) (+ x 3))) 10)
(define qs (lambda (xs) (if (null? xs) (quote ()) (begin (define p (car xs)) (define rest (cdr xs)) (append3 (qs (filter (lambda (y) (< y p)) rest)) (list p) (qs (filter (lambda (y) (< (- p 1) y)) rest)))))))
(define append (lambda (a b) (if (null? a) b (cons (car a) (append (cdr a) b)))))
(define append3 (lambda (a b c) (append a (append b c))))
(qs (list 9 3 7 1 8 2 6 4 5 0 3 7))
(len (qs (list 9 3 7 1 8 2 6 4 5 0 3 7)))
(fact (quote 5))
"""

g = make_global()
for expr in parse_all(program):
    r = evaluate(expr, g)
    if r is not None:
        print(lisp_str(r))
print(g.get("fact").show(), sorted(g.vars.keys())[:6])
