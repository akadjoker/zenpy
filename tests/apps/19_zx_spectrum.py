# ZX Spectrum-style machine: Z80 CPU + ULA screen + 128K paging + AY registers.
# Own program and own 3x5 font (no ROM). The assembler is the inverse of a
# generated disassembler: every Z80 instruction text (main, CB, ED, DD/FD,
# DDCB/FDCB) is produced from the x/y/z decode tables and source lines are
# matched against those templates.

R8 = ["b", "c", "d", "e", "h", "l", "(hl)", "a"]
RP = ["bc", "de", "hl", "sp"]
RP2 = ["bc", "de", "hl", "af"]
CC = ["nz", "z", "nc", "c", "po", "pe", "p", "m"]
ALU = ["add a,", "adc a,", "sub ", "sbc a,", "and ", "xor ", "or ", "cp "]
ROT = ["rlc", "rrc", "rl", "rr", "sla", "sra", "sll", "srl"]
IMS = ["0", "0", "1", "2", "0", "0", "1", "2"]
BLI = [["ldi", "cpi", "ini", "outi"], ["ldd", "cpd", "ind", "outd"],
       ["ldir", "cpir", "inir", "otir"], ["lddr", "cpdr", "indr", "otdr"]]

def main_text(op):
    x = op >> 6
    y = (op >> 3) & 7
    z = op & 7
    p = y >> 1
    q = y & 1
    if x == 0:
        if z == 0:
            # zen: multi-line list + [i] inside a block fails to compile (bug 14)
            forms = [["nop"], ["ex af,af'"], ["djnz E", "E"], ["jr E", "E"],
                     ["jr " + CC[y - 4] + ",E", "E"] if y >= 4 else None]
            return forms[min(y, 4)]
        if z == 1:
            return ["ld " + RP[p] + ",NN", "NL", "NH"] if q == 0 else ["add hl," + RP[p]]
        if z == 2:
            if q == 0:
                return [["ld (bc),a"], ["ld (de),a"], ["ld (NN),hl", "NL", "NH"], ["ld (NN),a", "NL", "NH"]][p]
            return [["ld a,(bc)"], ["ld a,(de)"], ["ld hl,(NN)", "NL", "NH"], ["ld a,(NN)", "NL", "NH"]][p]
        if z == 3:
            return [("inc " if q == 0 else "dec ") + RP[p]]
        if z == 4:
            return ["inc " + R8[y]]
        if z == 5:
            return ["dec " + R8[y]]
        if z == 6:
            return ["ld " + R8[y] + ",N", "N"]
        return [["rlca", "rrca", "rla", "rra", "daa", "cpl", "scf", "ccf"][y]]
    if x == 1:
        if y == 6 and z == 6:
            return ["halt"]
        return ["ld " + R8[y] + "," + R8[z]]
    if x == 2:
        return [ALU[y] + R8[z]]
    if z == 0:
        return ["ret " + CC[y]]
    if z == 1:
        if q == 0:
            return ["pop " + RP2[p]]
        return [["ret"], ["exx"], ["jp (hl)"], ["ld sp,hl"]][p]
    if z == 2:
        return ["jp " + CC[y] + ",NN", "NL", "NH"]
    if z == 3:
        forms = [["jp NN", "NL", "NH"], None, ["out (N),a", "N"], ["in a,(N)", "N"],
                 ["ex (sp),hl"], ["ex de,hl"], ["di"], ["ei"]]   # bug 14 workaround
        return forms[y]
    if z == 4:
        return ["call " + CC[y] + ",NN", "NL", "NH"]
    if z == 5:
        if q == 0:
            return ["push " + RP2[p]]
        return [["call NN", "NL", "NH"], None, None, None][p]
    if z == 6:
        return [ALU[y] + "N", "N"]
    return ["rst " + str(y * 8)]

def cb_text(op):
    x = op >> 6
    y = (op >> 3) & 7
    z = op & 7
    if x == 0:
        return ROT[y] + " " + R8[z]
    return ["", "bit ", "res ", "set "][x] + str(y) + "," + R8[z]

def ed_text(op):
    x = op >> 6
    y = (op >> 3) & 7
    z = op & 7
    p = y >> 1
    q = y & 1
    if x == 1:
        if z == 0:
            return None if y == 6 else ["in " + R8[y] + ",(c)"]
        if z == 1:
            return None if y == 6 else ["out (c)," + R8[y]]
        if z == 2:
            return [("sbc hl," if q == 0 else "adc hl,") + RP[p]]
        if z == 3:
            if q == 0:
                return ["ld (NN)," + RP[p], "NL", "NH"]
            return ["ld " + RP[p] + ",(NN)", "NL", "NH"]
        if z == 4:
            return ["neg"] if y == 0 else None
        if z == 5:
            return ["reti"] if y == 1 else (["retn"] if y == 0 else None)
        if z == 6:
            return ["im " + IMS[y]] if y in (0, 2, 3) else None
        return [["ld i,a"], ["ld r,a"], ["ld a,i"], ["ld a,r"], ["rrd"], ["rld"], None, None][y]
    if x == 2 and z <= 3 and y >= 4:
        return [BLI[y - 4][z]]
    return None

def split_ops(text):
    sp = text.find(" ")
    if sp < 0:
        return [text, []]
    return [text[:sp], text[sp + 1:].split(",")]

def index_variant(text, reg):
    mn_ops = split_ops(text)
    mn = mn_ops[0]
    ops = mn_ops[1]
    if text == "ex de,hl" or text == "halt":
        return None
    uses_mem = "(hl)" in ops
    changed = False
    out = []
    for o in ops:
        if o == "(hl)":
            out.append("(" + reg + "+D)")
            changed = True
        elif o == "hl":
            out.append(reg)
            changed = True
        elif (o == "h" or o == "l") and not uses_mem:
            out.append(reg + o)
            changed = True
        else:
            out.append(o)
    if not changed:
        return None
    t = mn + " " + ",".join(out)
    if t == "jp (" + reg + "+D)":
        return [t.replace("+D", ""), False]
    return [t, uses_mem]

TEMPLATES = {}

def add_template(text, layout):
    mn = split_ops(text)[0]
    TEMPLATES.setdefault(mn, []).append([text, layout])

