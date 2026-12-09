# 6502 CPU emulator + two-pass assembler. Only programs written here.
# Exercises: big opcode tables built at startup, addressing-mode closures,
# flag arithmetic (N V Z C, decimal mode), 16-bit wraparound, stack in page 1.

MODES = ["imp", "acc", "imm", "zp", "zpx", "zpy", "abs", "abx", "aby", "ind", "izx", "izy", "rel"]
SIZE = {"imp": 1, "acc": 1, "imm": 2, "zp": 2, "zpx": 2, "zpy": 2, "abs": 3, "abx": 3, "aby": 3, "ind": 3, "izx": 2, "izy": 2, "rel": 2}

# real 6502 encodings for the subset used
TABLE = """
ADC imm 69 zp 65 zpx 75 abs 6D abx 7D aby 79 izx 61 izy 71
AND imm 29 zp 25 zpx 35 abs 2D abx 3D aby 39 izx 21 izy 31
ASL acc 0A zp 06 zpx 16 abs 0E abx 1E
BCC rel 90
BCS rel B0
BEQ rel F0
BIT zp 24 abs 2C
BMI rel 30
BNE rel D0
BPL rel 10
BRK imp 00
BVC rel 50
BVS rel 70
CLC imp 18
CLD imp D8
CLV imp B8
CMP imm C9 zp C5 zpx D5 abs CD abx DD aby D9 izx C1 izy D1
CPX imm E0 zp E4 abs EC
CPY imm C0 zp C4 abs CC
DEC zp C6 zpx D6 abs CE abx DE
DEX imp CA
DEY imp 88
EOR imm 49 zp 45 zpx 55 abs 4D abx 5D aby 59 izx 41 izy 51
INC zp E6 zpx F6 abs EE abx FE
INX imp E8
INY imp C8
JMP abs 4C ind 6C
JSR abs 20
LDA imm A9 zp A5 zpx B5 abs AD abx BD aby B9 izx A1 izy B1
LDX imm A2 zp A6 zpy B6 abs AE aby BE
LDY imm A0 zp A4 zpx B4 abs AC abx BC
LSR acc 4A zp 46 zpx 56 abs 4E abx 5E
NOP imp EA
ORA imm 09 zp 05 zpx 15 abs 0D abx 1D aby 19 izx 01 izy 11
PHA imp 48
PHP imp 08
PLA imp 68
PLP imp 28
ROL acc 2A zp 26 zpx 36 abs 2E abx 3E
ROR acc 6A zp 66 zpx 76 abs 6E abx 7E
RTS imp 60
SBC imm E9 zp E5 zpx F5 abs ED abx FD aby F9 izx E1 izy F1
SEC imp 38
SED imp F8
STA zp 85 zpx 95 abs 8D abx 9D aby 99 izx 81 izy 91
STX zp 86 zpy 96 abs 8E
STY zp 84 zpx 94 abs 8C
TAX imp AA
TAY imp A8
TSX imp BA
TXA imp 8A
TXS imp 9A
TYA imp 98
"""

ENC = {}
DEC = [None] * 256
for line in TABLE.strip().split("\n"):
    parts = line.split()
    mn = parts[0]
    for k in range(1, len(parts), 2):
        mode = parts[k]
        code = int(parts[k + 1], 16)
        ENC[mn + " " + mode] = code
        DEC[code] = [mn, mode]

def num(t, labels):
    t = t.strip()
    lo = False
    hi = False
    if t.startswith("<"):
        lo = True
        t = t[1:]
    elif t.startswith(">"):
        hi = True
        t = t[1:]
    if t.startswith("$"):
        v = int(t[1:], 16)
    elif t.startswith("%"):
        v = int(t[1:], 2)
    elif t[0].isdigit():
        v = int(t)
    else:
        v = labels.get(t, 0)
    if lo:
        return v & 0xFF
    if hi:
        return (v >> 8) & 0xFF
    return v

