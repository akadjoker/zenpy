# A small 16-bit CPU (8 registers, sp, flags C Z N V, byte memory of 64 KB, output mapped at 0xFF00) with a
# two-pass assembler (labels, .org .equ .word .byte .space .align, expressions), a disassembler and several
# programs written in its assembly. The same file runs in CPython and in zen; the output must match line by line.
#
# CPU_LEVEL=small traces less often and runs fewer flag cases (for the slow GC-stress binary).

import os

LEVEL = os.getenv("CPU_LEVEL")
if LEVEL is None:
    LEVEL = "full"
SMALL = LEVEL == "small"

MASK = 0xFFFF
SP = 8
ABS = 15
OUT_CHAR = 0xFF00
OUT_DEC = 0xFF02
OUT_HEX = 0xFF04
OUT_NL = 0xFF06

# name -> [opcode, kind]
OPS = {
    "nop": [0x00, "none"], "halt": [0x01, "none"], "ret": [0x2E, "none"],
    "mov": [0x02, "rr"], "add": [0x08, "rr"], "adc": [0x09, "rr"], "sub": [0x0A, "rr"], "sbc": [0x0B, "rr"],
    "and": [0x0C, "rr"], "or": [0x0D, "rr"], "xor": [0x0E, "rr"], "cmp": [0x0F, "rr"],
    "mul": [0x31, "rr"], "divu": [0x32, "rr"], "modu": [0x33, "rr"], "shlv": [0x37, "rr"], "shrv": [0x38, "rr"],
    "movi": [0x03, "ri"], "addi": [0x10, "ri"], "subi": [0x11, "ri"], "andi": [0x12, "ri"], "ori": [0x13, "ri"],
    "xori": [0x14, "ri"], "cmpi": [0x15, "ri"],
    "shl": [0x16, "rn"], "shr": [0x17, "rn"], "sar": [0x18, "rn"], "rol": [0x19, "rn"], "ror": [0x1A, "rn"],
    "not": [0x1B, "r"], "neg": [0x1C, "r"], "inc": [0x1D, "r"], "dec": [0x1E, "r"], "push": [0x2F, "r"],
    "pop": [0x30, "r"], "swap": [0x34, "r"], "jmpr": [0x35, "r"], "callr": [0x36, "r"],
    "ld": [0x04, "rm"], "ldb": [0x06, "rm"], "st": [0x05, "mr"], "stb": [0x07, "mr"],
    "jmp": [0x1F, "i"], "jz": [0x20, "i"], "jnz": [0x21, "i"], "jc": [0x22, "i"], "jnc": [0x23, "i"],
    "jn": [0x24, "i"], "jnn": [0x25, "i"], "jv": [0x26, "i"], "jlt": [0x27, "i"], "jge": [0x28, "i"],
    "jgt": [0x29, "i"], "jle": [0x2A, "i"], "ja": [0x2B, "i"], "jbe": [0x2C, "i"], "call": [0x2D, "i"],
}
NAMES = {}
for op_name in OPS:
    NAMES[OPS[op_name][0]] = op_name

REG_NAMES = ["r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7", "sp"]


def size_of(kind):
    return 4 if kind == "ri" or kind == "rm" or kind == "mr" or kind == "i" else 2


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def hexbytes(bs):
    return " ".join(["%02X" % b for b in bs])


# ---------------------------------------------------------------- assembler

class AsmError(Exception):
    def __init__(self, msg, line):
        Exception.__init__(self, "line %d: %s" % (line, msg))
        self.msg = msg
        self.line = line


def tokenize_expr(text, line):
    toks = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == " " or c == "\t":
            i += 1
        elif c.isdigit():
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j].replace("_", "")
            try:
                if word.startswith("0x") or word.startswith("0X"):
                    toks.append(["num", int(word[2:], 16)])
                elif word.startswith("0b"):
                    toks.append(["num", int(word[2:], 2)])
                else:
                    toks.append(["num", int(word)])
            except ValueError as e:
                raise AsmError("bad number '%s' (%s)" % (word, str(e)), line)
            i = j
        elif c.isalpha() or c == "_" or c == ".":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_" or text[j] == "."):
                j += 1
            toks.append(["id", text[i:j]])
            i = j
        elif c == "'":
            if i + 2 >= n or text[i + 2] != "'":
                raise AsmError("bad character literal", line)
            toks.append(["num", ord(text[i + 1])])
            i += 3
        elif text[i:i + 2] == "<<" or text[i:i + 2] == ">>":
            toks.append(["op", text[i:i + 2]])
            i += 2
        elif c in "+-*/%&|^~()$":
            toks.append(["op", c])
            i += 1
        else:
            raise AsmError("unexpected '%s' in expression" % c, line)
    return toks


class ExprParser:
    def __init__(self, toks, syms, pc, strict, line):
        self.toks = toks
        self.pos = 0
        self.syms = syms
        self.pc = pc
        self.strict = strict
        self.line = line
        self.unresolved = False

    def peek(self):
        if self.pos < len(self.toks):
            return self.toks[self.pos]
        return ["end", None]

    def take_op(self, ops):
        t = self.peek()
        if t[0] == "op" and t[1] in ops:
            self.pos += 1
            return t[1]
        return None

    def parse(self):
        v = self.or_expr()
        if self.pos != len(self.toks):
            raise AsmError("junk after expression: %s" % str(self.peek()[1]), self.line)
        return v

    def or_expr(self):
        v = self.xor_expr()
        while self.take_op(["|"]) is not None:
            v = v | self.xor_expr()
        return v

    def xor_expr(self):
        v = self.and_expr()
        while self.take_op(["^"]) is not None:
            v = v ^ self.and_expr()
        return v

    def and_expr(self):
        v = self.shift_expr()
        while self.take_op(["&"]) is not None:
            v = v & self.shift_expr()
        return v

    def shift_expr(self):
        v = self.add_expr()
        while True:
            op = self.take_op(["<<", ">>"])
            if op is None:
                return v
            r = self.add_expr()
            v = (v << r) & 0xFFFFFFFF if op == "<<" else v >> r

    def add_expr(self):
        v = self.mul_expr()
        while True:
            op = self.take_op(["+", "-"])
            if op is None:
                return v
            r = self.mul_expr()
            v = v + r if op == "+" else v - r

    def mul_expr(self):
        v = self.unary()
        while True:
            op = self.take_op(["*", "/", "%"])
            if op is None:
                return v
            r = self.unary()
            if op == "*":
                v = v * r
            elif r == 0:
                if self.strict:
                    raise AsmError("division by zero in expression", self.line)
                v = 0
            elif op == "/":
                v = v // r
            else:
                v = v % r

    def unary(self):
        op = self.take_op(["-", "~", "+"])
        if op == "-":
            return -self.unary()
        if op == "~":
            return ~self.unary()
        if op == "+":
            return self.unary()
        t = self.peek()
        self.pos += 1
        if t[0] == "num":
            return t[1]
        if t[0] == "id":
            if t[1] in self.syms:
                return self.syms[t[1]]
            if self.strict:
                raise AsmError("undefined symbol '%s'" % t[1], self.line)
            self.unresolved = True
            return 0
        if t[0] == "op" and t[1] == "$":
            return self.pc
        if t[0] == "op" and t[1] == "(":
            v = self.or_expr()
            if self.take_op([")"]) is None:
                raise AsmError("missing ')'", self.line)
            return v
        raise AsmError("expected a value, got %s" % str(t[1]), self.line)


