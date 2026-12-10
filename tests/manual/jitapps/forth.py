# A small Forth: tokenizer, compiler to a flat int code list, inner interpreter with a data stack, a return
# stack, variables, DO/LOOP, IF/ELSE/THEN, BEGIN/UNTIL, recursion, strings and errors caught per line.
# Same output in CPython and zen. FORTH_N changes the size of the work programs.
import os

OP_LIT = 0
OP_CALL = 1
OP_RET = 2
OP_JMP = 3
OP_JZ = 4
OP_ADD = 5
OP_SUB = 6
OP_MUL = 7
OP_DIV = 8
OP_MOD = 9
OP_DUP = 10
OP_DROP = 11
OP_SWAP = 12
OP_OVER = 13
OP_ROT = 14
OP_LT = 15
OP_GT = 16
OP_EQ = 17
OP_FETCH = 18
OP_STORE = 19
OP_DOT = 20
OP_EMIT = 21
OP_DO = 22
OP_LOOP = 23
OP_I = 24
OP_J = 25
OP_AND = 26
OP_OR = 27
OP_NOT = 28
OP_STR = 29
OP_CR = 30
OP_TOR = 31
OP_FROMR = 32
OP_PLOOP = 33
OP_NEG = 34
OP_SHL = 35
OP_SHR = 36
OP_XOR = 37
OP_DEPTH = 38
OP_THROW = 39
OP_HALT = 40

PRIMS = {"+": OP_ADD, "-": OP_SUB, "*": OP_MUL, "/": OP_DIV, "mod": OP_MOD, "dup": OP_DUP, "drop": OP_DROP,
         "swap": OP_SWAP, "over": OP_OVER, "rot": OP_ROT, "<": OP_LT, ">": OP_GT, "=": OP_EQ, "@": OP_FETCH,
         "!": OP_STORE, ".": OP_DOT, "emit": OP_EMIT, "i": OP_I, "j": OP_J, "and": OP_AND, "or": OP_OR,
         "not": OP_NOT, "cr": OP_CR, ">r": OP_TOR, "r>": OP_FROMR, "negate": OP_NEG, "lshift": OP_SHL,
         "rshift": OP_SHR, "xor": OP_XOR, "depth": OP_DEPTH, "throw": OP_THROW}


class ForthError(Exception):
    def __init__(self, msg):
        Exception.__init__(self, msg)
        self.msg = msg