def operand_mode(mn, arg, labels, final):
    if arg == "":
        return ["imp", 0]
    if arg == "A":
        return ["acc", 0]
    if arg.startswith("#"):
        return ["imm", num(arg[1:], labels)]
    if mn in ("BCC", "BCS", "BEQ", "BMI", "BNE", "BPL", "BVC", "BVS"):
        return ["rel", num(arg, labels)]
    if arg.startswith("("):
        if arg.endswith(",X)"):
            return ["izx", num(arg[1:-3], labels)]
        if arg.endswith("),Y"):
            return ["izy", num(arg[1:-3], labels)]
        return ["ind", num(arg[1:-1], labels)]
    idx = ""
    if arg.endswith(",X"):
        idx = "x"
        arg = arg[:-2]
    elif arg.endswith(",Y"):
        idx = "y"
        arg = arg[:-2]
    v = num(arg, labels)
    known = (not arg[0].isalpha()) or arg in labels
    small = v < 256 and (known or not final) and not (arg[0].isalpha() and not final)
    if arg[0].isalpha() and arg not in labels:
        small = False
    if small and ENC.get(mn + " zp" + idx) is not None:
        return ["zp" + idx, v]
    return ["ab" + (idx if idx else "s"), v]

def assemble(src, origin):
    lines = []
    for raw in src.split("\n"):
        t = raw.split(";")[0].rstrip()
        if t.strip():
            lines.append(t)
    labels = {}
    for final in (False, True):
        pc = origin
        out = []
        for t in lines:
            s = t.strip()
            if s.endswith(":"):
                labels[s[:-1]] = pc
                continue
            if s.startswith("*="):
                pc = num(s[2:], labels)
                continue
            if s.startswith(".byte"):
                for b in s[5:].split(","):
                    out.append([pc, num(b, labels) & 0xFF])
                    pc += 1
                continue
            if s.startswith(".word"):
                for b in s[5:].split(","):
                    v = num(b, labels)
                    out.append([pc, v & 0xFF])
                    out.append([pc + 1, (v >> 8) & 0xFF])
                    pc += 2
                continue
            mn = s[:3].upper()
            arg = s[3:].strip().replace(" ", "")
            mo = operand_mode(mn, arg, labels, final)
            mode = mo[0]
            v = mo[1]
            code = ENC.get(mn + " " + mode)
            assert code is not None, "bad op " + mn + " " + mode
            out.append([pc, code])
            if mode == "rel":
                off = (v - (pc + 2)) & 0xFF
                out.append([pc + 1, off])
            elif SIZE[mode] == 2:
                out.append([pc + 1, v & 0xFF])
            elif SIZE[mode] == 3:
                out.append([pc + 1, v & 0xFF])
                out.append([pc + 2, (v >> 8) & 0xFF])
            pc += SIZE[mode]
    return out, labels

C = 1
Z = 2
I = 4
D = 8
B = 16
U = 32
V = 64
N = 128