def split_operands(text):
    out = []
    cur = ""
    depth = 0
    quote = False
    for c in text:
        if quote:
            cur += c
            if c == '"':
                quote = False
        elif c == '"':
            quote = True
            cur += c
        elif c == "[":
            depth += 1
            cur += c
        elif c == "]":
            depth -= 1
            cur += c
        elif c == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    if cur.strip() != "":
        out.append(cur.strip())
    return out


def strip_comment(text):
    quote = False
    for i in range(len(text)):
        c = text[i]
        if c == '"':
            quote = not quote
        elif c == ";" and not quote:
            return text[:i]
    return text


class Assembler:
    def __init__(self):
        self.syms = {}
        self.listing = []
        self.errors = []

    def value(self, text, pc, strict, line):
        p = ExprParser(tokenize_expr(text, line), self.syms, pc, strict, line)
        return p.parse()

    def reg(self, text, line):
        t = text.strip().lower()
        if t in REG_NAMES:
            return REG_NAMES.index(t)
        raise AsmError("bad register '%s'" % text, line)

    def mem(self, text, pc, strict, line):
        t = text.strip()
        if not (t.startswith("[") and t.endswith("]")):
            raise AsmError("expected [reg+offset], got '%s'" % text, line)
        inner = t[1:-1].strip()
        head = inner
        rest = ""
        for k in range(len(inner)):
            if inner[k] == "+" or inner[k] == "-":
                head = inner[:k].strip()
                rest = inner[k:]
                break
        if head.lower() in REG_NAMES:
            off = self.value(rest, pc, strict, line) if rest.strip() != "" else 0
            return [REG_NAMES.index(head.lower()), off]
        return [ABS, self.value(inner, pc, strict, line)]

    def parse_lines(self, src):
        out = []
        num = 0
        for raw in src.split("\n"):
            num += 1
            text = strip_comment(raw).strip()
            label = None
            if ":" in text and not text.startswith(".") and '"' not in text.split(":")[0]:
                k = text.index(":")
                label = text[:k].strip()
                text = text[k + 1:].strip()
            mnem = ""
            args = ""
            if text != "":
                parts = text.split(None, 1)
                mnem = parts[0].lower()
                args = parts[1] if len(parts) > 1 else ""
                if len(parts) > 1 and parts[1].strip().startswith("="):
                    mnem = ".equ"
                    args = parts[0] + "," + parts[1].strip()[1:]
            out.append([num, label, mnem, args, raw])
        return out

    def data_bytes(self, mnem, args, pc, strict, line):
        bs = []
        for a in split_operands(args):
            if mnem == ".byte" and a.startswith('"'):
                body = a[1:-1].replace("\\n", "\n")
                for ch in body:
                    bs.append(ord(ch))
            else:
                v = self.value(a, pc + len(bs), strict, line)
                if mnem == ".byte":
                    if v < -128 or v > 255:
                        raise AsmError(".byte value %d out of range" % v, line)
                    bs.append(v & 0xFF)
                else:
                    bs.append(v & 0xFF)
                    bs.append((v >> 8) & 0xFF)
        return bs

    def encode(self, mnem, args, pc, strict, line):
        e = OPS.get(mnem)
        if e is None:
            raise AsmError("unknown instruction '%s'" % mnem, line)
        op = e[0]
        kind = e[1]
        ops = split_operands(args)
        want = {"none": 0, "rr": 2, "ri": 2, "rn": 2, "r": 1, "rm": 2, "mr": 2, "i": 1}[kind]
        if len(ops) != want:
            raise AsmError("%s takes %d operands, got %d" % (mnem, want, len(ops)), line)
        rd = 0
        rs = 0
        imm = None
        if kind == "rr":
            rd = self.reg(ops[0], line)
            rs = self.reg(ops[1], line)
        elif kind == "ri":
            rd = self.reg(ops[0], line)
            imm = self.value(ops[1], pc, strict, line)
        elif kind == "rn":
            rd = self.reg(ops[0], line)
            rs = self.value(ops[1], pc, strict, line)
            if rs < 0 or rs > 15:
                raise AsmError("shift count %d out of range" % rs, line)
        elif kind == "r":
            rd = self.reg(ops[0], line)
        elif kind == "rm":
            rd = self.reg(ops[0], line)
            m = self.mem(ops[1], pc, strict, line)
            rs = m[0]
            imm = m[1]
        elif kind == "mr":
            m = self.mem(ops[0], pc, strict, line)
            rs = m[0]
            imm = m[1]
            rd = self.reg(ops[1], line)
        elif kind == "i":
            imm = self.value(ops[0], pc, strict, line)
        bs = [op, (rd << 4) | rs]
        if imm is not None:
            if strict and (imm < -32768 or imm > 0xFFFF):
                raise AsmError("value %d does not fit in 16 bits" % imm, line)
            bs.append(imm & 0xFF)
            bs.append((imm >> 8) & 0xFF)
        return bs

    def item_size(self, mnem, args, pc, line):
        if mnem == ".org" or mnem == ".equ" or mnem == "":
            return 0
        if mnem == ".byte" or mnem == ".word":
            return len(self.data_bytes(mnem, args, pc, False, line))
        if mnem == ".space":
            return self.value(args, pc, True, line)
        if mnem == ".align":
            a = self.value(args, pc, True, line)
            return (a - pc % a) % a
        e = OPS.get(mnem)
        if e is None:
            raise AsmError("unknown instruction '%s'" % mnem, line)
        return size_of(e[1])

    def assemble(self, src):
        lines = self.parse_lines(src)
        self.syms = {}
        self.errors = []
        pc = 0
        for ln in lines:
            try:
                if ln[1] is not None:
                    if ln[1] in self.syms:
                        raise AsmError("label '%s' defined twice" % ln[1], ln[0])
                    self.syms[ln[1]] = pc
                if ln[2] == ".org":
                    pc = self.value(ln[3], pc, True, ln[0])
                elif ln[2] == ".equ":
                    parts = split_operands(ln[3])
                    self.syms[parts[0].strip()] = self.value(parts[1], pc, True, ln[0])
                else:
                    pc += self.item_size(ln[2], ln[3], pc, ln[0])
            except AsmError as e:
                self.errors.append(str(e))
        image = {}
        self.listing = []
        pc = 0
        for ln in lines:
            try:
                bs = []
                if ln[2] == ".org":
                    pc = self.value(ln[3], pc, True, ln[0])
                elif ln[2] == ".equ" or ln[2] == "":
                    pass
                elif ln[2] == ".byte" or ln[2] == ".word":
                    bs = self.data_bytes(ln[2], ln[3], pc, True, ln[0])
                elif ln[2] == ".space":
                    bs = [0] * self.value(ln[3], pc, True, ln[0])
                elif ln[2] == ".align":
                    a = self.value(ln[3], pc, True, ln[0])
                    bs = [0] * ((a - pc % a) % a)
                else:
                    bs = self.encode(ln[2], ln[3], pc, True, ln[0])
                for k in range(len(bs)):
                    image[pc + k] = bs[k]
                if ln[2] != "" or ln[1] is not None:
                    self.listing.append([pc, bs, ln[4].rstrip()])
                pc += len(bs)
            except AsmError as e:
                self.errors.append(str(e))
        if len(self.errors) > 0:
            return None
        return image