class Forth:
    def __init__(self):
        self.code = []
        self.words = {}
        self.vars = {}
        self.mem = [0] * 4096
        self.here = 0
        self.strings = []
        self.out = []
        self.steps = 0
        self.max_depth = 0

    def tokenize(self, src):
        toks = []
        i = 0
        n = len(src)
        while i < n:
            c = src[i]
            if c == " " or c == "\n" or c == "\t":
                i += 1
                continue
            if c == "(":
                while i < n and src[i] != ")":
                    i += 1
                i += 1
                continue
            if c == "." and i + 1 < n and src[i + 1] == '"':
                j = i + 3
                k = j
                while k < n and src[k] != '"':
                    k += 1
                toks.append(['str', src[j:k]])
                i = k + 1
                continue
            j = i
            while j < n and src[j] != " " and src[j] != "\n" and src[j] != "\t":
                j += 1
            toks.append(['w', src[i:j].lower()])
            i = j
        return toks

    def is_number(self, t):
        if len(t) == 0:
            return False
        s = 0
        if t[0] == "-":
            if len(t) == 1:
                return False
            s = 1
        for c in t[s:]:
            if c < "0" or c > "9":
                return False
        return True

    def compile(self, src):
        toks = self.tokenize(src)
        start = len(self.code)
        ctl = []
        defining = None
        def_start = 0
        main_parts = []
        pos = 0
        while pos < len(toks):
            kind = toks[pos][0]
            t = toks[pos][1]
            pos += 1
            if kind == 'str':
                self.strings.append(t)
                self.emit2(OP_STR, len(self.strings) - 1)
                continue
            if t == ":":
                defining = toks[pos][1]
                pos += 1
                self.emit2(OP_JMP, 0)
                ctl.append(['def', len(self.code) - 1])
                def_start = len(self.code)
                self.words[defining] = def_start
                continue
            if t == ";":
                self.code.append(OP_RET)
                c = ctl.pop()
                if c[0] != 'def':
                    raise ForthError("unbalanced ; in " + defining)
                self.code[c[1]] = len(self.code)
                defining = None
                continue
            if t == "variable":
                name = toks[pos][1]
                pos += 1
                self.vars[name] = self.here
                self.here += 1
                continue
            if t == "if":
                self.emit2(OP_JZ, 0)
                ctl.append(['if', len(self.code) - 1])
                continue
            if t == "else":
                c = ctl.pop()
                self.emit2(OP_JMP, 0)
                ctl.append(['if', len(self.code) - 1])
                self.code[c[1]] = len(self.code)
                continue
            if t == "then":
                c = ctl.pop()
                if c[0] != 'if':
                    raise ForthError("then without if")
                self.code[c[1]] = len(self.code)
                continue
            if t == "begin":
                ctl.append(['begin', len(self.code)])
                continue
            if t == "until":
                c = ctl.pop()
                self.emit2(OP_JZ, c[1])
                continue
            if t == "do":
                self.code.append(OP_DO)
                ctl.append(['do', len(self.code)])
                continue
            if t == "loop" or t == "+loop":
                c = ctl.pop()
                if t == "loop":
                    self.emit2(OP_LOOP, c[1])
                else:
                    self.emit2(OP_PLOOP, c[1])
                continue
            if t == "recurse":
                self.emit2(OP_CALL, def_start)
                continue
            if t in PRIMS:
                self.code.append(PRIMS[t])
                continue
            if t in self.words:
                self.emit2(OP_CALL, self.words[t])
                continue
            if t in self.vars:
                self.emit2(OP_LIT, self.vars[t])
                continue
            if self.is_number(t):
                self.emit2(OP_LIT, int(t))
                continue
            raise ForthError("unknown word: " + t)
        if len(ctl) != 0:
            raise ForthError("unclosed " + ctl[-1][0])
        self.code.append(OP_HALT)
        return start

    def emit2(self, op, arg):
        self.code.append(op)
        self.code.append(arg)

    def run(self, pc):
        code = self.code
        mem = self.mem
        ds = []
        rs = []
        out = self.out
        steps = 0
        while True:
            op = code[pc]
            pc += 1
            steps += 1
            if op == OP_LIT:
                ds.append(code[pc])
                pc += 1
            elif op == OP_ADD:
                b = ds.pop()
                ds[-1] = (ds[-1] + b) & 0xFFFFFFFF
            elif op == OP_SUB:
                b = ds.pop()
                ds[-1] = (ds[-1] - b) & 0xFFFFFFFF
            elif op == OP_MUL:
                b = ds.pop()
                ds[-1] = (ds[-1] * b) & 0xFFFFFFFF
            elif op == OP_DIV:
                b = ds.pop()
                if b == 0:
                    raise ForthError("division by zero")
                ds[-1] = ds[-1] // b
            elif op == OP_MOD:
                b = ds.pop()
                if b == 0:
                    raise ForthError("division by zero")
                ds[-1] = ds[-1] % b
            elif op == OP_DUP:
                ds.append(ds[-1])
            elif op == OP_DROP:
                ds.pop()
            elif op == OP_SWAP:
                ds[-1], ds[-2] = ds[-2], ds[-1]
            elif op == OP_OVER:
                ds.append(ds[-2])
            elif op == OP_ROT:
                a = ds.pop(-3)
                ds.append(a)
            elif op == OP_LT:
                b = ds.pop()
                ds[-1] = 1 if ds[-1] < b else 0
            elif op == OP_GT:
                b = ds.pop()
                ds[-1] = 1 if ds[-1] > b else 0
            elif op == OP_EQ:
                b = ds.pop()
                ds[-1] = 1 if ds[-1] == b else 0
            elif op == OP_AND:
                b = ds.pop()
                ds[-1] = ds[-1] & b
            elif op == OP_OR:
                b = ds.pop()
                ds[-1] = ds[-1] | b
            elif op == OP_XOR:
                b = ds.pop()
                ds[-1] = ds[-1] ^ b
            elif op == OP_SHL:
                b = ds.pop()
                ds[-1] = (ds[-1] << b) & 0xFFFFFFFF
            elif op == OP_SHR:
                b = ds.pop()
                ds[-1] = ds[-1] >> b
            elif op == OP_NOT:
                ds[-1] = 1 if ds[-1] == 0 else 0
            elif op == OP_NEG:
                ds[-1] = (-ds[-1]) & 0xFFFFFFFF
            elif op == OP_FETCH:
                ds[-1] = mem[ds[-1]]
            elif op == OP_STORE:
                a = ds.pop()
                mem[a] = ds.pop()
            elif op == OP_JMP:
                pc = code[pc]
            elif op == OP_JZ:
                if ds.pop() == 0:
                    pc = code[pc]
                else:
                    pc += 1
            elif op == OP_CALL:
                rs.append(pc + 1)
                if len(rs) > self.max_depth:
                    self.max_depth = len(rs)
                if len(rs) > 500:
                    raise ForthError("return stack overflow")
                pc = code[pc]
            elif op == OP_RET:
                pc = rs.pop()
            elif op == OP_DO:
                start = ds.pop()
                limit = ds.pop()
                rs.append(limit)
                rs.append(start)
            elif op == OP_LOOP:
                rs[-1] += 1
                if rs[-1] < rs[-2]:
                    pc = code[pc]
                else:
                    rs.pop()
                    rs.pop()
                    pc += 1
            elif op == OP_PLOOP:
                rs[-1] += ds.pop()
                if rs[-1] < rs[-2]:
                    pc = code[pc]
                else:
                    rs.pop()
                    rs.pop()
                    pc += 1
            elif op == OP_I:
                ds.append(rs[-1])
            elif op == OP_J:
                ds.append(rs[-3])
            elif op == OP_TOR:
                rs.append(ds.pop())
            elif op == OP_FROMR:
                ds.append(rs.pop())
            elif op == OP_DOT:
                out.append(str(ds.pop()))
            elif op == OP_EMIT:
                out.append(chr(ds.pop()))
            elif op == OP_STR:
                out.append(self.strings[code[pc]])
                pc += 1
            elif op == OP_CR:
                out.append("\n")
            elif op == OP_DEPTH:
                ds.append(len(ds))
            elif op == OP_THROW:
                raise ForthError("throw %d" % ds.pop())
            elif op == OP_HALT:
                self.steps += steps
                return ds
            else:
                raise ForthError("bad op %d" % op)

    def eval_line(self, src):
        try:
            start = self.compile(src)
            ds = self.run(start)
            text = " ".join(self.out).replace(" \n ", "\n")
            self.out = []
            if len(ds) > 8:
                return "ok %s depth %d top %s" % (text, len(ds), ds[-3:])
            return "ok %s %s" % (text, ds)
        except ForthError as e:
            self.out = []
            return "error: " + e.msg
        except IndexError:
            self.out = []
            return "error: stack underflow"