for op in range(256):
    if op in (0xCB, 0xDD, 0xED, 0xFD):
        continue
    mt = main_text(op)
    if mt is None:
        continue
    add_template(mt[0], [op] + mt[1:])
    for pre, reg in ((0xDD, "ix"), (0xFD, "iy")):
        iv = index_variant(mt[0], reg)
        if iv is not None:
            if iv[1]:
                add_template(iv[0], [pre, op, "D"] + mt[1:])
            else:
                add_template(iv[0], [pre, op] + mt[1:])
    add_template(cb_text(op), [0xCB, op])
    et = ed_text(op)
    if et is not None:
        add_template(et[0], [0xED, op] + et[1:])
    if (op & 7) == 6:
        for pre, reg in ((0xDD, "ix"), (0xFD, "iy")):
            add_template(cb_text(op).replace("(hl)", "(" + reg + "+D)"), [pre, 0xCB, "D", op])

REGS = set(["a", "b", "c", "d", "e", "h", "l", "af", "bc", "de", "hl", "sp", "ix", "iy",
            "ixh", "ixl", "iyh", "iyl", "i", "r", "af'", "(c)", "(bc)", "(de)", "(hl)", "(sp)",
            "(ix)", "(iy)"] + CC)

def evaluate(expr, labels):
    e = expr.strip()
    total = 0
    sign = 1
    term = ""
    for ch in e + "+":
        if ch == "+" or ch == "-":
            if term:
                t = term.strip()
                if t.startswith("$"):
                    v = int(t[1:], 16)
                elif t.startswith("%"):
                    v = int(t[1:], 2)
                elif t[0].isdigit():
                    v = int(t)
                else:
                    v = labels.get(t, 0)
                total += sign * v
                term = ""
            sign = 1 if ch == "+" else -1
        else:
            term += ch
    return total

def match_ops(tops, sops, labels):   # zen: `match` is a hard keyword (gap 16)
    caps = {}
    for k in range(len(tops)):
        t = tops[k]
        s = sops[k]
        if t == s:
            continue
        if t in ("N", "NN", "E"):
            if s in REGS or s.startswith("("):
                return None
            caps[t] = evaluate(s, labels)
        elif t in ("(N)", "(NN)"):
            if s in REGS or not (s.startswith("(") and s.endswith(")")):
                return None
            if s.startswith("(ix") or s.startswith("(iy"):
                return None      # indexed operand, not an absolute address
            caps[t[1:-1]] = evaluate(s[1:-1], labels)
        elif t.endswith("+D)"):
            reg = t[1:3]
            if not (s.startswith("(" + reg) and s.endswith(")")) or s[3:4].isalpha():
                return None
            inner = s[3:-1]
            caps["D"] = evaluate("0" + inner, labels) if inner else 0
        else:
            return None
    return caps

def assemble(src, origin):
    lines = []
    for raw in src.split("\n"):
        t = raw.split(";")[0].strip()
        if t:
            lines.append(t)
    labels = {}
    out = {}
    for final in (False, True):
        pc = origin
        out = {}
        for t in lines:
            if t.endswith(":"):
                labels[t[:-1]] = pc
                continue
            low = t.lower()
            if low.startswith("org "):
                pc = evaluate(t[4:], labels)
                continue
            if low.startswith("db "):
                for b in t[3:].split(","):
                    out[pc] = evaluate(b, labels) & 0xFF
                    pc += 1
                continue
            if low.startswith("dw "):
                for b in t[3:].split(","):
                    v = evaluate(b, labels)
                    out[pc] = v & 0xFF
                    out[pc + 1] = (v >> 8) & 0xFF
                    pc += 2
                continue
            if low.startswith("ds "):
                pc += evaluate(t[3:], labels)
                continue
            mo = split_ops(" ".join(low.split()))
            mn = mo[0]
            sops = [o.strip() for o in mo[1]]
            if mn in ("ex",) and sops == ["af", "af'"]:
                sops = ["af", "af'"]
            best = None
            for cand in TEMPLATES.get(mn, []):
                tops = split_ops(cand[0])[1]
                if len(tops) != len(sops):
                    continue
                caps = match_ops(tops, sops, labels)
                if caps is None:
                    continue
                score = sum([1 for o in tops if "N" in o or "D" in o or o == "E"])
                if best is None or score < best[0]:
                    best = [score, cand[1], caps]
            assert best is not None, "cannot assemble: " + t
            layout = best[1]
            caps = best[2]
            size = len(layout)
            for k in range(size):
                item = layout[k]
                if item == "NL":
                    v = caps.get("NN", 0) & 0xFF
                elif item == "NH":
                    v = (caps.get("NN", 0) >> 8) & 0xFF
                elif item == "N":
                    v = caps.get("N", 0) & 0xFF
                elif item == "D":
                    v = caps.get("D", 0) & 0xFF
                elif item == "E":
                    dist = caps.get("E", 0) - (pc + size)
                    if final:
                        assert -128 <= dist <= 127, "jr out of range: " + t
                    v = dist & 0xFF
                else:
                    v = item
                out[pc + k] = v
            pc += size
    return out, labels

# ------------------------------------------------------------------ CPU
FS = 0x80
FZ = 0x40
FY = 0x20
FH = 0x10
FX = 0x08
FP = 0x04
FN = 0x02
FC = 0x01

PARITY = [0] * 256
for _v in range(256):
    _b = 0
    for _k in range(8):
        _b ^= (_v >> _k) & 1
    PARITY[_v] = FP if _b == 0 else 0

def sz53p(v):
    return (v & (FS | FY | FX)) | (FZ if v == 0 else 0) | PARITY[v]