# ---------------------------------------------------------------- disassembler

def disasm_one(mem, addr):
    op = mem[addr]
    regs = mem[(addr + 1) & MASK]
    name = NAMES.get(op)
    if name is None:
        return [2, ".byte 0x%02x, 0x%02x" % (op, regs)]
    kind = OPS[name][1]
    rd = regs >> 4
    rs = regs & 15
    size = size_of(kind)
    imm = 0
    if size == 4:
        imm = mem[(addr + 2) & MASK] | (mem[(addr + 3) & MASK] << 8)

    def rn(r):
        return REG_NAMES[r] if r < len(REG_NAMES) else "?%d" % r
    if kind == "none":
        text = name
    elif kind == "rr":
        text = "%s %s, %s" % (name, rn(rd), rn(rs))
    elif kind == "ri":
        text = "%s %s, 0x%04x" % (name, rn(rd), imm)
    elif kind == "rn":
        text = "%s %s, %d" % (name, rn(rd), rs)
    elif kind == "r":
        text = "%s %s" % (name, rn(rd))
    elif kind == "i":
        text = "%s 0x%04x" % (name, imm)
    else:
        if rs == ABS:
            m = "[0x%04x]" % imm
        elif imm == 0:
            m = "[%s]" % rn(rs)
        elif imm & 0x8000:
            m = "[%s-%d]" % (rn(rs), 0x10000 - imm)
        else:
            m = "[%s+%d]" % (rn(rs), imm)
        text = "%s %s, %s" % (name, rn(rd), m) if kind == "rm" else "%s %s, %s" % (name, m, rn(rd))
    return [size, text]


# ---------------------------------------------------------------- CPU

class CpuFault(Exception):
    pass