PROGRAM = """
: sq dup * ;
: fact dup 2 < if drop 1 else dup 1 - recurse * then ;
: fib dup 2 < if else dup 1 - recurse swap 2 - recurse + then ;
: gcd begin swap over mod dup 0 = until drop ;
variable count
variable seed
: rnd seed @ 1103515245 * 12345 + 2147483647 and dup seed ! ;
: collatz ( n -- steps ) 0 swap begin dup 1 = not if dup 2 mod if 3 * 1 + else 2 / then swap 1 + swap 0 else 1 then until drop ;
: sumsq 0 swap 0 do i sq + loop ;
: primes 0 count ! 2 do 1 i 2 do j i mod 0 = if drop 0 then loop if count @ 1 + count ! then loop count @ ;
: stars 0 do 42 emit loop ;
: tri 1 + 1 do i stars cr loop ;
: evens 0 swap 0 do i + 2 +loop ;
: maxcollatz 0 0 rot 1 do i collatz 2dup-free over over < if swap drop i swap drop i collatz then loop ;
"""

LINES = [
    "5 sq .",
    "10 fact .",
    "20 fib .",
    "1071 462 gcd .",
    "27 collatz .",
    "100 sumsq .",
    "4 tri",
    "100 evens .",
    ". .\" never\"",
    "1 0 / .",
    "5 throw",
    ": bad if ;",
    "nosuchword",
    "1 2 3 rot . . .",
    "65 emit 66 emit 67 emit",
    ".\" hello world\" cr",
    "1 2 3 depth",
    "7 3 xor 1 4 lshift 256 2 rshift . . .",
    ": deep recurse ; deep",
]


def main():
    n = int(os.getenv("FORTH_N") or "1")
    f = Forth()
    for line in PROGRAM.strip().split("\n"):
        if "2dup-free" in line:
            continue
        r = f.eval_line(line)
        if r != "ok  []":
            print("def:", r)
    for line in LINES:
        print(line, "->", f.eval_line(line))
    work = [
        "0 seed ! 0 %d 0 do rnd 1000 mod + loop ." % (20000 * n),
        "%d primes ." % (300 * n),
        "0 %d 1 do i collatz + loop ." % (2000 * n),
        "%d fib ." % (18 + n),
        "0 %d 0 do i 2 0 do i j + + loop loop ." % (5000 * n),
    ]
    for w in work:
        print(w, "->", f.eval_line(w))
    print("steps", f.steps, "maxdepth", f.max_depth, "code", len(f.code), "words", len(f.words))


main()