class CPU:
    def __init__(self):
        self.m = [0] * 65536
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFD
        self.p = U | I
        self.pc = 0
        self.cycles = 0
        self.halted = False
        self.counts = {}
    def rd(self, addr):
        return self.m[addr & 0xFFFF]
    def wr(self, addr, v):
        self.m[addr & 0xFFFF] = v & 0xFF
    def rd16(self, addr):
        return self.rd(addr) | (self.rd(addr + 1) << 8)
    def rd16_bug(self, addr):
        hi_addr = (addr & 0xFF00) | ((addr + 1) & 0xFF)   # JMP ($xxFF) page wrap
        return self.rd(addr) | (self.rd(hi_addr) << 8)
    def push(self, v):
        self.wr(0x100 + self.sp, v)
        self.sp = (self.sp - 1) & 0xFF
    def pull(self):
        self.sp = (self.sp + 1) & 0xFF
        return self.rd(0x100 + self.sp)
    def setf(self, f, on):
        if on:
            self.p |= f
        else:
            self.p &= ~f & 0xFF
    def nz(self, v):
        self.setf(Z, v == 0)
        self.setf(N, v & 0x80)
        return v
    def addr(self, mode):
        pc = self.pc
        if mode == "imm":
            self.pc += 1
            return pc
        if mode == "zp":
            self.pc += 1
            return self.rd(pc)
        if mode == "zpx":
            self.pc += 1
            return (self.rd(pc) + self.x) & 0xFF
        if mode == "zpy":
            self.pc += 1
            return (self.rd(pc) + self.y) & 0xFF
        if mode == "abs":
            self.pc += 2
            return self.rd16(pc)
        if mode == "abx":
            self.pc += 2
            return (self.rd16(pc) + self.x) & 0xFFFF
        if mode == "aby":
            self.pc += 2
            return (self.rd16(pc) + self.y) & 0xFFFF
        if mode == "ind":
            self.pc += 2
            return self.rd16_bug(self.rd16(pc))
        if mode == "izx":
            self.pc += 1
            z = (self.rd(pc) + self.x) & 0xFF
            return self.rd(z) | (self.rd((z + 1) & 0xFF) << 8)
        if mode == "izy":
            self.pc += 1
            z = self.rd(pc)
            base = self.rd(z) | (self.rd((z + 1) & 0xFF) << 8)
            return (base + self.y) & 0xFFFF
        if mode == "rel":
            self.pc += 1
            off = self.rd(pc)
            if off & 0x80:
                off -= 256
            return (self.pc + off) & 0xFFFF
        return -1
    def adc(self, v):
        c = self.p & C
        if self.p & D:
            lo = (self.a & 0x0F) + (v & 0x0F) + c
            hi = (self.a >> 4) + (v >> 4)
            if lo > 9:
                lo += 6
                hi += 1
            self.setf(C, hi > 9)
            if hi > 9:
                hi += 6
            r = ((hi << 4) | (lo & 0x0F)) & 0xFF
            self.setf(V, 0)
            self.a = self.nz(r)
            return
        r = self.a + v + c
        self.setf(V, (~(self.a ^ v) & (self.a ^ r)) & 0x80)
        self.setf(C, r > 0xFF)
        self.a = self.nz(r & 0xFF)
    def sbc(self, v):
        if self.p & D:
            c = self.p & C
            lo = (self.a & 0x0F) - (v & 0x0F) - (1 - c)
            hi = (self.a >> 4) - (v >> 4)
            if lo < 0:
                lo -= 6
                hi -= 1
            self.setf(C, hi >= 0)
            if hi < 0:
                hi -= 6
            self.a = self.nz(((hi << 4) | (lo & 0x0F)) & 0xFF)
            return
        self.adc(v ^ 0xFF)
    def cmp(self, reg, v):
        r = (reg - v) & 0x1FF
        self.setf(C, reg >= v)
        self.nz(r & 0xFF)
    def step(self):
        op = self.rd(self.pc)
        self.pc += 1
        ent = DEC[op]
        mn = ent[0]
        mode = ent[1]
        self.cycles += 1
        self.counts[mn] = self.counts.get(mn, 0) + 1
        if mn == "BRK":
            self.halted = True
            return
        if mode == "acc":
            target = -1
        else:
            target = self.addr(mode)
        if mn == "LDA":
            self.a = self.nz(self.rd(target))
        elif mn == "LDX":
            self.x = self.nz(self.rd(target))
        elif mn == "LDY":
            self.y = self.nz(self.rd(target))
        elif mn == "STA":
            self.wr(target, self.a)
        elif mn == "STX":
            self.wr(target, self.x)
        elif mn == "STY":
            self.wr(target, self.y)
        elif mn == "ADC":
            self.adc(self.rd(target))
        elif mn == "SBC":
            self.sbc(self.rd(target))
        elif mn == "AND":
            self.a = self.nz(self.a & self.rd(target))
        elif mn == "ORA":
            self.a = self.nz(self.a | self.rd(target))
        elif mn == "EOR":
            self.a = self.nz(self.a ^ self.rd(target))
        elif mn == "CMP":
            self.cmp(self.a, self.rd(target))
        elif mn == "CPX":
            self.cmp(self.x, self.rd(target))
        elif mn == "CPY":
            self.cmp(self.y, self.rd(target))
        elif mn == "BIT":
            v = self.rd(target)
            self.setf(Z, (self.a & v) == 0)
            self.setf(N, v & 0x80)
            self.setf(V, v & 0x40)
        elif mn in ("ASL", "LSR", "ROL", "ROR"):
            v = self.a if mode == "acc" else self.rd(target)
            c = self.p & C
            if mn == "ASL":
                self.setf(C, v & 0x80)
                v = (v << 1) & 0xFF
            elif mn == "LSR":
                self.setf(C, v & 1)
                v = v >> 1
            elif mn == "ROL":
                self.setf(C, v & 0x80)
                v = ((v << 1) | c) & 0xFF
            else:
                self.setf(C, v & 1)
                v = (v >> 1) | (c << 7)
            self.nz(v)
            if mode == "acc":
                self.a = v
            else:
                self.wr(target, v)
        elif mn == "INC":
            self.wr(target, self.nz((self.rd(target) + 1) & 0xFF))
        elif mn == "DEC":
            self.wr(target, self.nz((self.rd(target) - 1) & 0xFF))
        elif mn == "INX":
            self.x = self.nz((self.x + 1) & 0xFF)
        elif mn == "INY":
            self.y = self.nz((self.y + 1) & 0xFF)
        elif mn == "DEX":
            self.x = self.nz((self.x - 1) & 0xFF)
        elif mn == "DEY":
            self.y = self.nz((self.y - 1) & 0xFF)
        elif mn == "TAX":
            self.x = self.nz(self.a)
        elif mn == "TAY":
            self.y = self.nz(self.a)
        elif mn == "TXA":
            self.a = self.nz(self.x)
        elif mn == "TYA":
            self.a = self.nz(self.y)
        elif mn == "TSX":
            self.x = self.nz(self.sp)
        elif mn == "TXS":
            self.sp = self.x
        elif mn == "PHA":
            self.push(self.a)
        elif mn == "PHP":
            self.push(self.p | B | U)
        elif mn == "PLA":
            self.a = self.nz(self.pull())
        elif mn == "PLP":
            self.p = (self.pull() & ~B & 0xFF) | U
        elif mn == "JMP":
            self.pc = target
        elif mn == "JSR":
            ret = (self.pc - 1) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret & 0xFF)
            self.pc = target
        elif mn == "RTS":
            lo = self.pull()
            hi = self.pull()
            self.pc = ((hi << 8) | lo) + 1
        elif mn == "CLC":
            self.setf(C, 0)
        elif mn == "SEC":
            self.setf(C, 1)
        elif mn == "CLD":
            self.setf(D, 0)
        elif mn == "SED":
            self.setf(D, 1)
        elif mn == "CLV":
            self.setf(V, 0)
        elif mn == "NOP":
            pass
        else:
            # zen: a multi-line dict literal + [mn] inside a block fails to compile (bug 14)
            conds = {"BCC": not (self.p & C), "BCS": self.p & C, "BEQ": self.p & Z, "BNE": not (self.p & Z),
                     "BMI": self.p & N, "BPL": not (self.p & N), "BVS": self.p & V, "BVC": not (self.p & V)}
            cond = conds[mn]
            if cond:
                self.pc = target