class Cpu:
    def __init__(self):
        self.mem = [0] * 0x10000
        self.r = [0] * 9
        self.pc = 0
        self.c = 0
        self.z = 0
        self.n = 0
        self.v = 0
        self.halted = False
        self.steps = 0
        self.out = ""
        self.lines = []
        self.writes = 0

    def load(self, image):
        for a in image:
            self.mem[a] = image[a]

    def flags(self):
        return ("C" if self.c else "-") + ("Z" if self.z else "-") + ("N" if self.n else "-") + ("V" if self.v else "-")

    def rd16(self, a):
        return self.mem[a & MASK] | (self.mem[(a + 1) & MASK] << 8)

    def wr8(self, a, v):
        a &= MASK
        if a >= 0xFF00:
            self.mmio(a, v & 0xFF)
            return
        self.mem[a] = v & 0xFF
        self.writes += 1

    def wr16(self, a, v):
        a &= MASK
        if a >= 0xFF00:
            self.mmio(a, v & MASK)
            return
        self.mem[a] = v & 0xFF
        self.mem[(a + 1) & MASK] = (v >> 8) & 0xFF
        self.writes += 2

    def mmio(self, a, v):
        if a == OUT_CHAR:
            if v == 10:
                self.lines.append(self.out)
                self.out = ""
            else:
                self.out += chr(v)
        elif a == OUT_DEC:
            self.out += str(s16(v)) + " "
        elif a == OUT_HEX:
            self.out += "%04x " % v
        elif a == OUT_NL:
            self.lines.append(self.out.rstrip())
            self.out = ""
        else:
            raise CpuFault("write to unmapped port 0x%04X" % a)

    def set_zn(self, v):
        self.z = 1 if v == 0 else 0
        self.n = (v >> 15) & 1

    def add(self, a, b, cin):
        t = a + b + cin
        res = t & MASK
        self.c = 1 if t > MASK else 0
        self.v = 1 if ((a ^ res) & (b ^ res) & 0x8000) else 0
        self.set_zn(res)
        return res

    def sub(self, a, b, bin_):
        t = a - b - bin_
        res = t & MASK
        self.c = 1 if t < 0 else 0
        self.v = 1 if ((a ^ b) & (a ^ res) & 0x8000) else 0
        self.set_zn(res)
        return res

    def logic(self, res):
        res &= MASK
        self.c = 0
        self.v = 0
        self.set_zn(res)
        return res

    def push(self, v):
        self.r[SP] = (self.r[SP] - 2) & MASK
        self.wr16(self.r[SP], v)

    def pop(self):
        v = self.rd16(self.r[SP])
        self.r[SP] = (self.r[SP] + 2) & MASK
        return v

    def cond(self, op):
        if op == 0x1F:
            return True
        if op == 0x20:
            return self.z == 1
        if op == 0x21:
            return self.z == 0
        if op == 0x22:
            return self.c == 1
        if op == 0x23:
            return self.c == 0
        if op == 0x24:
            return self.n == 1
        if op == 0x25:
            return self.n == 0
        if op == 0x26:
            return self.v == 1
        if op == 0x27:
            return self.n != self.v
        if op == 0x28:
            return self.n == self.v
        if op == 0x29:
            return self.z == 0 and self.n == self.v
        if op == 0x2A:
            return self.z == 1 or self.n != self.v
        if op == 0x2B:
            return self.c == 0 and self.z == 0
        return self.c == 1 or self.z == 1

    def step(self):
        m = self.mem
        pc = self.pc
        op = m[pc]
        rb = m[(pc + 1) & MASK]
        rd = rb >> 4
        rs = rb & 15
        name = NAMES.get(op)
        if name is None:
            raise CpuFault("bad opcode 0x%02X at 0x%04X" % (op, pc))
        size = size_of(OPS[name][1])
        imm = 0
        if size == 4:
            imm = m[(pc + 2) & MASK] | (m[(pc + 3) & MASK] << 8)
        self.pc = (pc + size) & MASK
        self.steps += 1
        r = self.r
        if op == 0x00:
            pass
        elif op == 0x01:
            self.halted = True
        elif op == 0x02:
            r[rd] = r[rs]
        elif op == 0x03:
            r[rd] = imm
        elif op == 0x04 or op == 0x06 or op == 0x05 or op == 0x07:
            addr = ((0 if rs == ABS else r[rs]) + imm) & MASK
            if op == 0x04:
                r[rd] = self.rd16(addr)
            elif op == 0x06:
                r[rd] = m[addr]
            elif op == 0x05:
                self.wr16(addr, r[rd])
            else:
                self.wr8(addr, r[rd])
        elif op == 0x08:
            r[rd] = self.add(r[rd], r[rs], 0)
        elif op == 0x09:
            r[rd] = self.add(r[rd], r[rs], self.c)
        elif op == 0x0A:
            r[rd] = self.sub(r[rd], r[rs], 0)
        elif op == 0x0B:
            r[rd] = self.sub(r[rd], r[rs], self.c)
        elif op == 0x0C:
            r[rd] = self.logic(r[rd] & r[rs])
        elif op == 0x0D:
            r[rd] = self.logic(r[rd] | r[rs])
        elif op == 0x0E:
            r[rd] = self.logic(r[rd] ^ r[rs])
        elif op == 0x0F:
            self.sub(r[rd], r[rs], 0)
        elif op == 0x10:
            r[rd] = self.add(r[rd], imm, 0)
        elif op == 0x11:
            r[rd] = self.sub(r[rd], imm, 0)
        elif op == 0x12:
            r[rd] = self.logic(r[rd] & imm)
        elif op == 0x13:
            r[rd] = self.logic(r[rd] | imm)
        elif op == 0x14:
            r[rd] = self.logic(r[rd] ^ imm)
        elif op == 0x15:
            self.sub(r[rd], imm, 0)
        elif op >= 0x16 and op <= 0x1A:
            self.shift(op, rd, rs)
        elif op == 0x1B:
            r[rd] = self.logic(~r[rd])
        elif op == 0x1C:
            r[rd] = self.sub(0, r[rd], 0)
        elif op == 0x1D:
            c = self.c
            r[rd] = self.add(r[rd], 1, 0)
            self.c = c
        elif op == 0x1E:
            c = self.c
            r[rd] = self.sub(r[rd], 1, 0)
            self.c = c
        elif op >= 0x1F and op <= 0x2C:
            if self.cond(op):
                self.pc = imm
        elif op == 0x2D:
            self.push(self.pc)
            self.pc = imm
        elif op == 0x2E:
            self.pc = self.pop()
        elif op == 0x2F:
            self.push(r[rd])
        elif op == 0x30:
            r[rd] = self.pop()
        elif op == 0x31:
            t = r[rd] * r[rs]
            r[rd] = t & MASK
            self.c = 1 if t > MASK else 0
            self.v = self.c
            self.set_zn(r[rd])
        elif op == 0x32 or op == 0x33:
            if r[rs] == 0:
                raise CpuFault("division by zero at 0x%04X" % pc)
            r[rd] = r[rd] // r[rs] if op == 0x32 else r[rd] % r[rs]
            self.set_zn(r[rd])
        elif op == 0x34:
            r[rd] = self.logic(((r[rd] & 0xFF) << 8) | (r[rd] >> 8))
        elif op == 0x35:
            self.pc = r[rd]
        elif op == 0x36:
            self.push(self.pc)
            self.pc = r[rd]
        elif op == 0x37:
            r[rd] = self.logic(r[rd] << (r[rs] & 15))
        elif op == 0x38:
            r[rd] = self.logic(r[rd] >> (r[rs] & 15))

    def shift(self, op, rd, n):
        v = self.r[rd]
        if n == 0:
            self.set_zn(v)
            return
        if op == 0x16:
            self.c = (v >> (16 - n)) & 1
            v = (v << n) & MASK
        elif op == 0x17:
            self.c = (v >> (n - 1)) & 1
            v = v >> n
        elif op == 0x18:
            self.c = (v >> (n - 1)) & 1
            v = (s16(v) >> n) & MASK
        elif op == 0x19:
            v = ((v << n) | (v >> (16 - n))) & MASK
            self.c = v & 1
        else:
            v = ((v >> n) | (v << (16 - n))) & MASK
            self.c = v >> 15
        self.v = 0
        self.set_zn(v)
        self.r[rd] = v

    def trace_line(self):
        regs = " ".join(["%04X" % x for x in self.r[:8]])
        return "%6d pc=%04X %-22s %s sp=%04X %s" % (
            self.steps, self.pc, disasm_one(self.mem, self.pc)[1], regs, self.r[SP], self.flags())

    def run(self, limit, every):
        while not self.halted and self.steps < limit:
            if every > 0 and self.steps % every == 0:
                print("   " + self.trace_line())
            self.step()
        if self.out != "":
            self.lines.append(self.out)
            self.out = ""