class Machine:
    def __init__(self, model128):
        self.model128 = model128
        self.banks = [[0] * 16384 for _ in range(8 if model128 else 3)]
        self.rom = [0] * 16384
        self.page = 0          # bank at $C000 (128K)
        self.screen_bank = 5 if model128 else 0
        self.paging_locked = False
        self.border = 0
        self.border_log = []
        self.ay_reg = 0
        self.ay = [0] * 16
        self.ay_writes = 0
        self.a = self.f = self.b = self.c = self.d = self.e = self.h = self.l = 0
        self.a_ = self.f_ = self.b_ = self.c_ = self.d_ = self.e_ = self.h_ = self.l_ = 0
        self.ix = self.iy = 0
        self.sp = 0xFFFF
        self.pc = 0
        self.i = 0
        self.r = 0
        self.iff1 = 0
        self.iff2 = 0
        self.im = 0
        self.halted = False
        self.steps = 0
        self.ints = 0
        self.ei_delay = False

    # memory map: 48K = ROM | bank0 ($4000) | bank1 ($8000) | bank2 ($C000)
    #            128K = ROM | bank5 | bank2 | bank[page]
    def slot(self, addr):
        s = addr >> 14
        if not self.model128:
            return self.banks[s - 1]
        if s == 1:
            return self.banks[5]
        if s == 2:
            return self.banks[2]
        return self.banks[self.page]

    def rd(self, addr):
        addr &= 0xFFFF
        if addr < 0x4000:
            return self.rom[addr]
        return self.slot(addr)[addr & 0x3FFF]

    def wr(self, addr, v):
        addr &= 0xFFFF
        if addr < 0x4000:
            return
        self.slot(addr)[addr & 0x3FFF] = v & 0xFF

    def rd16(self, addr):
        return self.rd(addr) | (self.rd(addr + 1) << 8)

    def wr16(self, addr, v):
        self.wr(addr, v & 0xFF)
        self.wr(addr + 1, (v >> 8) & 0xFF)

    def out(self, port, v):
        if (port & 1) == 0:
            self.border = v & 7
            self.border_log.append(self.border)
        if self.model128 and (port & 0x8002) == 0 and not self.paging_locked:
            self.page = v & 7
            self.screen_bank = 7 if v & 8 else 5
            self.paging_locked = (v & 0x20) != 0
        if self.model128 and (port & 0xC002) == 0xC000:
            self.ay_reg = v & 15
        elif self.model128 and (port & 0xC002) == 0x8000:
            self.ay[self.ay_reg] = v
            self.ay_writes += 1

    def inp(self, port):
        if self.model128 and (port & 0xC002) == 0xC000:
            return self.ay[self.ay_reg]
        return 0xFF

    def fetch(self):
        v = self.rd(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        self.r = (self.r & 0x80) | ((self.r + 1) & 0x7F)
        return v

    def fetch16(self):
        lo = self.fetch()
        return lo | (self.fetch() << 8)

    def push(self, v):
        self.sp = (self.sp - 2) & 0xFFFF
        self.wr16(self.sp, v)

    def pop(self):
        v = self.rd16(self.sp)
        self.sp = (self.sp + 2) & 0xFFFF
        return v

    # register pairs
    def get_rp(self, p, idx):
        if p == 0:
            return (self.b << 8) | self.c
        if p == 1:
            return (self.d << 8) | self.e
        if p == 2:
            if idx == 1:
                return self.ix
            if idx == 2:
                return self.iy
            return (self.h << 8) | self.l
        return self.sp

    def set_rp(self, p, v, idx):
        v &= 0xFFFF
        if p == 0:
            self.b = v >> 8
            self.c = v & 0xFF
        elif p == 1:
            self.d = v >> 8
            self.e = v & 0xFF
        elif p == 2:
            if idx == 1:
                self.ix = v
            elif idx == 2:
                self.iy = v
            else:
                self.h = v >> 8
                self.l = v & 0xFF
        else:
            self.sp = v

    def get_rp2(self, p, idx):
        if p == 3:
            return (self.a << 8) | self.f
        return self.get_rp(p, idx)

    def set_rp2(self, p, v, idx):
        if p == 3:
            self.a = (v >> 8) & 0xFF
            self.f = v & 0xFF
        else:
            self.set_rp(p, v, idx)

    # 8-bit registers; r=6 is memory at addr (precomputed by caller)
    def get_r(self, r, idx, addr):
        if r == 0:
            return self.b
        if r == 1:
            return self.c
        if r == 2:
            return self.d
        if r == 3:
            return self.e
        if r == 4:
            if idx == 1:
                return self.ix >> 8
            if idx == 2:
                return self.iy >> 8
            return self.h
        if r == 5:
            if idx == 1:
                return self.ix & 0xFF
            if idx == 2:
                return self.iy & 0xFF
            return self.l
        if r == 6:
            return self.rd(addr)
        return self.a

    def set_r(self, r, v, idx, addr):
        v &= 0xFF
        if r == 0:
            self.b = v
        elif r == 1:
            self.c = v
        elif r == 2:
            self.d = v
        elif r == 3:
            self.e = v
        elif r == 4:
            if idx == 1:
                self.ix = (v << 8) | (self.ix & 0xFF)
            elif idx == 2:
                self.iy = (v << 8) | (self.iy & 0xFF)
            else:
                self.h = v
        elif r == 5:
            if idx == 1:
                self.ix = (self.ix & 0xFF00) | v
            elif idx == 2:
                self.iy = (self.iy & 0xFF00) | v
            else:
                self.l = v
        elif r == 6:
            self.wr(addr, v)
        else:
            self.a = v

    def hl_addr(self, idx):
        if idx == 0:
            return (self.h << 8) | self.l
        d = self.fetch()
        if d & 0x80:
            d -= 256
        base = self.ix if idx == 1 else self.iy
        return (base + d) & 0xFFFF

    def cond(self, y):
        f = self.f
        return [not (f & FZ), f & FZ, not (f & FC), f & FC, not (f & FP), f & FP, not (f & FS), f & FS][y]

    # arithmetic
    def alu(self, y, v):
        a = self.a
        if y == 0 or y == 1:
            c = (self.f & FC) if y == 1 else 0
            r = a + v + c
            self.f = (sz53p(r & 0xFF) & ~FP & 0xFF) | (FH if ((a & 15) + (v & 15) + c) > 15 else 0)
            self.f |= FP if ((a ^ ~v) & (a ^ r) & 0x80) else 0
            self.f |= FC if r > 0xFF else 0
            self.a = r & 0xFF
        elif y == 2 or y == 3 or y == 7:
            c = (self.f & FC) if y == 3 else 0
            r = a - v - c
            f = (sz53p(r & 0xFF) & ~FP & 0xFF) | FN | (FH if ((a & 15) - (v & 15) - c) < 0 else 0)
            f |= FP if ((a ^ v) & (a ^ r) & 0x80) else 0
            f |= FC if r < 0 else 0
            if y == 7:
                self.f = (f & ~(FY | FX) & 0xFF) | (v & (FY | FX))
            else:
                self.f = f
                self.a = r & 0xFF
        elif y == 4:
            self.a = a & v
            self.f = sz53p(self.a) | FH
        elif y == 5:
            self.a = a ^ v
            self.f = sz53p(self.a)
        else:
            self.a = a | v
            self.f = sz53p(self.a)

    def inc8(self, v):
        r = (v + 1) & 0xFF
        self.f = (self.f & FC) | (sz53p(r) & ~FP & 0xFF) | (FH if (v & 15) == 15 else 0) | (FP if v == 0x7F else 0)
        return r

    def dec8(self, v):
        r = (v - 1) & 0xFF
        self.f = (self.f & FC) | FN | (sz53p(r) & ~FP & 0xFF) | (FH if (v & 15) == 0 else 0) | (FP if v == 0x80 else 0)
        return r

    def rot(self, y, v):
        c = self.f & FC
        if y == 0:
            co = v >> 7
            r = ((v << 1) | co) & 0xFF
        elif y == 1:
            co = v & 1
            r = (v >> 1) | (co << 7)
        elif y == 2:
            co = v >> 7
            r = ((v << 1) | c) & 0xFF
        elif y == 3:
            co = v & 1
            r = (v >> 1) | (c << 7)
        elif y == 4:
            co = v >> 7
            r = (v << 1) & 0xFF
        elif y == 5:
            co = v & 1
            r = (v >> 1) | (v & 0x80)
        elif y == 6:
            co = v >> 7
            r = ((v << 1) | 1) & 0xFF
        else:
            co = v & 1
            r = v >> 1
        self.f = sz53p(r) | co
        return r

    def add16(self, a, b):
        r = a + b
        self.f = (self.f & (FS | FZ | FP)) | (FH if ((a & 0xFFF) + (b & 0xFFF)) > 0xFFF else 0) | (FC if r > 0xFFFF else 0) | ((r >> 8) & (FY | FX))
        return r & 0xFFFF

    def adc16(self, a, b):
        c = self.f & FC
        r = a + b + c
        f = (FC if r > 0xFFFF else 0) | (FH if ((a & 0xFFF) + (b & 0xFFF) + c) > 0xFFF else 0)
        r &= 0xFFFF
        f |= (FS if r & 0x8000 else 0) | (FZ if r == 0 else 0) | ((r >> 8) & (FY | FX))
        f |= FP if ((a ^ ~b) & (a ^ r) & 0x8000) else 0
        self.f = f
        return r

    def sbc16(self, a, b):
        c = self.f & FC
        r = a - b - c
        f = FN | (FC if r < 0 else 0) | (FH if ((a & 0xFFF) - (b & 0xFFF) - c) < 0 else 0)
        r &= 0xFFFF
        f |= (FS if r & 0x8000 else 0) | (FZ if r == 0 else 0) | ((r >> 8) & (FY | FX))
        f |= FP if ((a ^ b) & (a ^ r) & 0x8000) else 0
        self.f = f
        return r

    def daa(self):
        a = self.a
        corr = 0
        c = self.f & FC
        if (self.f & FH) or (a & 15) > 9:
            corr |= 0x06
        if c or a > 0x99:
            corr |= 0x60
            c = FC
        if self.f & FN:
            h = FH if (self.f & FH) and (a & 15) < 6 else 0
            r = (a - corr) & 0xFF
        else:
            h = FH if (a & 15) > 9 else 0
            r = (a + corr) & 0xFF
        self.a = r
        self.f = sz53p(r) | (self.f & FN) | h | c

    def interrupt(self):
        if not self.iff1:
            return False
        self.halted = False
        self.iff1 = 0
        self.iff2 = 0
        self.ints += 1
        self.push(self.pc)
        if self.im == 2:
            self.pc = self.rd16((self.i << 8) | 0xFF)
        else:
            self.pc = 0x0038
        return True

    def step(self):
        if self.halted:
            return
        self.steps += 1
        op = self.fetch()
        idx = 0
        while op == 0xDD or op == 0xFD:
            idx = 1 if op == 0xDD else 2
            op = self.fetch()
        if op == 0xCB:
            self.exec_cb(idx)
        elif op == 0xED:
            self.exec_ed()
        else:
            self.exec_main(op, idx)

    def exec_cb(self, idx):
        if idx:
            addr = self.hl_addr(idx)
            op = self.fetch()
        else:
            op = self.fetch()
            addr = (self.h << 8) | self.l
        x = op >> 6
        y = (op >> 3) & 7
        z = 6 if idx else op & 7
        v = self.get_r(z, 0, addr)
        if x == 0:
            self.set_r(z, self.rot(y, v), 0, addr)
        elif x == 1:
            bit = v & (1 << y)
            self.f = (self.f & FC) | FH | (FZ | FP if bit == 0 else 0) | (FS if y == 7 and bit else 0) | (v & (FY | FX))
        elif x == 2:
            self.set_r(z, v & ~(1 << y) & 0xFF, 0, addr)
        else:
            self.set_r(z, v | (1 << y), 0, addr)

    def exec_ed(self):
        op = self.fetch()
        x = op >> 6
        y = (op >> 3) & 7
        z = op & 7
        p = y >> 1
        q = y & 1
        if x == 1:
            if z == 0:
                v = self.inp((self.b << 8) | self.c)
                if y != 6:
                    self.set_r(y, v, 0, 0)
                self.f = (self.f & FC) | sz53p(v)
            elif z == 1:
                self.out((self.b << 8) | self.c, 0 if y == 6 else self.get_r(y, 0, 0))
            elif z == 2:
                hl = (self.h << 8) | self.l
                r = self.sbc16(hl, self.get_rp(p, 0)) if q == 0 else self.adc16(hl, self.get_rp(p, 0))
                self.h = r >> 8
                self.l = r & 0xFF
            elif z == 3:
                nn = self.fetch16()
                if q == 0:
                    self.wr16(nn, self.get_rp(p, 0))
                else:
                    self.set_rp(p, self.rd16(nn), 0)
            elif z == 4:
                v = self.a
                self.a = 0
                self.alu(2, v)
            elif z == 5:
                self.pc = self.pop()
                self.iff1 = self.iff2
            elif z == 6:
                self.im = [0, 0, 1, 2, 0, 0, 1, 2][y]
            elif y == 0:
                self.i = self.a
            elif y == 1:
                self.r = self.a
            elif y == 2 or y == 3:
                self.a = self.i if y == 2 else self.r
                self.f = (self.f & FC) | (sz53p(self.a) & ~FP & 0xFF) | (FP if self.iff2 else 0)
            elif y == 4 or y == 5:
                hl = (self.h << 8) | self.l
                m = self.rd(hl)
                if y == 4:
                    self.wr(hl, ((self.a << 4) | (m >> 4)) & 0xFF)
                    self.a = (self.a & 0xF0) | (m & 15)
                else:
                    self.wr(hl, ((m << 4) | (self.a & 15)) & 0xFF)
                    self.a = (self.a & 0xF0) | (m >> 4)
                self.f = (self.f & FC) | sz53p(self.a)
        elif x == 2 and z <= 1 and y >= 4:
            inc = 1 if (y & 1) == 0 else -1
            repeat = y >= 6
            while True:
                hl = (self.h << 8) | self.l
                de = (self.d << 8) | self.e
                bc = ((self.b << 8) | self.c) - 1 & 0xFFFF
                v = self.rd(hl)
                if z == 0:
                    self.wr(de, v)
                    self.set_rp(1, de + inc, 0)
                    self.f = (self.f & (FS | FZ | FC)) | (FP if bc else 0)
                    stop = bc == 0
                else:
                    r = (self.a - v) & 0xFF
                    h = FH if (self.a & 15) < (v & 15) else 0
                    self.f = (self.f & FC) | FN | (sz53p(r) & ~(FP | FY | FX) & 0xFF) | h | (FP if bc else 0)
                    stop = bc == 0 or r == 0
                self.set_rp(2, hl + inc, 0)
                self.set_rp(0, bc, 0)
                if not repeat or stop:
                    break

    def exec_main(self, op, idx):
        x = op >> 6
        y = (op >> 3) & 7
        z = op & 7
        p = y >> 1
        q = y & 1
        if x == 1:
            if y == 6 and z == 6:
                self.halted = True
                return
            if y == 6 or z == 6:
                addr = self.hl_addr(idx)
                # with (ix+d) the other operand is the plain h/l register
                if y == 6:
                    self.wr(addr, self.get_r(z, 0, 0))
                else:
                    self.set_r(y, self.rd(addr), 0, 0)
                return
            self.set_r(y, self.get_r(z, idx, 0), idx, 0)
            return
        if x == 2:
            addr = self.hl_addr(idx) if z == 6 else 0
            self.alu(y, self.get_r(z, idx, addr))
            return
        if x == 0:
            if z == 0:
                if y == 0:
                    return
                if y == 1:
                    self.a, self.a_ = self.a_, self.a
                    self.f, self.f_ = self.f_, self.f
                    return
                e = self.fetch()
                if e & 0x80:
                    e -= 256
                if y == 2:
                    self.b = (self.b - 1) & 0xFF
                    if self.b:
                        self.pc = (self.pc + e) & 0xFFFF
                elif y == 3 or self.cond(y - 4):
                    self.pc = (self.pc + e) & 0xFFFF
                return
            if z == 1:
                if q == 0:
                    self.set_rp(p, self.fetch16(), idx)
                else:
                    self.set_rp(2, self.add16(self.get_rp(2, idx), self.get_rp(p, idx)), idx)
                return
            if z == 2:
                if p == 0 or p == 1:
                    addr = self.get_rp(p, 0)
                    if q == 0:
                        self.wr(addr, self.a)
                    else:
                        self.a = self.rd(addr)
                    return
                nn = self.fetch16()
                if p == 2:
                    if q == 0:
                        self.wr16(nn, self.get_rp(2, idx))
                    else:
                        self.set_rp(2, self.rd16(nn), idx)
                else:
                    if q == 0:
                        self.wr(nn, self.a)
                    else:
                        self.a = self.rd(nn)
                return
            if z == 3:
                self.set_rp(p, self.get_rp(p, idx) + (1 if q == 0 else -1), idx)
                return
            if z == 4 or z == 5:
                addr = self.hl_addr(idx) if y == 6 else 0
                v = self.get_r(y, idx, addr)
                self.set_r(y, self.inc8(v) if z == 4 else self.dec8(v), idx, addr)
                return
            if z == 6:
                addr = self.hl_addr(idx) if y == 6 else 0
                self.set_r(y, self.fetch(), idx, addr)
                return
            a = self.a
            if y == 0:
                self.a = ((a << 1) | (a >> 7)) & 0xFF
                self.f = (self.f & (FS | FZ | FP)) | (a >> 7) | (self.a & (FY | FX))
            elif y == 1:
                self.a = (a >> 1) | ((a & 1) << 7)
                self.f = (self.f & (FS | FZ | FP)) | (a & 1) | (self.a & (FY | FX))
            elif y == 2:
                self.a = ((a << 1) | (self.f & FC)) & 0xFF
                self.f = (self.f & (FS | FZ | FP)) | (a >> 7) | (self.a & (FY | FX))
            elif y == 3:
                self.a = (a >> 1) | ((self.f & FC) << 7)
                self.f = (self.f & (FS | FZ | FP)) | (a & 1) | (self.a & (FY | FX))
            elif y == 4:
                self.daa()
            elif y == 5:
                self.a = a ^ 0xFF
                self.f = (self.f & (FS | FZ | FP | FC)) | FH | FN | (self.a & (FY | FX))
            elif y == 6:
                self.f = (self.f & (FS | FZ | FP)) | FC | (a & (FY | FX))
            else:
                self.f = ((self.f & (FS | FZ | FP | FC)) | (FH if self.f & FC else 0) | (a & (FY | FX))) ^ FC
            return
        # x == 3
        if z == 0:
            if self.cond(y):
                self.pc = self.pop()
            return
        if z == 1:
            if q == 0:
                self.set_rp2(p, self.pop(), idx)
            elif p == 0:
                self.pc = self.pop()
            elif p == 1:
                self.b, self.b_ = self.b_, self.b
                self.c, self.c_ = self.c_, self.c
                self.d, self.d_ = self.d_, self.d
                self.e, self.e_ = self.e_, self.e
                self.h, self.h_ = self.h_, self.h
                self.l, self.l_ = self.l_, self.l
            elif p == 2:
                self.pc = self.get_rp(2, idx)
            else:
                self.sp = self.get_rp(2, idx)
            return
        if z == 2:
            nn = self.fetch16()
            if self.cond(y):
                self.pc = nn
            return
        if z == 3:
            if y == 0:
                self.pc = self.fetch16()
            elif y == 2:
                self.out((self.a << 8) | self.fetch(), self.a)
            elif y == 3:
                self.a = self.inp((self.a << 8) | self.fetch())
            elif y == 4:
                v = self.rd16(self.sp)
                self.wr16(self.sp, self.get_rp(2, idx))
                self.set_rp(2, v, idx)
            elif y == 5:
                de = (self.d << 8) | self.e
                hl = (self.h << 8) | self.l
                self.set_rp(1, hl, 0)
                self.set_rp(2, de, 0)
            elif y == 6:
                self.iff1 = 0
                self.iff2 = 0
            else:
                self.iff1 = 1
                self.iff2 = 1
                self.ei_delay = True
            return
        if z == 4:
            nn = self.fetch16()
            if self.cond(y):
                self.push(self.pc)
                self.pc = nn
            return
        if z == 5:
            if q == 0:
                self.push(self.get_rp2(p, idx))
            else:
                nn = self.fetch16()
                self.push(self.pc)
                self.pc = nn
            return
        if z == 6:
            self.alu(y, self.fetch())
            return
        self.push(self.pc)
        self.pc = y * 8

# ------------------------------------------------------------------ program
# own 3x5 font: each glyph 5 rows of 3 bits (bit 2 = left)
GLYPHS = {
    "0": [7, 5, 5, 5, 7], "1": [2, 6, 2, 2, 7], "2": [7, 1, 7, 4, 7], "3": [7, 1, 3, 1, 7],
    "4": [5, 5, 7, 1, 1], "5": [7, 4, 7, 1, 7], "6": [7, 4, 7, 5, 7], "7": [7, 1, 2, 2, 2],
    "8": [7, 5, 7, 5, 7], "9": [7, 5, 7, 1, 7], "Z": [7, 1, 2, 4, 7], "E": [7, 4, 6, 4, 7],
    "N": [5, 7, 7, 5, 5], "X": [5, 5, 2, 5, 5], "K": [5, 6, 4, 6, 5], " ": [0, 0, 0, 0, 0],
}
GLYPH_ORDER = "0123456789ZENXK "

def font_db():
    rows = []
    for ch in GLYPH_ORDER:
        rows.append("    db " + ", ".join([str(v) for v in GLYPHS[ch]]))
    return "\n".join(rows)

def text_db(s):
    return "    db " + ", ".join([str(GLYPH_ORDER.index(ch)) for ch in s]) + ", 255"

PROGRAM = """
    org $8000
start:
    di
    ld sp, $FF00
    im 1
; ---- clear bitmap and set attributes with ldir
    ld hl, $4000
    ld de, $4001
    ld bc, 6143
    ld (hl), 0
    ldir
    ld hl, $5800
    ld b, 24
attr_rows:
    push bc
    ld a, b
    and 7
    rlca
    rlca
    rlca
    or 7
    ld c, 32
attr_cols:
    ld (hl), a
    inc hl
    dec c
    jr nz, attr_cols
    pop bc
    djnz attr_rows
; ---- self tests -> results at $9000..
    call tests
; ---- text
    ld ix, msg1
    ld d, 8
    ld e, 8
    call print
    ld ix, msg2
    ld d, 8
    ld e, 20
    call print
; ---- circle (midpoint) centre 160,96 r 40, and a fan of lines
    call circle
    ld b, 8
fan:
    push bc
    ld a, b
    add a, a
    add a, a
    add a, a
    add a, a
    ld (x1), a
    ld a, 180
    ld (y1), a
    ld a, 40
    ld (x0), a
    ld a, 60
    ld (y0), a
    call line
    pop bc
    djnz fan
; ---- IM 2: vector table at $FE00 (257 x $FD), handler at $FDFD
    ld hl, $FE00
    ld de, $FE01
    ld bc, 256
    ld (hl), $FD
    ldir
    ld a, $C3
    ld ($FDFD), a
    ld hl, isr
    ld ($FDFE), hl
    ld a, $FE
    ld i, a
    im 2
    ei
; ---- main loop: 40 frames
main:
    halt
    ld a, (frames)
    and 7
    out ($FE), a
    call scroll_attrs
    call bank_test
    ld a, (frames)
    cp 40
    jr nz, main
    di
    halt

isr:
    push af
    push hl
    ld hl, frames
    inc (hl)
    ld a, (bcdframes)
    add a, 1
    daa
    ld (bcdframes), a
    pop hl
    pop af
    ei
    reti

scroll_attrs:           ; rotate attribute row 23 left by one
    ld hl, $5AE0
    ld a, (hl)
    ld de, $5AE0
    ld hl, $5AE1
    ld bc, 31
    ldir
    ld ($5AFF), a
    ret

bank_test:              ; 128K: write frame number into bank (frames & 7) at $C000
    ld a, (frames)
    and 7
    ld bc, $7FFD
    out (c), a
    ld a, (frames)
    ld ($C000), a
    ld hl, $C001
    ld (hl), a
    inc (hl)
    ; AY: tone A period = frames*8, volume = frames & 15
    ld bc, $FFFD
    xor a
    out (c), a
    ld bc, $BFFD
    ld a, (frames)
    add a, a
    add a, a
    add a, a
    out (c), a
    ld bc, $FFFD
    ld a, 8
    out (c), a
    ld bc, $BFFD
    ld a, (frames)
    and 15
    out (c), a
    xor a
    ld bc, $7FFD
    out (c), a
    ret

; ---- plot pixel at d=x e=y (0..255, 0..191)
plot:
    push af
    push bc
    push de
    push hl
    ld a, e
    and $C0
    rra
    rra
    rra
    or $40
    ld h, a
    ld a, e
    and 7
    or h
    ld h, a
    ld a, e
    and $38
    rla
    rla
    ld l, a
    ld a, d
    rra
    rra
    rra
    and 31
    or l
    ld l, a
    ld a, d
    and 7
    ld b, a
    ld a, $80
    jr z, plot_set
plot_shift:
    rrca
    djnz plot_shift
plot_set:
    or (hl)
    ld (hl), a
    pop hl
    pop de
    pop bc
    pop af
    ret

; ---- print string of glyph indices at ix (255 = end), d=x e=y, 2x scale
print:
    ld a, (ix+0)
    cp 255
    ret z
    push de
    ld l, a
    ld h, 0
    ld b, h
    ld c, l
    add hl, hl
    add hl, hl
    add hl, bc
    ld bc, font
    add hl, bc
    ld c, 5
prow:
    ld a, (hl)
    push hl
    ld b, 3
    push de
pbit:
    bit 2, a
    jr z, pskip
    call plot
    inc d
    call plot
    inc e
    call plot
    dec d
    call plot
    dec e
pskip:
    inc d
    inc d
    rla
    djnz pbit
    pop de
    inc e
    inc e
    pop hl
    inc hl
    dec c
    jr nz, prow
    pop de
    ld a, d
    add a, 8
    ld d, a
    inc ix
    jr print

; ---- midpoint circle, centre (160, 96), r = 40
circle:
    ld a, 40
    ld (cx), a
    xor a
    ld (cy), a
    ld hl, 1
    ld de, 40
    or a
    sbc hl, de
    ld (err), hl
cloop:
    ld a, (cx)
    ld b, a
    ld a, (cy)
    cp b
    jr z, cpoints
    jr nc, cdone
cpoints:
    call octants
    ld a, (cy)
    inc a
    ld (cy), a
    ld hl, (err)
    bit 7, h
    jr z, cpos
    ; err += 2*cy + 1
    ld a, (cy)
    ld e, a
    ld d, 0
    add hl, de
    add hl, de
    inc hl
    ld (err), hl
    jr cloop
cpos:
    ld a, (cx)
    dec a
    ld (cx), a
    ; err += 2*(cy - cx) + 1
    ld a, (cy)
    ld e, a
    ld d, 0
    add hl, de
    add hl, de
    ld a, (cx)
    ld e, a
    or a
    sbc hl, de
    sbc hl, de
    inc hl
    ld (err), hl
    jr cloop
cdone:
    ret

octants:
    ld a, (cx)
    ld b, a
    ld a, (cy)
    ld c, a
    ld a, 160
    add a, b
    ld d, a
    ld a, 96
    add a, c
    ld e, a
    call plot
    ld a, 96
    sub c
    ld e, a
    call plot
    ld a, 160
    sub b
    ld d, a
    call plot
    ld a, 96
    add a, c
    ld e, a
    call plot
    ld a, 160
    add a, c
    ld d, a
    ld a, 96
    add a, b
    ld e, a
    call plot
    ld a, 96
    sub b
    ld e, a
    call plot
    ld a, 160
    sub c
    ld d, a
    call plot
    ld a, 96
    add a, b
    ld e, a
    call plot
    ret

; ---- Bresenham line (x0,y0)-(x1,y1), all 8-bit unsigned, signed steps
line:
    ld a, (x1)
    ld hl, x0
    sub (hl)
    ld b, 1
    jr nc, lx_pos
    neg
    ld b, 255
lx_pos:
    ld (ldx), a
    ld a, b
    ld (lsx), a
    ld a, (y1)
    ld hl, y0
    sub (hl)
    ld b, 1
    jr nc, ly_pos
    neg
    ld b, 255
ly_pos:
    ld (ldy), a
    ld a, b
    ld (lsy), a
    ; err = dx - dy (16-bit signed)
    ld a, (ldx)
    ld l, a
    ld h, 0
    ld a, (ldy)
    ld e, a
    ld d, 0
    or a
    sbc hl, de
    ld (lerr), hl
lstep:
    ld a, (x0)
    ld d, a
    ld a, (y0)
    ld e, a
    call plot
    ld a, (x1)
    cp d
    jr nz, lcont
    ld a, (y1)
    cp e
    ret z
lcont:
    ; e2 = 2*err
    ld hl, (lerr)
    add hl, hl
    push hl
    ; if e2 > -dy: err -= dy; x += sx
    ld a, (ldy)
    ld e, a
    ld d, 0
    or a
    ld hl, 0
    sbc hl, de          ; hl = -dy
    pop de              ; de = e2
    push de
    ex de, hl           ; hl = e2, de = -dy
    or a
    sbc hl, de          ; e2 - (-dy)
    jr z, lskipx
    jp m, lskipx
    ld hl, (lerr)
    ld a, (ldy)
    ld e, a
    ld d, 0
    or a
    sbc hl, de
    ld (lerr), hl
    ld a, (lsx)
    ld hl, x0
    add a, (hl)
    ld (hl), a
lskipx:
    pop hl              ; e2
    ; if e2 < dx: err += dx; y += sy
    ld a, (ldx)
    ld e, a
    ld d, 0
    or a
    sbc hl, de
    jp p, lstep
    ld hl, (lerr)
    add hl, de
    ld (lerr), hl
    ld a, (lsy)
    ld hl, y0
    add a, (hl)
    ld (hl), a
    jp lstep

; ---- CPU self tests, results at $9000..
tests:
    ; DAA: $38 + $45 = $83 ; $91 - $27 = $64 ; $99 + $01 = $00 carry
    ld a, $38
    add a, $45
    daa
    ld ($9000), a
    ld a, $91
    sub $27
    daa
    ld ($9001), a
    ld a, $99
    add a, $01
    daa
    ld ($9002), a
    push af
    pop bc
    ld a, c
    ld ($9003), a
    ; 16-bit: $1000 - $0001 with carry set -> $0FFE
    ld hl, $1000
    ld de, $0001
    scf
    sbc hl, de
    ld ($9004), hl
    ; adc hl overflow: $7FFF + $0001 -> $8000, P/V set
    ld hl, $7FFF
    ld de, 1
    or a
    adc hl, de
    ld ($9006), hl
    push af
    pop bc
    ld a, c
    ld ($9008), a
    ; NEG of $80 and $01
    ld a, $80
    neg
    ld ($9009), a
    ld a, 1
    neg
    ld ($900A), a
    ; RLD: (hl)=$34 a=$12 -> a=$13 (hl)=$42
    ld hl, $9100
    ld (hl), $34
    ld a, $12
    rld
    ld ($900B), a
    ld a, (hl)
    ld ($900C), a
    ; CPIR: find $AA in 16 bytes at $9110
    ld hl, $9110
    ld b, 16
cpfill:
    ld (hl), b
    inc hl
    djnz cpfill
    ld a, $AA
    ld ($9117), a
    ld hl, $9110
    ld bc, 16
    cpir
    ld ($900D), hl
    ld a, c
    ld ($900F), a
    ; LDDR overlap: move 6 bytes $9120..$9125 to $9122..$9127
    ld hl, $9120
    ld b, 8
ldfill:
    ld (hl), b
    inc hl
    djnz ldfill
    ld hl, $9125
    ld de, $9127
    ld bc, 6
    lddr
    ld a, ($9122)
    ld ($9010), a
    ld a, ($9127)
    ld ($9011), a
    ; EXX / EX AF,AF'
    ld bc, $1111
    exx
    ld bc, $2222
    exx
    ld ($9012), bc
    ld a, $5A
    ex af, af'
    ld a, $A5
    ex af, af'
    ld ($9014), a
    ; IX/IY with negative displacement
    ld ix, $9140
    ld (ix-3), $77
    ld iy, $913A
    ld a, (iy+3)
    ld ($9015), a
    ld (ix+5), a
    inc (ix+5)
    ld a, (ix+5)
    ld ($9016), a
    ; bit ops via CB and DDCB
    ld a, %10100101
    set 1, a
    res 7, a
    rlc a
    sra a
    ld ($9017), a
    ld (ix+0), $81
    rl (ix+0)
    ld a, (ix+0)
    ld ($9018), a
    ; 8x8 multiply 13 * 21 by shift-add
    ld hl, 0
    ld de, 13
    ld b, 21
    ld a, b
    ld b, 8
mloop:
    rra
    jr nc, mskip
    add hl, de
mskip:
    sla e
    rl d
    djnz mloop
    ld ($9019), hl
    ; 32-bit add with adc: $0001FFFF + $0000FFFF = $0002FFFE
    ld hl, $FFFF
    ld de, $FFFF
    add hl, de
    ld ($901B), hl
    ld hl, $0001
    ld de, $0000
    adc hl, de
    ld ($901D), hl
    ret

msg1:
""" + text_db("ZEN 80") + """
msg2:
""" + text_db("0123456789 XK") + """
font:
""" + font_db() + """
frames:
    db 0
bcdframes:
    db 0
cx:
    db 0
cy:
    db 0
err:
    dw 0
x0:
    db 0
y0:
    db 0
x1:
    db 0
y1:
    db 0
ldx:
    db 0
ldy:
    db 0
lsx:
    db 0
lsy:
    db 0
lerr:
    dw 0
"""

def screen_addr(x, y):
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)

