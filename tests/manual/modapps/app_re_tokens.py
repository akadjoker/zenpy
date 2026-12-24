# A tokenizer and calculator for a small language: one alternation of named groups walked with finditer, as in the
# documentation of `re`, then an operator-precedence evaluator over the tokens.
#   app_re_tokens.py [copies]
import re
import sys

SPEC = [
    ("COMMENT", r"//[^\n]*|/\*(?:[^*]|\*(?!/))*\*/"),
    ("NUMBER", r"\d+(?:\.\d*)?(?:[eE][+-]?\d+)?"),
    ("STRING", r'"(?:[^"\\\n]|\\.)*"'),
    ("ASSIGN", r":="),
    ("END", r";"),
    ("ID", r"[A-Za-z_à-ÿ][\wà-ÿ]*"),
    ("OP", r"[-+*/()^]|[<>=!]=?|\*\*"),
    ("NEWLINE", r"\n"),
    ("SKIP", r"[ \t\r]+"),
    ("MISMATCH", r"."),
]
TOKEN = re.compile("|".join(["(?P<%s>%s)" % (name, rx) for name, rx in SPEC]), re.ASCII)
KEYWORDS = {"print", "if", "then"}
ESCAPE = re.compile(r'\\(?:u([0-9a-fA-F]{4})|(.))')


class Token:
    def __init__(self, kind, value, line, text):
        self.kind = kind
        self.value = value
        self.line = line
        self.text = text


def unescape(m):
    if m.group(1):
        return chr(int(m.group(1), 16))
    return {"n": "\n", "t": "\t"}.get(m.group(2), m.group(2))


def tokenize(code):
    line = 1
    for mo in TOKEN.finditer(code):
        kind = mo.lastgroup
        value = mo.group()
        text = value
        if kind == "NUMBER":
            value = float(value) if "." in value or "e" in value.lower() else int(value)
        elif kind == "STRING":
            value = ESCAPE.sub(unescape, value[1:-1])
        elif kind == "ID" and value in KEYWORDS:
            kind = value.upper()
        elif kind == "NEWLINE":
            line += 1
            continue
        elif kind == "COMMENT":
            line += value.count("\n")
            continue
        elif kind == "SKIP":
            continue
        elif kind == "MISMATCH":
            raise RuntimeError("%r unexpected on line %d" % (value, line))
        yield Token(kind, value, line, text)


PREC = {"<": 1, "==": 1, "+": 2, "-": 2, "*": 3, "/": 3}


class Machine:
    def __init__(self, code):
        self.tokens = [t for t in tokenize(code)]
        self.at = 0
        self.vars = {}
        self.out = []

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else Token("EOF", None, 0, "")

    def take(self, kind):
        t = self.peek()
        if t.kind != kind:
            raise RuntimeError("line %d: expected %s, got %s" % (t.line, kind, t.kind))
        self.at += 1
        return t

    def primary(self):
        t = self.peek()
        self.at += 1
        if t.kind in ("NUMBER", "STRING"):
            return t.value
        if t.kind == "ID":
            return self.vars[t.value]
        if t.text == "(":
            v = self.expr(0)
            self.at += 1
            return v
        if t.text == "-":
            return -self.primary()
        raise RuntimeError("line %d: unexpected %s" % (t.line, t.text))

    def expr(self, least):
        a = self.primary()
        while True:
            t = self.peek()
            p = PREC.get(t.text, 0) if t.kind == "OP" else 0
            if p <= least:
                return a
            self.at += 1
            b = self.expr(p)
            if t.text == "+":
                a = a + b
            elif t.text == "-":
                a = a - b
            elif t.text == "*":
                a = a * b
            elif t.text == "/":
                a = a / b
            elif t.text == "<":
                a = a < b
            else:
                a = a == b

    def run(self):
        while self.peek().kind != "EOF":
            run = True
            if self.peek().kind == "IF":
                self.at += 1
                run = self.expr(0)
                self.take("THEN")
            if self.peek().kind == "PRINT":
                self.at += 1
                v = self.expr(0)
                if run:
                    self.out.append(str(v))
            else:
                name = self.take("ID").value
                self.take("ASSIGN")
                v = self.expr(0)
                if run:
                    self.vars[name] = v
            self.take("END")


PROGRAM = r'''
// área de um círculo, em milésimos
raio := 12;  pi := 3.14159;
área := pi * raio * raio;
print área;
/* um comentário
   com várias linhas ** e estrelas */
título := "ação\t\"citada\" \u00e9 \\ fim";
print título;
total := (1 + 2) * -3 + 10 / 4;
if total < 0 then print "negativo";
if raio == 12 then total := total + 1.5e2;
print total;
print total == total;
'''

copies = int(sys.argv[1]) if len(sys.argv) > 1 else 40
m = Machine(PROGRAM * copies)
m.run()
print(len(m.tokens), len(m.out), m.tokens[-1].line)
for line in m.out[:7]:
    print(line)
kinds = {}
for t in m.tokens:
    kinds[t.kind] = kinds.get(t.kind, 0) + 1
print([[k, kinds[k]] for k in sorted(kinds)])
for wrong in ["a := 1;\nb := 2 # 3;", "x := @;", "print 1", "y = 3;"]:
    try:
        Machine(wrong).run()
    except RuntimeError as e:
        print("error:", e)