# ---------------------------------------------------------------- helpers

def dump(mem, start, count):
    a = start
    while a < start + count:
        row = mem[a:a + 16]
        text = "".join([chr(b) if 32 <= b < 127 else "." for b in row])
        print("   %04x: %-47s |%s|" % (a, hexbytes(row), text))
        a += 16


def show_listing(asm, limit):
    k = 0
    for item in asm.listing:
        if k >= limit:
            print("   ... %d more lines" % (len(asm.listing) - limit))
            break
        bs = item[1]
        shown = hexbytes(bs[:6]) + (" .." if len(bs) > 6 else "")
        print("   %04X  %-20s %s" % (item[0], shown, item[2]))
        k += 1


def disasm_range(mem, start, end):
    a = start
    while a < end:
        d = disasm_one(mem, a)
        nxt = a + d[0]    # zen bug: xs[a:a + d[0]] takes the step from the register of the index 0
        print("   %04x  %-12s %s" % (a, hexbytes(mem[a:nxt]), d[1]))
        a += d[0]


def run_program(title, src, every, limit, extra):
    print("")
    print("=" * 8 + " " + title + " " + "=" * (60 - len(title)))
    asm = Assembler()
    image = asm.assemble(src)
    if image is None:
        for e in asm.errors:
            print("   error: " + e)
        return None
    keys = sorted(image.keys())
    print("   %d bytes at %04x..%04x, %d symbols" % (len(image), keys[0], keys[-1], len(asm.syms)))
    names = sorted(asm.syms.keys())
    print("   symbols: " + " ".join(["%s=%04x" % (k, asm.syms[k] & MASK) for k in names]))
    show_listing(asm, 40)
    cpu = Cpu()
    cpu.load(image)
    cpu.pc = asm.syms.get("start", 0)
    cpu.r[SP] = 0xF000
    try:
        cpu.run(limit, every)
    except CpuFault as e:
        print("   fault: %s" % str(e))
    print("   halted %s after %d steps, %d bytes written, sp=%04X flags %s" % (
        "yes" if cpu.halted else "no", cpu.steps, cpu.writes, cpu.r[SP], cpu.flags()))
    print("   regs " + " ".join(["%s=%04x(%d)" % (REG_NAMES[i], cpu.r[i], s16(cpu.r[i])) for i in range(8)]))
    for ln in cpu.lines:
        print("   out| " + ln)
    if extra is not None:
        extra(cpu, asm)
    return cpu


# ---------------------------------------------------------------- programs

BUBBLE = """
; bubble sort of signed 16-bit words, then print them
        .org 0x0100
COUNT   = 12
start:  movi r0, COUNT - 1        ; outer counter
outer:  movi r1, data             ; pointer
        mov r2, r0                ; inner counter
        movi r7, 0                ; swapped flag
inner:  ld r3, [r1]
        ld r4, [r1+2]
        cmp r3, r4
        jle noswap
        st [r1], r4
        st [r1+2], r3
        movi r7, 1
noswap: addi r1, 2
        dec r2
        jnz inner
        cmpi r7, 0
        jz sorted
        dec r0
        jnz outer
sorted: movi r1, data
        movi r2, COUNT
print:  ld r3, [r1]
        st [OUT_DEC], r3
        addi r1, 2
        dec r2
        jnz print
        st [OUT_NL], r2
        halt
OUT_DEC = 0xFF02
OUT_NL  = 0xFF06
        .align 16
data:   .word 503, -87, 512, 61, 908, -170, 897, 275, 653, 426, -154, 0x7FFF
"""

SIEVE = """
; sieve of Eratosthenes over a byte table, prints the primes below LIMIT
        .equ LIMIT, 200
        .equ OUT, 0xFF00
        .org 0x0200
start:  movi r0, 2
loop_i: mov r1, r0
        mul r1, r0                ; i*i
        cmpi r1, LIMIT
        jge collect
        ldb r2, [r0+table]
        cmpi r2, 0
        jnz next_i
mark:   movi r3, 1
        stb [r1+table], r3
        add r1, r0
        cmpi r1, LIMIT
        jlt mark
next_i: inc r0
        jmp loop_i
collect: movi r0, 2
        movi r5, 0                ; count
        movi r6, 0                ; sum
c_loop: ldb r2, [r0+table]
        cmpi r2, 0
        jnz c_next
        st [OUT+2], r0
        inc r5
        add r6, r0
        mov r4, r5
        andi r4, 15
        jnz c_next
        st [OUT+6], r4
c_next: inc r0
        cmpi r0, LIMIT
        jlt c_loop
        st [OUT+6], r0
        st [OUT+2], r5
        st [OUT+2], r6
        halt
table:  .space LIMIT
"""

FIB = """
; 32-bit fibonacci with add/adc, printed as hi:lo hex
        .org 0x0300
start:  movi r0, 0                ; a lo
        movi r1, 0                ; a hi
        movi r2, 1                ; b lo
        movi r3, 0                ; b hi
        movi r6, 0                ; n
again:  st [0xFF02], r6
        st [0xFF04], r1
        st [0xFF04], r0
        st [0xFF06], r6
        mov r4, r0
        mov r5, r1
        add r4, r2
        adc r5, r3                ; c = a + b
        mov r0, r2
        mov r1, r3
        mov r2, r4
        mov r3, r5
        inc r6
        cmpi r6, 40
        jnz again
        halt
"""

REVERSE = """
; strlen as a subroutine, reverse strings in place with push/pop, print before and after
        .org 0x0400
start:  movi r0, s1
        call show_rev
        movi r0, s2
        call show_rev
        movi r0, s3
        call show_rev
        halt
show_rev: push r0
        call puts
        pop r0
        push r0
        call reverse
        pop r0
        call puts
        ret
puts:   ldb r1, [r0]
        cmpi r1, 0
        jz puts_end
        stb [0xFF00], r1
        inc r0
        jmp puts
puts_end: movi r1, 10
        stb [0xFF00], r1
        ret
strlen: mov r2, r0
        movi r1, 0
sl_loop: ldb r3, [r2]
        cmpi r3, 0
        jz sl_end
        inc r1
        inc r2
        jmp sl_loop
sl_end: ret
reverse: call strlen              ; r1 = len
        cmpi r1, 2
        jlt rv_end
        mov r2, r0
        add r2, r1
        dec r2                    ; r2 = last
rv_loop: ldb r3, [r0]
        ldb r4, [r2]
        stb [r0], r4
        stb [r2], r3
        inc r0
        dec r2
        cmp r0, r2
        jlt rv_loop
rv_end: ret
s1:     .byte "Hello, world!", 0
s2:     .byte "A man, a plan, a canal: Panama", 0
s3:     .byte "zenpy 16-bit cpu", 0
"""