def render(m, frame):
    bank = m.banks[m.screen_bank] if m.model128 else m.banks[0]
    pix = [0] * (256 * 192)
    flash = (frame >> 4) & 1
    for y in range(192):
        for cx in range(32):
            byte = bank[screen_addr(cx * 8, y) - 0x4000]
            attr = bank[0x1800 + (y >> 3) * 32 + cx]
            ink = (attr & 7) | ((attr >> 3) & 8)
            paper = ((attr >> 3) & 7) | ((attr >> 3) & 8)
            if (attr & 0x80) and flash:
                ink, paper = paper, ink
            for b in range(8):
                pix[y * 256 + cx * 8 + b] = ink if (byte >> (7 - b)) & 1 else paper
    return pix

def crc(pix):
    h = 2166136261
    for v in pix:
        h = ((h ^ v) * 16777619) % 4294967296
    return h

def run(model128):
    code, labels = assemble(PROGRAM, 0x8000)
    m = Machine(model128)
    for addr in code:
        m.wr(addr, code[addr])
    # our own tiny "ROM": $0038 = EI ; RETI-like RET (IM 1 handler)
    m.rom[0x38] = 0xFB
    m.rom[0x39] = 0xC9
    m.pc = labels["start"]
    frame_steps = 3000
    frame = 0
    crcs = []
    while m.steps < 400000:
        if m.halted and not m.iff1:
            break
        for k in range(frame_steps):
            m.step()
            if m.halted:
                break
        frame += 1
        if m.ei_delay:
            m.ei_delay = False
        m.interrupt()
        if frame % 10 == 0:
            crcs.append(crc(render(m, frame)))
    return m, labels, code, frame, crcs

for model in (False, True):
    m, labels, code, frame, crcs = run(model)
    name = "128K" if model else "48K"
    print("==", name, "bytes", len(code), "labels", len(labels), "templates", sum([len(v) for v in TEMPLATES.values()]))
    print("steps", m.steps, "ints", m.ints, "frames", m.rd(labels["frames"]), "bcd", hex(m.rd(labels["bcdframes"])), "halted", m.halted, "im", m.im, "pc", hex(m.pc))
    t = [m.rd(0x9000 + k) for k in range(0x1F)]
    print("tests", " ".join(["%02x" % v for v in t]))
    print("border", m.border_log[:12], len(m.border_log), "crcs", crcs)
    if model:
        print("banks", [m.banks[b][0] for b in range(8)], [m.banks[b][1] for b in range(8)], "ay", m.ay[0], m.ay[8], m.ay_writes, "page", m.page)
    pix = render(m, frame)
    print("final crc", crc(pix), "ink pixels", sum([1 for v in pix if v != (pix[0])]))
    for y in range(0, 192, 8):
        row = ""
        for x in range(0, 256, 4):
            row += "#" if pix[y * 256 + x] != pix[0] or pix[(y + 4) * 256 + x + 2] != pix[0] else "."
        print(row)