PROGRAM = """
*= $0600
start:
    LDX #$FF
    TXS
    JSR sieve
    JSR mul16
    JSR sort
    JSR bcd
    JSR ovf
    JSR indjmp
    BRK

; ---- sieve of Eratosthenes over 0..255, primes marked 0 in $2000.., count in $10
sieve:
    LDA #0
    TAX
clr:
    STA $2000,X
    INX
    BNE clr
    LDA #1
    STA $2000
    STA $2001
    LDX #2
outer:
    LDA $2000,X
    BNE nextp
    TXA
    STA $12           ; step
    STX $11           ; j = p
    CLC
mark:
    LDA $11
    CLC
    ADC $12
    BCS nextp
    STA $11
    TAY
    LDA #1
    STA $2000,Y
    JMP mark
nextp:
    INX
    CPX #16
    BNE outer
    LDX #0
    LDY #0
count:
    LDA $2000,X
    BNE notp
    INY
notp:
    INX
    BNE count
    STY $10
    RTS

; ---- 16x16 -> 32 bit shift-and-add multiply: $20/$21 * $22/$23 -> $24..$27
mul16:
    LDA #<1234
    STA $20
    LDA #>1234
    STA $21
    LDA #<5678
    STA $22
    LDA #>5678
    STA $23
    LDA #0
    STA $24
    STA $25
    STA $26
    STA $27
    LDX #16
mloop:
    LSR $23
    ROR $22
    BCC noadd
    CLC
    LDA $26
    ADC $20
    STA $26
    LDA $27
    ADC $21
    STA $27
noadd:
    ROR $27
    ROR $26
    ROR $25
    ROR $24
    DEX
    BNE mloop
    RTS

; ---- bubble sort of 24 bytes at data (descending input with dupes)
sort:
    LDA #<data
    STA $30
    LDA #>data
    STA $31
pass:
    LDY #0
    LDX #0             ; swapped flag
inner:
    LDA ($30),Y
    INY
    CMP ($30),Y
    BCC noswap
    BEQ noswap
    PHA
    LDA ($30),Y
    DEY
    STA ($30),Y
    PLA
    INY
    STA ($30),Y
    LDX #1
noswap:
    CPY #23
    BNE inner
    CPX #0
    BNE pass
    RTS

; ---- BCD: add 0137 + 0866 in decimal mode -> $40/$41, then subtract 0999
bcd:
    SED
    CLC
    LDA #$37
    ADC #$66
    STA $40
    LDA #$01
    ADC #$08
    STA $41
    SEC
    LDA $40
    SBC #$99
    STA $42
    LDA $41
    SBC #$09
    STA $43
    CLD
    RTS

; ---- signed overflow table: for a in {$50,$D0,$7F,$80} add b in {$10,$90,$01,$FF}
ovf:
    LDX #0
    LDY #0
oa:
    LDA avals,X
    STA $50
    LDY #0
ob:
    CLC
    LDA $50
    ADC bvals,Y
    PHP
    PLA
    AND #$C3          ; N V Z C
    STA $3000,X
    INX
    INY
    CPY #4
    BNE ob
    TXA
    LSR A
    LSR A
    TAX
    INX
    TXA
    ASL A
    ASL A
    TAX
    CPX #16
    BNE oacheck
    RTS
oacheck:
    TXA
    LSR A
    LSR A
    TAX
    TXA
    ASL A
    ASL A
    TAX
    TXA
    PHA
    LSR A
    LSR A
    TAY
    LDA avals,Y
    STA $50
    PLA
    TAX
    LDY #0
    JMP ob

; ---- JMP ($30FF) page-wrap bug: vector low at $30FF, high taken from $3000
indjmp:
    LDA #<target
    STA $30FF
    LDA #>target
    STA $3000
    LDA #$EE
    STA $3100
    JMP ($30FF)
target:
    LDA #$42
    STA $60
    RTS

avals:
    .byte $50, $D0, $7F, $80
bvals:
    .byte $10, $90, $01, $FF
data:
    .byte 90, 12, 77, 3, 200, 12, 55, 0, 255, 1, 128, 64, 64, 33, 7, 250, 19, 99, 2, 180, 45, 12, 9, 130
"""

out, labels = assemble(PROGRAM, 0x0600)
cpu = CPU()
for pair in out:
    cpu.m[pair[0]] = pair[1]
cpu.pc = labels["start"]
while not cpu.halted and cpu.cycles < 2000000:
    cpu.step()
m = cpu.m
print("bytes", len(out), "labels", len(labels), "steps", cpu.cycles, "halted", cpu.halted)
print("primes<256", m[0x10], [k for k in range(64) if m[0x2000 + k] == 0])
prod = m[0x24] | (m[0x25] << 8) | (m[0x26] << 16) | (m[0x27] << 24)
print("1234*5678", prod, prod == 1234 * 5678)
d = labels["data"]
print("sorted", m[d:d + 24])
print("bcd", hex(m[0x41]), hex(m[0x40]), hex(m[0x43]), hex(m[0x42]))
print("ovf", [m[0x3000 + k] for k in range(16)])
print("indjmp", hex(m[0x60]), "a", cpu.a, "x", cpu.x, "y", cpu.y, "sp", cpu.sp, "p", bin(cpu.p))
top = sorted(cpu.counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
print("top", " ".join([kv[0] + "=" + str(kv[1]) for kv in top]))