MULTIPLY = """
; 16x16 -> 32 multiply with shifts and adds, checked against mul for the low word
        .org 0x0500
start:  movi r7, pairs
m_next: ld r0, [r7]
        ld r1, [r7+2]
        mov r4, r0
        or r4, r1
        jz done
        push r7
        call mul32                ; r3:r2 = r0 * r1
        pop r7
        ld r0, [r7]
        ld r1, [r7+2]
        st [0xFF04], r0
        st [0xFF04], r1
        st [0xFF04], r3
        st [0xFF04], r2
        mul r0, r1
        cmp r0, r2
        jnz bad
        movi r4, 'k'
        stb [0xFF00], r4
        jmp m_out
bad:    movi r4, '!'
        stb [0xFF00], r4
m_out:  st [0xFF06], r4
        addi r7, 4
        jmp m_next
done:   halt
mul32:  movi r2, 0                ; result lo
        movi r3, 0                ; result hi
        movi r4, 0                ; multiplicand hi
        mov r5, r0                ; multiplicand lo
        movi r6, 16
mloop:  shr r1, 1
        jnc mskip
        add r2, r5
        adc r3, r4
mskip:  shl r5, 1
        jnc mno
        shl r4, 1
        ori r4, 1
        jmp mcont
mno:    shl r4, 1
mcont:  dec r6
        jnz mloop
        ret
pairs:  .word 3, 7, 255, 255, 1000, 1000, 0x1234, 0x5678, 65535, 2, 40000, 3, 0x8000, 0x8000
        .word 12345, 54321, 7 * 9 + 1, (1 << 12) - 1, 0x00FF & ~0x0F, 0b1010_1010, 0xFFFF, 0xFFFF, -1, 7
        .word 0, 0
"""

CHECKSUM = """
; CRC-16/CCITT (poly 0x1021, init 0xFFFF) and Fletcher-16 over a message
        .equ POLY, 0x1021
        .org 0x0600
start:  movi r0, msg
        movi r1, msg_end - msg
        call crc16
        st [0xFF04], r2
        movi r0, msg
        movi r1, msg_end - msg
        call fletcher
        st [0xFF04], r2
        st [0xFF06], r0
        halt
crc16:  movi r2, 0xFFFF
c_byte: cmpi r1, 0
        jz c_done
        ldb r3, [r0]
        shl r3, 8
        xor r2, r3
        movi r4, 8
c_bit:  shl r2, 1
        jnc c_nox
        xori r2, POLY
c_nox:  dec r4
        jnz c_bit
        inc r0
        dec r1
        jmp c_byte
c_done: ret
fletcher: movi r2, 0              ; sum1
        movi r3, 0                ; sum2
        movi r5, 255
f_loop: cmpi r1, 0
        jz f_done
        ldb r4, [r0]
        add r2, r4
        modu r2, r5
        add r3, r2
        modu r3, r5
        inc r0
        dec r1
        jmp f_loop
f_done: shl r3, 8
        or r2, r3
        ret
msg:    .byte "The quick brown fox jumps over the lazy dog", 10, "0123456789"
msg_end: .byte 0
"""

GCD = """
; recursive gcd and a signed division by repeated subtraction, with sar/rol/ror/swap
        .org 0x0700
start:  movi r0, 1071
        movi r1, 462
        call gcd
        st [0xFF02], r0
        movi r0, 0x8000 - 2
        movi r1, 0x7000
        call gcd
        st [0xFF02], r0
        movi r0, -1234
        sar r0, 3
        st [0xFF02], r0
        movi r0, 0x8421
        rol r0, 4
        st [0xFF04], r0
        ror r0, 8
        st [0xFF04], r0
        swap r0
        st [0xFF04], r0
        movi r0, -100
        movi r1, 7
        call sdiv
        st [0xFF02], r2
        st [0xFF02], r0
        movi r2, handler
        callr r2
        st [0xFF06], r0
        halt
gcd:    cmpi r1, 0
        jz g_done
        mov r2, r0
        modu r2, r1
        mov r0, r1
        mov r1, r2
        call gcd
g_done: ret
sdiv:   movi r2, 0                ; quotient, r0 = remainder, sign in r3
        movi r3, 0
        cmpi r0, 0
        jge sd_pos
        neg r0
        movi r3, 1
sd_pos: cmp r0, r1
        jlt sd_end
        sub r0, r1
        inc r2
        jmp sd_pos
sd_end: cmpi r3, 0
        jz sd_ret
        neg r2
        neg r0
sd_ret: ret
handler: movi r0, 'X'
        stb [0xFF00], r0
        ret
"""

LIFE = """
; Conway's life on a 16x16 torus, seeded by a 16-bit LCG
        .equ N, 16
        .equ GENS, 6
        .org 0x0800
start:  movi r0, 0x1234           ; seed
        movi r1, 0
seed:   movi r2, 25173
        mul r0, r2
        addi r0, 13849
        mov r3, r0
        shr r3, 13                ; top 3 bits
        movi r4, 0
        cmpi r3, 3
        jge s_dead
        movi r4, 1
s_dead: stb [r1+grid], r4
        inc r1
        cmpi r1, N*N
        jlt seed
        movi r7, 0                ; generation
gen:    call show
        call step
        inc r7
        cmpi r7, GENS
        jlt gen
        call show
        halt
show:   movi r1, 0
sh_l:   ldb r2, [r1+grid]
        movi r3, '.'
        cmpi r2, 0
        jz sh_c
        movi r3, '#'
sh_c:   stb [0xFF00], r3
        inc r1
        mov r2, r1
        andi r2, N-1
        jnz sh_n
        movi r3, 10
        stb [0xFF00], r3
sh_n:   cmpi r1, N*N
        jlt sh_l
        ret
step:   movi r1, 0                ; cell index
st_l:   movi r6, 0                ; neighbour count
        movi r5, offs
nb_l:   ld r2, [r5]               ; dr
        cmpi r2, 0x7FFF           ; end marker
        jz nb_done
        ld r3, [r5+2]             ; dc
        mov r4, r1
        shr r4, 4                 ; row
        add r4, r2
        andi r4, N-1
        shl r4, 4
        mov r2, r1
        andi r2, N-1              ; col
        add r2, r3
        andi r2, N-1
        or r4, r2
        ldb r3, [r4+grid]
        add r6, r3
        addi r5, 4
        jmp nb_l
nb_done: ldb r2, [r1+grid]
        movi r3, 0
        cmpi r6, 3
        jnz nb_two
        movi r3, 1
        jmp nb_set
nb_two: cmpi r6, 2
        jnz nb_set
        mov r3, r2
nb_set: stb [r1+next], r3
        inc r1
        cmpi r1, N*N
        jlt st_l
        movi r1, 0                ; copy back
cp_l:   ld r2, [r1+next]
        st [r1+grid], r2
        addi r1, 2
        cmpi r1, N*N
        jlt cp_l
        ret
offs:   .word -1, -1, -1, 0, -1, 1, 0, -1, 0, 1, 1, -1, 1, 0, 1, 1, 0x7FFF
grid:   .space N*N
next:   .space N*N
"""

BROKEN = """
        .org 0x0100
start:  movi r0, undefined_thing
        mov r9, r1
        addi r1, 1 +
        frob r1
        shl r1, 20
        ld r1, r2
dup:    nop
dup:    nop
        movi r2, 70000
        .byte 300
        jmp (start
"""


# ---------------------------------------------------------------- host checks

def host_crc16(text):
    crc = 0xFFFF
    for ch in text:
        crc ^= ord(ch) << 8
        for k in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def host_fletcher(text):
    a = 0
    b = 0
    for ch in text:
        a = (a + ord(ch)) % 255
        b = (b + a) % 255
    return (b << 8) | a


def check_bubble(cpu, asm):
    base = asm.syms["data"]
    vals = [s16(cpu.rd16(base + 2 * i)) for i in range(12)]
    print("   sorted in memory: %s, ok %s" % (vals, vals == sorted(vals)))
    dump(cpu.mem, base, 32)


def check_sieve(cpu, asm):
    primes = []
    for i in range(2, 200):
        ok = True
        for d in range(2, i):
            if d * d > i:
                break
            if i % d == 0:
                ok = False
                break
        if ok:
            primes.append(i)
    print("   host: %d primes, sum %d" % (len(primes), sum(primes)))
    dump(cpu.mem, asm.syms["table"], 64)


def check_fib(cpu, asm):
    a = 0
    b = 1
    for i in range(39):
        c = (a + b) & 0xFFFFFFFF
        a = b
        b = c
    print("   host fib(39) = %d = %08x, hi %04x lo %04x" % (a, a, a >> 16, a & 0xFFFF))


def check_reverse(cpu, asm):
    dump(cpu.mem, asm.syms["s1"], 64)


def check_multiply(cpu, asm):
    base = asm.syms["pairs"]
    k = 0
    while True:
        x = cpu.rd16(base + 4 * k)
        y = cpu.rd16(base + 4 * k + 2)
        if x == 0 and y == 0:
            break
        p = x * y
        print("   host %5d * %5d = %10d = %08X hi %04x lo %04x s16 lo %d" % (x, y, p, p, p >> 16, p & 0xFFFF, s16(p & 0xFFFF)))
        k += 1


def check_checksum(cpu, asm):
    text = "The quick brown fox jumps over the lazy dog\n0123456789"
    print("   host crc16 %04x fletcher16 %04x" % (host_crc16(text), host_fletcher(text)))
    dump(cpu.mem, asm.syms["msg"], 56)


def check_gcd(cpu, asm):
    print("   host gcd %d %d, -1234 >> 3 = %d, -100 / 7 truncated = %d rem %d" % (
        gcd_host(1071, 462), gcd_host(0x8000 - 2, 0x7000), -1234 >> 3, -(100 // 7), -(100 % 7)))
    v = 0x8421
    v = ((v << 4) | (v >> 12)) & 0xFFFF
    w = ((v >> 8) | (v << 8)) & 0xFFFF
    print("   host rol %04x ror %04x swap %04x" % (v, w, ((w & 0xFF) << 8) | (w >> 8)))
    print("   stack after return: %04x %04x" % (cpu.rd16(0xEFFE), cpu.rd16(0xEFFC)))


def check_life(cpu, asm):
    x = 0x1234
    g = []
    for i in range(256):
        x = (x * 25173 + 13849) & 0xFFFF
        g.append(1 if (x >> 13) < 3 else 0)
    for gen in range(6):
        nxt = []
        for i in range(256):
            r = i >> 4
            c = i & 15
            n = 0
            for dr in [-1, 0, 1]:
                for dc in [-1, 0, 1]:
                    if dr != 0 or dc != 0:
                        n += g[(((r + dr) & 15) << 4) | ((c + dc) & 15)]
            nxt.append(1 if n == 3 or (n == 2 and g[i]) else 0)
        g = nxt
    mem = [cpu.mem[asm.syms["grid"] + i] for i in range(256)]
    alive = sum(g)
    print("   host grid after 6 generations: %d alive, same as cpu %s" % (alive, g == mem))
    rows = []
    for r in range(16):
        bits = 0
        for c in range(16):
            bits = (bits << 1) | g[r * 16 + c]
        rows.append(bits)
    print("   rows " + " ".join(["%04x" % b for b in rows]))
    print("   cols " + " ".join(["%x" % sum([(rows[r] >> (15 - c)) & 1 for r in range(16)]) for c in range(16)]))


def host_arith():
    print("")
    print("=" * 8 + " host integer arithmetic " + "=" * 36)
    vals = [0, 1, -1, 7, -7, 255, -256, 0x7FFF, -0x8000, 65535, 123456789, -987654321]
    if SMALL:
        vals = vals[:6]
    ds = [1, -1, 2, -3, 7, 16, -16, 255]
    for a in vals:
        row = []
        for d in ds:
            q = divmod(a, d)
            row.append("%d,%d,%d,%d" % (a // d, a % d, q[0], q[1]))
        print("   %d: %s" % (a, " ".join(row)))
        print("     %s %s %s %d %d %d %d %d %d %d" % (hex(a), oct(a), bin(a), a >> 3, a << 3, a & -16, a | -256,
                                                    a ^ -1, ~a, -a & 0xFFFF))
        m = a & 0xFFFFFFFF
        print("     %x %X %o %08x %+d %+5d %-6d| %06d %e %g %r %s %5.1f %c" % (
            m, a & 0xFFFF, a & 0o777, m, a, a, a, a, a, a, [a], str(a), a / 3.0, 65 + (a & 15)))
        print("     {:#06x} {:>+8} {:<8b}| {:^10,} {:_x} {:08.3f} {:x} {:#o} {:#b}".format(
            a & 0xFFFF, a, a & 255, a, a & 0xFFFFFF, a / 7, a, a, a))
        print("     %d %d %d %d %d %s %d %d" % (int(str(a)), int(hex(a), 16), int(bin(a), 2), int(oct(a), 8),
                                               round(a / 3), round(a / 3, 2), abs(a), a * a))
        print("     s16 %d u16 %d sign-extend 8 %d bswap %04x parity %d popcount %d" % (
            s16(a & MASK), a & MASK, ((a & 0xFF) ^ 0x80) - 0x80, ((a & 0xFF) << 8) | ((a >> 8) & 0xFF),
            bin(a & MASK).count("1") & 1, bin(a & 0xFFFFFFFF).count("1")))
    print("   %d %d %d %d %d %d" % (int("ff", 16), int("0xff", 16), int("0b101", 0), int("0o17", 0), int("777", 8),
                                    int("z", 36)))
    print("   " + " ".join([format(255, "08b"), format(-5, "b"), format(255, "#x"), format(-255, "#x"),
                            format(10, "o"), format(-255, "x"), format(-8, "#o")]))
    print("   %d %d %d %d %d %d %d %d %d" % (1 << 62, (1 << 62) >> 61, -(1 << 62) >> 61, -1 >> 100, 5 >> 100,
                                            (-5) % 3, 5 % -3, -5 // 3, 5 // -3))


def gcd_host(a, b):
    while b:
        t = a % b
        a = b
        b = t
    return a


def flag_table():
    print("")
    print("=" * 8 + " flags " + "=" * 54)
    vals = [0, 1, 2, 0x7F, 0x80, 0xFF, 0x100, 0x7FFE, 0x7FFF, 0x8000, 0x8001, 0xFFFE, 0xFFFF]
    if SMALL:
        vals = [0, 1, 0x7FFF, 0x8000, 0xFFFF]
    cpu = Cpu()
    for a in vals:
        row = []
        for b in vals:
            r1 = cpu.add(a, b, 0)
            f1 = cpu.flags()
            r2 = cpu.sub(a, b, 0)
            f2 = cpu.flags()
            row.append("%04x%s/%04x%s" % (r1, f1, r2, f2))
        print("   %04x: %s" % (a, " ".join(row[:5])))
        if len(row) > 5:
            print("         %s" % " ".join(row[5:9]))
            print("         %s" % " ".join(row[9:]))
    for a in [0x0001, 0x8000, 0x8001, 0xC003, 0xFFFF]:
        out = []
        for op in [0x16, 0x17, 0x18, 0x19, 0x1A]:
            for n in [1, 4, 15]:
                cpu.r[0] = a
                cpu.shift(op, 0, n)
                out.append("%04x%d" % (cpu.r[0], cpu.c))
        print("   shifts %04x: %s" % (a, " ".join(out)))
    for a in [0, 1, 0x7FFF, 0x8000, 0xFFFF, 0x1234]:
        print("   %04x signed %6d  neg %04x  not %04x  >>1 signed %6d  two's %s" % (
            a, s16(a), (-a) & MASK, (~a) & MASK, s16(a) >> 1, format(a, "016b")))


def broken_program():
    print("")
    print("=" * 8 + " errors " + "=" * 53)
    asm = Assembler()
    image = asm.assemble(BROKEN)
    print("   image %s, %d errors" % ("none" if image is None else "made", len(asm.errors)))
    for e in asm.errors:
        print("   " + e)
    for text in ["1 + 2 * 3", "(1 + 2) * 3", "1 << 4 | 3", "~0 & 0xFFFF", "-7 / 2", "-7 % 3", "0x10 ^ 0b11",
                 "'A' + 1", "100 >> 2 << 1", "2 * -3 + 10 % 4"]:
        print("   expr %-18s = %d" % (text, asm.value(text, 0x1234, True, 0)))
    for bad in ["1 +", "(2", "3 $ 4", "0xZZ", "12ab", "0b102", "x / 0", "4 / (2 - 2)", "'a", "~"]:
        try:
            v = asm.value(bad, 0, True, 99)
            print("   expr %-6s = %d" % (bad, v))
        except AsmError as e:
            print("   expr %-6s -> %s (msg %s, line %d)" % (bad, str(e), e.msg, e.line))
    cpu = Cpu()
    cpu.mem[0] = 0xEE
    try:
        cpu.step()
    except CpuFault as e:
        print("   fault: %s" % str(e))
    try:
        cpu.wr16(0xFF10, 1)
    except CpuFault as e:
        print("   fault: %s" % str(e))


def main():
    every = 400 if SMALL else 97
    progs = [
        ["bubble sort", BUBBLE, check_bubble, every],
        ["sieve", SIEVE, check_sieve, every * 4],
        ["fibonacci", FIB, check_fib, every],
        ["string reversal", REVERSE, check_reverse, every],
        ["multiply", MULTIPLY, check_multiply, every],
        ["checksum", CHECKSUM, check_checksum, every * 2],
        ["gcd and shifts", GCD, check_gcd, 7],
        ["life", LIFE, check_life, 20000 if SMALL else 5000],
    ]
    total = 0
    for p in progs:
        cpu = run_program(p[0], p[1], p[3], 1000000, p[2])
        if cpu is not None:
            total += cpu.steps
    print("")
    print("=" * 8 + " disassembly " + "=" * 48)
    asm = Assembler()
    image = asm.assemble(MULTIPLY)
    cpu = Cpu()
    cpu.load(image)
    disasm_range(cpu.mem, 0x0500, asm.syms["pairs"])
    asm = Assembler()
    image = asm.assemble(GCD)
    cpu = Cpu()
    cpu.load(image)
    disasm_range(cpu.mem, 0x0700, 0x0760)
    flag_table()
    host_arith()
    broken_program()
    print("")
    print("total steps %d" % total)


main()
