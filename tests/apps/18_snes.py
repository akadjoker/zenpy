# SNES-style machine: 65816 CPU + assembler + PPU mode-1 subset + DMA.
# Only programs and graphics generated here (no ROMs/BIOS). Headless: frames
# are rendered to a 15-bit framebuffer, printed as ASCII and checksummed.
# Exercises: 8/16-bit register width switching (REP/SEP, M/X), 24-bit
# addressing with banks, direct page, emulation mode, MVN/MVP, decimal mode in
# 8 and 16 bits, bitplane decoding, DMA, sprite priority and flipping.

# ---------------------------------------------------------------- opcode table
A_OPS = "ADC SBC AND ORA EOR CMP LDA STA".split()
A_CODES = {
    "ADC": "69 65 75 6D 7D 79 6F 7F 72 71 67 77 61 63 73",
    "SBC": "E9 E5 F5 ED FD F9 EF FF F2 F1 E7 F7 E1 E3 F3",
    "AND": "29 25 35 2D 3D 39 2F 3F 32 31 27 37 21 23 33",
    "ORA": "09 05 15 0D 1D 19 0F 1F 12 11 07 17 01 03 13",
    "EOR": "49 45 55 4D 5D 59 4F 5F 52 51 47 57 41 43 53",
    "CMP": "C9 C5 D5 CD DD D9 CF DF D2 D1 C7 D7 C1 C3 D3",
    "LDA": "A9 A5 B5 AD BD B9 AF BF B2 B1 A7 B7 A1 A3 B3",
    "STA": "-- 85 95 8D 9D 99 8F 9F 92 91 87 97 81 83 93",
}
A_MODES = "imm dp dpx abs abx aby long longx dpind dpindy dpindl dpindly dpxind sr sriy".split()
OTHER = """
LDX immx:A2 dp:A6 dpy:B6 abs:AE aby:BE
LDY immx:A0 dp:A4 dpx:B4 abs:AC abx:BC
STX dp:86 dpy:96 abs:8E
STY dp:84 dpx:94 abs:8C
STZ dp:64 dpx:74 abs:9C abx:9E
CPX immx:E0 dp:E4 abs:EC
CPY immx:C0 dp:C4 abs:CC
INC acc:1A dp:E6 dpx:F6 abs:EE abx:FE
DEC acc:3A dp:C6 dpx:D6 abs:CE abx:DE
ASL acc:0A dp:06 dpx:16 abs:0E abx:1E
LSR acc:4A dp:46 dpx:56 abs:4E abx:5E
ROL acc:2A dp:26 dpx:36 abs:2E abx:3E
ROR acc:6A dp:66 dpx:76 abs:6E abx:7E
BIT imm:89 dp:24 dpx:34 abs:2C abx:3C
TSB dp:04 abs:0C
TRB dp:14 abs:1C
BPL rel:10
BMI rel:30
BVC rel:50
BVS rel:70
BCC rel:90
BCS rel:B0
BNE rel:D0
BEQ rel:F0
BRA rel:80
BRL rell:82
JMP abs:4C ind:6C indx:7C long:5C indl:DC
JML long:5C indl:DC
JSR abs:20 indx:FC
JSL long:22
RTS imp:60
RTL imp:6B
PHA imp:48
PLA imp:68
PHX imp:DA
PLX imp:FA
PHY imp:5A
PLY imp:7A
PHP imp:08
PLP imp:28
PHB imp:8B
PLB imp:AB
PHD imp:0B
PLD imp:2B
PHK imp:4B
PEA abs:F4
REP imm8:C2
SEP imm8:E2
XCE imp:FB
XBA imp:EB
CLC imp:18
SEC imp:38
CLI imp:58
SEI imp:78
CLD imp:D8
SED imp:F8
CLV imp:B8
TAX imp:AA
TAY imp:A8
TXA imp:8A
TYA imp:98
TXS imp:9A
TSX imp:BA
TCD imp:5B
TDC imp:7B
TCS imp:1B
TSC imp:3B
TXY imp:9B
TYX imp:BB
INX imp:E8
INY imp:C8
DEX imp:CA
DEY imp:88
MVN blk:54
MVP blk:44
NOP imp:EA
WAI imp:CB
STP imp:DB
"""

ENC = {}
DECODE = [None] * 256
for mn in A_OPS:
    codes = A_CODES[mn].split()
    for k in range(len(A_MODES)):
        if codes[k] != "--":
            c = int(codes[k], 16)
            ENC[mn + " " + A_MODES[k]] = c
            DECODE[c] = [mn, A_MODES[k]]
for line in OTHER.strip().split("\n"):
    parts = line.split()
    for item in parts[1:]:
        mode_code = item.split(":")
        c = int(mode_code[1], 16)
        ENC[parts[0] + " " + mode_code[0]] = c
        if DECODE[c] is None:
            DECODE[c] = [parts[0], mode_code[0]]

FIXED = {"imp": 0, "acc": 0, "imm8": 1, "dp": 1, "dpx": 1, "dpy": 1, "abs": 2, "abx": 2, "aby": 2,
         "long": 3, "longx": 3, "dpind": 1, "dpindy": 1, "dpindl": 1, "dpindly": 1, "dpxind": 1,
         "sr": 1, "sriy": 1, "ind": 2, "indx": 2, "indl": 2, "rel": 1, "rell": 2, "blk": 2}

# ---------------------------------------------------------------- assembler
def value(tok, labels):
    t = tok.strip()
    part = ""
    if t[0] in "<>^":
        part = t[0]
        t = t[1:]
    if t[0] == "$":
        v = int(t[1:], 16)
    elif t[0] == "%":
        v = int(t[1:], 2)
    elif t[0].isdigit() or t[0] == "-":
        v = int(t)
    else:
        plus = 0
        if "+" in t:
            pieces = t.split("+")
            t = pieces[0]
            plus = int(pieces[1])
        v = labels.get(t, 0) + plus
    if part == "<":
        return v & 0xFF
    if part == ">":
        return (v >> 8) & 0xFF
    if part == "^":
        return (v >> 16) & 0xFF
    return v

def width_of(tok):
    t = tok.strip()
    if t[0] == "$":
        n = len(t) - 1
        if n <= 2:
            return 1
        if n <= 4:
            return 2
        return 3
    if t[0] == "@":
        return 3
    return 2

def classify(mn, arg, labels, state):
    if arg == "":
        if ENC.get(mn + " acc") is not None:
            return ["acc", 0, 0]
        return ["imp", 0, 0]
    if arg == "a":
        return ["acc", 0, 0]
    if mn in ("BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ", "BRA"):
        return ["rel", value(arg, labels), 0]
    if mn == "BRL":
        return ["rell", value(arg, labels), 0]
    if mn in ("MVN", "MVP"):
        banks = arg.split(",")
        return ["blk", value(banks[0], labels), value(banks[1], labels)]
    if arg[0] == "#":
        v = value(arg[1:], labels)
        if mn in ("REP", "SEP"):
            return ["imm8", v, 0]
        if mn in ("LDX", "LDY", "CPX", "CPY"):
            return ["immx", v, 0]
        return ["imm", v, 0]
    if arg.endswith(",s),y"):
        return ["sriy", value(arg[1:-5], labels), 0]
    if arg.endswith(",s"):
        return ["sr", value(arg[:-2], labels), 0]
    if arg[0] == "[":
        if arg.endswith("],y"):
            return ["dpindly", value(arg[1:-3], labels), 0]
        inner = arg[1:-1]
        if mn in ("JMP", "JML"):
            return ["indl", value(inner, labels), 0]
        return ["dpindl", value(inner, labels), 0]
    if arg[0] == "(":
        if arg.endswith(",x)"):
            inner = arg[1:-3]
            if mn in ("JMP", "JSR"):
                return ["indx", value(inner, labels), 0]
            return ["dpxind", value(inner, labels), 0]
        if arg.endswith("),y"):
            return ["dpindy", value(arg[1:-3], labels), 0]
        inner = arg[1:-1]
        if mn == "JMP":
            return ["ind", value(inner, labels), 0]
        return ["dpind", value(inner, labels), 0]
    idx = ""
    if arg.endswith(",x"):
        idx = "x"
        arg = arg[:-2]
    elif arg.endswith(",y"):
        idx = "y"
        arg = arg[:-2]
    w = width_of(arg)
    v = value(arg.replace("@", ""), labels)
    if mn in ("JSL", "JML") or w == 3:
        return ["long" + idx, v, 0]
    if w == 1:
        return ["dp" + idx, v, 0]
    if idx == "":
        return ["abs", v, 0]
    return ["ab" + idx, v, 0]

def assemble(src, origin):
    lines = []
    for raw in src.split("\n"):
        t = raw.split(";")[0].strip()
        if t:
            lines.append(t)
    labels = {}
    image = {}
    for final in (False, True):
        pc = origin
        a16 = False
        i16 = False
        image = {}
        for t in lines:
            if t.endswith(":"):
                labels[t[:-1]] = pc
                continue
            low = t.lower()
            if low == ".a8":
                a16 = False
                continue
            if low == ".a16":
                a16 = True
                continue
            if low == ".i8":
                i16 = False
                continue
            if low == ".i16":
                i16 = True
                continue
            if low.startswith(".org"):
                pc = value(t[4:], labels)
                continue
            if low.startswith(".db"):
                for b in t[3:].split(","):
                    image[pc] = value(b, labels) & 0xFF
                    pc += 1
                continue
            if low.startswith(".dw"):
                for b in t[3:].split(","):
                    v = value(b, labels)
                    image[pc] = v & 0xFF
                    image[pc + 1] = (v >> 8) & 0xFF
                    pc += 2
                continue
            mn = t[:3].upper()
            arg = t[3:].strip().replace(" ", "").lower()
            cl = classify(mn, arg, labels, 0)
            mode = cl[0]
            v = cl[1]
            if mode == "immx":
                size = 2 if i16 else 1
                key = mn + " immx"
            elif mode == "imm":
                size = 2 if a16 else 1
                key = mn + " imm"
            else:
                size = FIXED[mode]
                key = mn + " " + mode
            code = ENC.get(key)
            assert code is not None, "no encoding for " + key + " in: " + t
            image[pc] = code
            if mode == "rel":
                dist = v - (pc + 2)
                if final:
                    assert -128 <= dist <= 127, "branch out of range: " + t
                image[pc + 1] = dist & 0xFF
            elif mode == "rell":
                off = (v - (pc + 3)) & 0xFFFF
                image[pc + 1] = off & 0xFF
                image[pc + 2] = off >> 8
            elif mode == "blk":
                image[pc + 1] = cl[2] & 0xFF   # dest bank
                image[pc + 2] = v & 0xFF       # src bank
            else:
                for k in range(size):
                    image[pc + 1 + k] = (v >> (8 * k)) & 0xFF
            pc += 1 + size
    return image, labels

# ---------------------------------------------------------------- machine
FC = 0x01
FZ = 0x02
FI = 0x04
FD = 0x08
FX = 0x10
FM = 0x20
FV = 0x40
FN = 0x80

class Bus:
    def __init__(self, rom):
        self.wram = [0] * 0x20000
        self.rom = rom
        self.ppu = PPU()
        self.dma = [0] * 0x80

    def read(self, addr):
        bank = (addr >> 16) & 0xFF
        off = addr & 0xFFFF
        if bank == 0x7E or bank == 0x7F:
            return self.wram[((bank - 0x7E) << 16) | off]
        if (bank & 0x7F) < 0x40:
            if off < 0x2000:
                return self.wram[off]
            if off >= 0x8000:
                return self.rom[(((bank & 0x7F) << 15) | (off - 0x8000)) & (len(self.rom) - 1)]
            if 0x4300 <= off < 0x4380:
                return self.dma[off - 0x4300]
            return 0
        return 0

    def write(self, addr, v):
        bank = (addr >> 16) & 0xFF
        off = addr & 0xFFFF
        v &= 0xFF
        if bank == 0x7E or bank == 0x7F:
            self.wram[((bank - 0x7E) << 16) | off] = v
            return
        if (bank & 0x7F) < 0x40:
            if off < 0x2000:
                self.wram[off] = v
            elif 0x2100 <= off < 0x2140:
                self.ppu.write(off, v)
            elif off == 0x420B:
                self.run_dma(v)
            elif 0x4300 <= off < 0x4380:
                self.dma[off - 0x4300] = v

    def run_dma(self, mask):
        for ch in range(8):
            if not (mask >> ch) & 1:
                continue
            base = ch * 16
            mode = self.dma[base] & 7
            breg = 0x2100 | self.dma[base + 1]
            src = self.dma[base + 2] | (self.dma[base + 3] << 8) | (self.dma[base + 4] << 16)
            size = self.dma[base + 5] | (self.dma[base + 6] << 8)
            if size == 0:
                size = 0x10000
            for k in range(size):
                target = breg + (k & 1 if mode == 1 else 0)
                self.ppu.write(target, self.read(src))
                src = (src & 0xFF0000) | ((src + 1) & 0xFFFF)
            self.dma[base + 5] = 0
            self.dma[base + 6] = 0

class PPU:
    def __init__(self):
        self.vram = [0] * 0x8000      # words
        self.cgram = [0] * 256        # 15-bit colours
        self.oam = [0] * 544
        self.vaddr = 0
        self.vinc_high = True
        self.cgaddr = 0
        self.cglatch = -1
        self.oamaddr = 0
        self.bright = 15
        self.bg1sc = 0
        self.bg1chr = 0
        self.objchr = 0
        self.hofs = 0
        self.vofs = 0
        self.ofs_latch = 0
        self.tm = 0x11
        self.writes = 0

    def write(self, reg, v):
        self.writes += 1
        if reg == 0x2100:
            self.bright = v & 0x0F
        elif reg == 0x2101:
            self.objchr = (v & 7) << 13
        elif reg == 0x2102:
            self.oamaddr = (self.oamaddr & 0x200) | (v << 1)
        elif reg == 0x2103:
            self.oamaddr = ((v & 1) << 9) | (self.oamaddr & 0x1FE)
        elif reg == 0x2104:
            if self.oamaddr < 544:
                self.oam[self.oamaddr] = v
            self.oamaddr = (self.oamaddr + 1) % 544
        elif reg == 0x2107:
            self.bg1sc = (v & 0xFC) << 8
        elif reg == 0x210B:
            self.bg1chr = (v & 0x0F) << 12
        elif reg == 0x210D:
            self.hofs = ((v << 8) | self.ofs_latch) & 0x3FF
            self.ofs_latch = v
        elif reg == 0x210E:
            self.vofs = ((v << 8) | self.ofs_latch) & 0x3FF
            self.ofs_latch = v
        elif reg == 0x2115:
            self.vinc_high = (v & 0x80) != 0
        elif reg == 0x2116:
            self.vaddr = (self.vaddr & 0xFF00) | v
        elif reg == 0x2117:
            self.vaddr = (self.vaddr & 0x00FF) | (v << 8)
        elif reg == 0x2118:
            w = self.vaddr & 0x7FFF
            self.vram[w] = (self.vram[w] & 0xFF00) | v
            if not self.vinc_high:
                self.vaddr = (self.vaddr + 1) & 0xFFFF
        elif reg == 0x2119:
            w = self.vaddr & 0x7FFF
            self.vram[w] = (self.vram[w] & 0x00FF) | (v << 8)
            if self.vinc_high:
                self.vaddr = (self.vaddr + 1) & 0xFFFF
        elif reg == 0x2121:
            self.cgaddr = v
            self.cglatch = -1
        elif reg == 0x2122:
            if self.cglatch < 0:
                self.cglatch = v
            else:
                self.cgram[self.cgaddr] = ((v & 0x7F) << 8) | self.cglatch
                self.cgaddr = (self.cgaddr + 1) & 0xFF
                self.cglatch = -1
        elif reg == 0x212C:
            self.tm = v

    def tile_row(self, base, tile, row):
        # 4bpp: planes 0/1 in word (base + tile*16 + row), planes 2/3 at +8
        w = base + tile * 16 + row
        p01 = self.vram[w & 0x7FFF]
        p23 = self.vram[(w + 8) & 0x7FFF]
        out = [0] * 8
        for px in range(8):
            bit = 7 - px
            c = ((p01 >> bit) & 1) | (((p01 >> (8 + bit)) & 1) << 1)
            c |= (((p23 >> bit) & 1) << 2) | (((p23 >> (8 + bit)) & 1) << 3)
            out[px] = c
        return out

    def render(self, width, height):
        fb = [0] * (width * height)
        cache = {}
        if self.tm & 1:
            for y in range(height):
                sy = (y + self.vofs) & 0xFF
                trow = sy >> 3
                for tx in range(width // 8 + 1):
                    sx0 = tx * 8 + (self.hofs & 7)
                    col = ((tx + (self.hofs >> 3)) & 31)
                    entry = self.vram[(self.bg1sc + trow * 32 + col) & 0x7FFF]
                    tile = entry & 0x3FF
                    pal = (entry >> 10) & 7
                    row = sy & 7
                    if entry & 0x8000:
                        row = 7 - row
                    key = tile * 8 + row
                    pix = cache.get(key)
                    if pix is None:
                        pix = self.tile_row(self.bg1chr, tile, row)
                        cache[key] = pix
                    for px in range(8):
                        x = tx * 8 + px - (self.hofs & 7)
                        if x < 0 or x >= width:
                            continue
                        c = pix[7 - px] if entry & 0x4000 else pix[px]
                        if c:
                            fb[y * width + x] = self.cgram[pal * 16 + c]
                        else:
                            fb[y * width + x] = self.cgram[0]
        if self.tm & 0x10:
            for s in range(127, -1, -1):
                sx = self.oam[s * 4]
                sy = self.oam[s * 4 + 1]
                tile = self.oam[s * 4 + 2]
                attr = self.oam[s * 4 + 3]
                hi = (self.oam[512 + s // 4] >> ((s % 4) * 2)) & 1
                if hi:
                    sx -= 256
                if sy >= height or sx <= -8 or sx >= width:
                    continue
                pal = 8 + ((attr >> 1) & 7)
                for r in range(8):
                    y = sy + r
                    if y >= height:
                        break
                    row = 7 - r if attr & 0x80 else r
                    pix = self.tile_row(self.objchr, tile | ((attr & 1) << 8), row)
                    for px in range(8):
                        x = sx + px
                        if x < 0 or x >= width:
                            continue
                        c = pix[7 - px] if attr & 0x40 else pix[px]
                        if c:
                            fb[y * width + x] = self.cgram[pal * 16 + c]
        if self.bright < 15:
            for k in range(len(fb)):
                c = fb[k]
                r = (c & 31) * self.bright // 15
                g = ((c >> 5) & 31) * self.bright // 15
                b = ((c >> 10) & 31) * self.bright // 15
                fb[k] = r | (g << 5) | (b << 10)
        return fb

class CPU:
    def __init__(self, bus):
        self.bus = bus
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0x01FF
        self.d = 0
        self.db = 0
        self.pb = 0
        self.p = FM | FX | FI
        self.e = 1
        self.pc = bus.read(0xFFFC) | (bus.read(0xFFFD) << 8)
        self.steps = 0
        self.stopped = False
        self.waiting = False
        self.hist = {}

    # -- helpers
    def m8(self):
        return self.p & FM
    def x8(self):
        return self.p & FX
    def fetch(self):
        v = self.bus.read((self.pb << 16) | self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return v
    def fetch16(self):
        lo = self.fetch()
        return lo | (self.fetch() << 8)
    def rd8(self, a):
        return self.bus.read(a & 0xFFFFFF)
    def rd16(self, a):
        return self.bus.read(a & 0xFFFFFF) | (self.bus.read((a + 1) & 0xFFFFFF) << 8)
    def wr8(self, a, v):
        self.bus.write(a & 0xFFFFFF, v)
    def wr16(self, a, v):
        self.bus.write(a & 0xFFFFFF, v & 0xFF)
        self.bus.write((a + 1) & 0xFFFFFF, (v >> 8) & 0xFF)
    def push8(self, v):
        self.bus.write(self.sp, v)
        self.sp = (self.sp - 1) & 0xFFFF
        if self.e:
            self.sp = 0x0100 | (self.sp & 0xFF)
    def pull8(self):
        self.sp = (self.sp + 1) & 0xFFFF
        if self.e:
            self.sp = 0x0100 | (self.sp & 0xFF)
        return self.bus.read(self.sp)
    def push16(self, v):
        self.push8((v >> 8) & 0xFF)
        self.push8(v & 0xFF)
    def pull16(self):
        lo = self.pull8()
        return lo | (self.pull8() << 8)
    def flag(self, f, on):
        if on:
            self.p |= f
        else:
            self.p &= ~f & 0xFF
    def nz(self, v, wide):
        if wide:
            self.flag(FZ, (v & 0xFFFF) == 0)
            self.flag(FN, v & 0x8000)
        else:
            self.flag(FZ, (v & 0xFF) == 0)
            self.flag(FN, v & 0x80)
    def set_p(self, v):
        self.p = v & 0xFF
        if self.e:
            self.p |= FM | FX
        if self.p & FX:
            self.x &= 0xFF
            self.y &= 0xFF

    # -- effective address (24-bit), or -1 for immediate (value fetched by caller)
    def ea(self, mode):
        if mode == "dp":
            return (self.d + self.fetch()) & 0xFFFF
        if mode == "dpx":
            return (self.d + self.fetch() + self.x) & 0xFFFF
        if mode == "dpy":
            return (self.d + self.fetch() + self.y) & 0xFFFF
        if mode == "abs":
            return (self.db << 16) | self.fetch16()
        if mode == "abx":
            return ((self.db << 16) | self.fetch16()) + self.x
        if mode == "aby":
            return ((self.db << 16) | self.fetch16()) + self.y
        if mode == "long":
            lo = self.fetch16()
            return lo | (self.fetch() << 16)
        if mode == "longx":
            lo = self.fetch16()
            return (lo | (self.fetch() << 16)) + self.x
        if mode == "dpind":
            p = (self.d + self.fetch()) & 0xFFFF
            return (self.db << 16) | self.rd16(p)
        if mode == "dpindy":
            p = (self.d + self.fetch()) & 0xFFFF
            return ((self.db << 16) | self.rd16(p)) + self.y
        if mode == "dpindl":
            p = (self.d + self.fetch()) & 0xFFFF
            return self.rd16(p) | (self.rd8(p + 2) << 16)
        if mode == "dpindly":
            p = (self.d + self.fetch()) & 0xFFFF
            return (self.rd16(p) | (self.rd8(p + 2) << 16)) + self.y
        if mode == "dpxind":
            p = (self.d + self.fetch() + self.x) & 0xFFFF
            return (self.db << 16) | self.rd16(p)
        if mode == "sr":
            return (self.sp + self.fetch()) & 0xFFFF
        if mode == "sriy":
            p = (self.sp + self.fetch()) & 0xFFFF
            return ((self.db << 16) | self.rd16(p)) + self.y
        return -1

    def load(self, mode, wide):
        if mode == "imm" or mode == "immx":
            return self.fetch16() if wide else self.fetch()
        a = self.ea(mode)
        return self.rd16(a) if wide else self.rd8(a)

    def adc(self, v):
        wide = not self.m8()
        c = self.p & FC
        acc = self.a if wide else self.a & 0xFF
        if self.p & FD:
            digits = 4 if wide else 2
            r = 0
            carry = c
            for k in range(digits):
                d = ((acc >> (4 * k)) & 15) + ((v >> (4 * k)) & 15) + carry
                carry = 0
                if d > 9:
                    d -= 10
                    carry = 1
                r |= d << (4 * k)
            self.flag(FC, carry)
            self.flag(FV, 0)
        else:
            r = acc + v + c
            top = 0x8000 if wide else 0x80
            self.flag(FV, (~(acc ^ v) & (acc ^ r)) & top)
            self.flag(FC, r > (0xFFFF if wide else 0xFF))
            r &= 0xFFFF if wide else 0xFF
        self.nz(r, wide)
        self.a = r if wide else (self.a & 0xFF00) | r

    def sbc(self, v):
        wide = not self.m8()
        if self.p & FD:
            acc = self.a if wide else self.a & 0xFF
            digits = 4 if wide else 2
            borrow = 1 - (self.p & FC)
            r = 0
            for k in range(digits):
                d = ((acc >> (4 * k)) & 15) - ((v >> (4 * k)) & 15) - borrow
                borrow = 0
                if d < 0:
                    d += 10
                    borrow = 1
                r |= d << (4 * k)
            self.flag(FC, borrow == 0)
            self.nz(r, wide)
            self.a = r if wide else (self.a & 0xFF00) | r
            return
        self.adc(v ^ (0xFFFF if wide else 0xFF))

    def compare(self, reg, v, wide):
        mask = 0xFFFF if wide else 0xFF
        r = (reg & mask) - v
        self.flag(FC, r >= 0)
        self.nz(r & mask, wide)

    def rmw(self, mn, mode, wide):
        if mode == "acc":
            v = self.a if wide else self.a & 0xFF
            a = -1
        else:
            a = self.ea(mode)
            v = self.rd16(a) if wide else self.rd8(a)
        mask = 0xFFFF if wide else 0xFF
        top = 0x8000 if wide else 0x80
        c = self.p & FC
        if mn == "ASL":
            self.flag(FC, v & top)
            v = (v << 1) & mask
        elif mn == "LSR":
            self.flag(FC, v & 1)
            v = v >> 1
        elif mn == "ROL":
            self.flag(FC, v & top)
            v = ((v << 1) | c) & mask
        elif mn == "ROR":
            self.flag(FC, v & 1)
            v = (v >> 1) | (top if c else 0)
        elif mn == "INC":
            v = (v + 1) & mask
        elif mn == "DEC":
            v = (v - 1) & mask
        elif mn == "TSB":
            acc = self.a & mask
            self.flag(FZ, (acc & v) == 0)
            v = v | acc
        elif mn == "TRB":
            acc = self.a & mask
            self.flag(FZ, (acc & v) == 0)
            v = v & ~acc & mask
        if mn != "TSB" and mn != "TRB":
            self.nz(v, wide)
        if a < 0:
            self.a = v if wide else (self.a & 0xFF00) | v
        elif wide:
            self.wr16(a, v)
        else:
            self.wr8(a, v)

    def branch(self, cond):
        off = self.fetch()
        if off & 0x80:
            off -= 256
        if cond:
            self.pc = (self.pc + off) & 0xFFFF

    def step(self):
        op = self.fetch()
        ent = DECODE[op]
        mn = ent[0]
        mode = ent[1]
        self.steps += 1
        self.hist[mn] = self.hist.get(mn, 0) + 1
        wa = not self.m8()
        wx = not self.x8()
        if mn == "LDA":
            v = self.load(mode, wa)
            self.nz(v, wa)
            self.a = v if wa else (self.a & 0xFF00) | v
        elif mn == "LDX":
            self.x = self.load(mode, wx)
            self.nz(self.x, wx)
        elif mn == "LDY":
            self.y = self.load(mode, wx)
            self.nz(self.y, wx)
        elif mn == "STA":
            a = self.ea(mode)
            if wa:
                self.wr16(a, self.a)
            else:
                self.wr8(a, self.a)
        elif mn == "STX" or mn == "STY" or mn == "STZ":
            a = self.ea(mode)
            reg = self.x if mn == "STX" else (self.y if mn == "STY" else 0)
            wide = wx if mn != "STZ" else wa
            if wide:
                self.wr16(a, reg)
            else:
                self.wr8(a, reg)
        elif mn == "ADC":
            self.adc(self.load(mode, wa))
        elif mn == "SBC":
            self.sbc(self.load(mode, wa))
        elif mn == "AND" or mn == "ORA" or mn == "EOR":
            v = self.load(mode, wa)
            acc = self.a if wa else self.a & 0xFF
            if mn == "AND":
                r = acc & v
            elif mn == "ORA":
                r = acc | v
            else:
                r = acc ^ v
            self.nz(r, wa)
            self.a = r if wa else (self.a & 0xFF00) | r
        elif mn == "CMP":
            self.compare(self.a, self.load(mode, wa), wa)
        elif mn == "CPX":
            self.compare(self.x, self.load(mode, wx), wx)
        elif mn == "CPY":
            self.compare(self.y, self.load(mode, wx), wx)
        elif mn == "BIT":
            v = self.load(mode, wa)
            acc = self.a if wa else self.a & 0xFF
            self.flag(FZ, (acc & v) == 0)
            if mode != "imm":
                self.flag(FN, v & (0x8000 if wa else 0x80))
                self.flag(FV, v & (0x4000 if wa else 0x40))
        elif mn in ("ASL", "LSR", "ROL", "ROR", "INC", "DEC", "TSB", "TRB"):
            self.rmw(mn, mode, wa)
        elif mn == "INX" or mn == "DEX":
            self.x = (self.x + (1 if mn == "INX" else -1)) & (0xFFFF if wx else 0xFF)
            self.nz(self.x, wx)
        elif mn == "INY" or mn == "DEY":
            self.y = (self.y + (1 if mn == "INY" else -1)) & (0xFFFF if wx else 0xFF)
            self.nz(self.y, wx)
        elif mode == "rel":
            p = self.p
            conds = {"BPL": not (p & FN), "BMI": p & FN, "BVC": not (p & FV), "BVS": p & FV,
                     "BCC": not (p & FC), "BCS": p & FC, "BNE": not (p & FZ), "BEQ": p & FZ, "BRA": True}
            self.branch(conds[mn])
        elif mn == "BRL":
            off = self.fetch16()
            if off & 0x8000:
                off -= 0x10000
            self.pc = (self.pc + off) & 0xFFFF
        elif mn == "JMP" or mn == "JML":
            if mode == "abs":
                self.pc = self.fetch16()
            elif mode == "long":
                lo = self.fetch16()
                self.pb = self.fetch()
                self.pc = lo
            elif mode == "ind":
                self.pc = self.rd16(self.fetch16())
            elif mode == "indx":
                self.pc = self.rd16((self.pb << 16) | ((self.fetch16() + self.x) & 0xFFFF))
            else:
                p = self.fetch16()
                self.pc = self.rd16(p)
                self.pb = self.rd8(p + 2)
        elif mn == "JSR":
            if mode == "abs":
                t = self.fetch16()
            else:
                t = self.rd16((self.pb << 16) | ((self.fetch16() + self.x) & 0xFFFF))
            self.push16((self.pc - 1) & 0xFFFF)
            self.pc = t
        elif mn == "JSL":
            lo = self.fetch16()
            bank = self.fetch()
            self.push8(self.pb)
            self.push16((self.pc - 1) & 0xFFFF)
            self.pb = bank
            self.pc = lo
        elif mn == "RTS":
            self.pc = (self.pull16() + 1) & 0xFFFF
        elif mn == "RTL":
            self.pc = (self.pull16() + 1) & 0xFFFF
            self.pb = self.pull8()
        elif mn == "PHA":
            if wa:
                self.push16(self.a)
            else:
                self.push8(self.a & 0xFF)
        elif mn == "PLA":
            if wa:
                self.a = self.pull16()
            else:
                self.a = (self.a & 0xFF00) | self.pull8()
            self.nz(self.a, wa)
        elif mn == "PHX" or mn == "PHY":
            reg = self.x if mn == "PHX" else self.y
            if wx:
                self.push16(reg)
            else:
                self.push8(reg)
        elif mn == "PLX" or mn == "PLY":
            v = self.pull16() if wx else self.pull8()
            self.nz(v, wx)
            if mn == "PLX":
                self.x = v
            else:
                self.y = v
        elif mn == "PHP":
            self.push8(self.p)
        elif mn == "PLP":
            self.set_p(self.pull8())
        elif mn == "PHB":
            self.push8(self.db)
        elif mn == "PLB":
            self.db = self.pull8()
            self.nz(self.db, False)
        elif mn == "PHD":
            self.push16(self.d)
        elif mn == "PLD":
            self.d = self.pull16()
            self.nz(self.d, True)
        elif mn == "PHK":
            self.push8(self.pb)
        elif mn == "PEA":
            self.push16(self.fetch16())
        elif mn == "REP":
            self.set_p(self.p & ~self.fetch() & 0xFF)
        elif mn == "SEP":
            self.set_p(self.p | self.fetch())
        elif mn == "XCE":
            c = self.p & FC
            self.flag(FC, self.e)
            self.e = c
            if self.e:
                self.sp = 0x0100 | (self.sp & 0xFF)
            self.set_p(self.p)
        elif mn == "XBA":
            self.a = ((self.a & 0xFF) << 8) | (self.a >> 8)
            self.nz(self.a & 0xFF, False)
        elif mn in ("CLC", "SEC", "CLI", "SEI", "CLD", "SED", "CLV"):
            f = {"CLC": FC, "SEC": FC, "CLI": FI, "SEI": FI, "CLD": FD, "SED": FD, "CLV": FV}[mn]
            self.flag(f, mn[0] == "S")
        elif mn == "TAX" or mn == "TAY":
            v = self.a if wx else self.a & 0xFF
            self.nz(v, wx)
            if mn == "TAX":
                self.x = v
            else:
                self.y = v
        elif mn == "TXA" or mn == "TYA":
            v = self.x if mn == "TXA" else self.y
            self.a = v if wa else (self.a & 0xFF00) | (v & 0xFF)
            self.nz(self.a, wa)
        elif mn == "TXS":
            self.sp = self.x if not self.e else 0x0100 | (self.x & 0xFF)
        elif mn == "TSX":
            self.x = self.sp if wx else self.sp & 0xFF
            self.nz(self.x, wx)
        elif mn == "TCD":
            self.d = self.a
            self.nz(self.d, True)
        elif mn == "TDC":
            self.a = self.d
            self.nz(self.a, True)
        elif mn == "TCS":
            self.sp = self.a if not self.e else 0x0100 | (self.a & 0xFF)
        elif mn == "TSC":
            self.a = self.sp
            self.nz(self.a, True)
        elif mn == "TXY":
            self.y = self.x
            self.nz(self.y, wx)
        elif mn == "TYX":
            self.x = self.y
            self.nz(self.x, wx)
        elif mn == "MVN" or mn == "MVP":
            dst = self.fetch()
            src = self.fetch()
            self.db = dst
            step = 1 if mn == "MVN" else -1
            mask = 0xFFFF if wx else 0xFF
            while True:
                self.wr8((dst << 16) | self.y, self.rd8((src << 16) | self.x))
                self.x = (self.x + step) & mask
                self.y = (self.y + step) & mask
                self.a = (self.a - 1) & 0xFFFF
                if self.a == 0xFFFF:
                    break
        elif mn == "WAI":
            self.waiting = True
        elif mn == "STP":
            self.stopped = True
        elif mn == "NOP":
            pass
        else:
            self.stopped = True

# ---------------------------------------------------------------- program
def sine_table(n, amp):
    # integer sine via a rotation recurrence (identical in any language)
    out = []
    c = 1 << 14
    s = 0
    k = 1608   # ~ 2*pi/64 * 2**14
    for i in range(n):
        out.append(amp + (s * amp >> 14))
        c2 = c - (s * k >> 14)
        s = s + (c2 * k >> 14)
        c = c2
    return out

SINE = sine_table(64, 60)

PROGRAM = """
.org $8000
reset:
    sei
    clc
    xce                 ; native mode
    rep #$38            ; 16-bit A/X/Y, binary
.a16
.i16
    ldx #$1FF0
    txs
    lda #$0000
    tcd                 ; direct page = $0000
    phk
    plb                 ; data bank = program bank (0)

; ---- self tests, results at $7E0100.. (long addressing)
    jsl tests

; ---- build 16 tiles of 4bpp graphics in WRAM $7E2000 (32 bytes each)
    jsr make_tiles
; ---- palette: 256 entries via $2121/$2122
    jsr make_palette
; ---- tilemap 32x32 words in WRAM $7E4000, built with MVN from a 32-word row
    jsr make_tilemap
; ---- DMA tiles -> VRAM $1000 (words), map -> VRAM $0400, sprites reuse tiles
    sep #$20
.a8
    lda #$80
    sta $2115           ; increment after high byte
    rep #$20
.a16
    lda #$1000
    sta $2116
    lda #$2000
    ldx #$0200          ; 512 bytes = 16 tiles
    jsr dma_vram
    lda #$0400
    sta $2116
    lda #$4000
    ldx #$0800          ; 2 KB tilemap
    jsr dma_vram
    sep #$20
.a8
    lda #$04
    sta $2107           ; BG1 map at word $0400
    lda #$01
    sta $210B           ; BG1 chr at word $1000
    lda #$00
    sta $2101           ; OBJ chr at word $0000 -> but tiles are at $1000
    lda #$11
    sta $212C           ; BG1 + OBJ on main screen
    lda #$0F
    sta $2100
    rep #$20
.a16
    ; copy tiles also to VRAM $0000 for sprites
    lda #$0000
    sta $2116
    lda #$2000
    ldx #$0200
    jsr dma_vram

; ---- frame loop
    stz $20             ; frame counter (binary)
    stz $22             ; frame counter (BCD)
frame:
    jsr update_sprites
    sep #$20
.a8
    lda $20
    sta $210D           ; BG1HOFS low
    lda #$00
    sta $210D
    lda $20
    lsr a
    sta $210E           ; BG1VOFS low
    lda #$00
    sta $210E
    lda $20
    and #$0F
    ora #$08
    sta $2100           ; brightness 8..15
    rep #$20
.a16
    sed
    clc
    lda $22
    adc #$0001
    sta $22
    cld
    inc $20
    wai
    lda $20
    cmp #$0018
    bne frame
    stp

; ---------------------------------------------------------------
dma_vram:               ; A = source addr in bank $7E, X = size, dest preset
    sep #$20
.a8
    pha
    lda #$01
    sta $4300           ; mode 1: $2118/$2119
    lda #$18
    sta $4301
    pla
    rep #$20
.a16
    sta $4302
    sep #$20
.a8
    lda #$7E
    sta $4304
    rep #$20
.a16
    txa
    sta $4305
    sep #$20
.a8
    lda #$01
    sta $420B
    rep #$20
.a16
    rts

make_tiles:             ; tile t, row r: p0 = (t*17 + r*29) ^ $5A, p1 = rol(p0)^t,
                        ; p2 = p0 & p1 | r, p3 = (t & 8) ? $FF ^ p2 : p2 >> 1
    sep #$20
.a8
    ldx #$0000          ; byte offset
    stz $30             ; t
tile_loop:
    stz $31             ; r
row_loop:
    lda $30
    asl a
    asl a
    asl a
    asl a
    clc
    adc $30             ; t*17
    sta $32
    lda $31
    asl a
    asl a
    asl a
    asl a
    asl a               ; r*32
    sec
    sbc $31
    sbc $31
    sbc $31             ; r*29 (mod 256)
    clc
    adc $32
    eor #$5A
    sta $40             ; p0
    asl a
    adc #$00            ; rol through carry
    eor $30
    sta $41             ; p1
    and $40
    ora $31
    sta $42             ; p2
    lda $30
    and #$08
    beq p3_shift
    lda $42
    eor #$FF
    bra p3_done
p3_shift:
    lda $42
    lsr a
p3_done:
    sta $43             ; p3
    ; store: row r of tile t -> planes 0/1 at t*32 + r*2, planes 2/3 at +16
    rep #$20
.a16
    lda $30
    and #$00FF
    asl a
    asl a
    asl a
    asl a
    asl a
    sta $34
    lda $31
    and #$00FF
    asl a
    clc
    adc $34
    tax
    sep #$20
.a8
    lda $40
    sta @$7E2000,x
    lda $41
    sta @$7E2001,x
    lda $42
    sta @$7E2010,x
    lda $43
    sta @$7E2011,x
    inc $31
    lda $31
    cmp #$08
    bne row_loop
    inc $30
    lda $30
    cmp #$10
    beq tiles_done
    jmp tile_loop
tiles_done:
    rep #$20
.a16
    rts

make_palette:           ; colour i = r | g<<5 | b<<10 with r=i&31, g=(i*3)&31, b=(31-i)&31
    sep #$20
.a8
    stz $2121
    rep #$20
.a16
    ldx #$0000
pal_loop:
    txa
    and #$001F
    sta $50
    txa
    asl a
    clc
    adc $50
    txa
    sta $52
    asl a
    clc
    adc $52             ; i*3
    and #$001F
    asl a
    asl a
    asl a
    asl a
    asl a
    ora $50
    sta $50
    lda #$001F
    sec
    sbc $52
    and #$001F
    xba
    asl a
    asl a
    ora $50
    sep #$20
.a8
    sta $2122
    xba
    sta $2122
    rep #$20
.a16
    inx
    cpx #$0100
    bne pal_loop
    rts

make_tilemap:           ; row 0 computed, rows 1..31 copied with MVN then patched
    ldx #$0000
map_row0:
    txa
    lsr a
    and #$000F          ; tile = col/2 & 15
    sta $60
    txa
    lsr a
    lsr a
    lsr a
    and #$0007
    xba
    asl a
    asl a               ; palette (col/8 & 7) << 10
    ora $60
    sta @$7E4000,x
    inx
    inx
    cpx #$0040
    bne map_row0
    ; MVN: copy 31 rows of 64 bytes from row r to row r+1 (overlap, forward)
    lda #$07BF          ; 1984 - 1 bytes
    ldx #$4000
    ldy #$4040
    mvn $7E,$7E
    phk
    plb
    ; patch: every odd row gets h-flip, every 4th row tile += row
    ldy #$0000          ; row
patch_row:
    tya
    xba
    lsr a
    lsr a               ; row*64
    tax
    lda #$0020
    sta $62             ; 32 entries
patch_col:
    lda @$7E4000,x
    sta $64
    tya
    and #$0001
    beq no_flip
    lda $64
    ora #$4000
    sta $64
no_flip:
    tya
    and #$0003
    bne no_add
    tya
    clc
    adc $64
    and #$FC0F
    sta $64
no_add:
    lda $64
    sta @$7E4000,x
    inx
    inx
    dec $62
    bne patch_col
    iny
    cpy #$0020
    bne patch_row
    rts

update_sprites:         ; 12 sprites on a sine path, OAM via $2102/$2104
    sep #$20
.a8
    stz $2102
    stz $2103
    rep #$20
.a16
    ldy #$0000
spr_loop:
    tya
    asl a
    asl a
    clc
    adc $20             ; phase = sprite*4 + frame
    and #$003F
    tax
    lda sine,x
    and #$00FF
    sta $70             ; y
    tya
    asl a
    asl a
    asl a
    asl a
    clc
    adc #$0010
    clc
    adc $20
    and #$00FF
    sta $72             ; x
    sep #$20
.a8
    lda $72
    sta $2104
    lda $70
    sta $2104
    tya
    and #$0F
    sta $2104           ; tile
    tya
    and #$07
    asl a
    sta $74
    tya
    and #$03
    beq no_hf
    lda $74
    ora #$40
    sta $74
no_hf:
    lda $74
    sta $2104           ; attr: palette + hflip
    rep #$20
.a16
    iny
    cpy #$000C
    bne spr_loop
    ; hide the rest: y = 240
    sep #$20
.a8
hide_loop:
    lda #$00
    sta $2104
    lda #$F0
    sta $2104
    sta $2104
    sta $2104
    iny
    cpy #$0080
    bne hide_loop
    rep #$20
.a16
    rts

sine:
""" + "\n".join([".db " + ", ".join([str(v) for v in SINE[k:k + 16]]) for k in range(0, 64, 16)]) + """

.org $18000
tests:                  ; in bank 1, called with JSL; long stores to $7E0100..
    php
    phb
    rep #$30
.a16
.i16
    ; 16-bit BCD: 1999 + 0001 = 2000, carry clear; 9999 + 0002 = 0001 carry set
    sed
    clc
    lda #$1999
    adc #$0001
    sta @$7E0100
    lda #$9999
    adc #$0002
    sta @$7E0102
    lda #$0000
    rol a
    sta @$7E0104
    ; 16-bit BCD subtract 2000 - 0001 = 1999
    sec
    lda #$2000
    sbc #$0001
    sta @$7E0106
    cld
    ; signed overflow in 16 bits: $7FFF + 1 -> V set
    clc
    lda #$7FFF
    adc #$0001
    php
    sep #$20
.a8
    pla                 ; P is one byte: pull it with an 8-bit A
    rep #$20
.a16
    and #$00C3
    sta @$7E0108
    ; 8-bit mode keeps B: A=$12FF, sep, inc -> $1200, xba -> $0012
    lda #$12FF
    sep #$20
.a8
    inc a
    xba
    rep #$20
.a16
    sta @$7E010A
    ; stack-relative + (sr,s),y
    pea $BEEF
    pea $0200
    lda $03,s
    sta @$7E010C
    lda #$1234
    sta $0210
    ldy #$0010
    lda ($01,s),y
    sta @$7E010E
    pla
    pla
    ; [dp],y long indirect: pointer at $80 -> $7E0300, y=4
    lda #$0300
    sta $80
    sep #$20
.a8
    lda #$7E
    sta $82
    rep #$20
.a16
    lda #$CAFE
    sta @$7E0304
    ldy #$0004
    lda [$80],y
    sta @$7E0110
    ; MVP backwards overlapping copy: 8 bytes at $7E0400 -> $7E0402
    ldx #$0000
fill:
    txa
    sep #$20
.a8
    sta @$7E0400,x
    rep #$20
.a16
    inx
    cpx #$0008
    bne fill
    lda #$0007
    ldx #$0407
    ldy #$0409
    mvp $7E,$7E
    lda @$7E0400
    sta @$7E0112
    lda @$7E0408
    sta @$7E0114
    ; TSB/TRB on a word
    lda #$00F0
    sta $90
    lda #$0F0F
    tsb $90
    lda #$00FF
    trb $90
    lda $90
    sta @$7E0116
    ; 16x16 multiply by shift-add: 300 * 217 -> 32-bit at $7E0118
    stz $92
    stz $94
    lda #300
    sta $96
    stz $98
    lda #217
    sta $9A
mul:
    lsr $9A
    bcc mul_skip
    clc
    lda $92
    adc $96
    sta $92
    lda $94
    adc $98
    sta $94
mul_skip:
    asl $96
    rol $98
    lda $9A
    bne mul
    lda $92
    sta @$7E0118
    lda $94
    sta @$7E011A
    plb
    plp
    rtl

.org $FFFC
.dw reset
"""

image, labels = assemble(PROGRAM, 0x8000)
ROMSIZE = 0x10000
rom = [0] * ROMSIZE
for addr in image:
    bank = addr >> 16
    off = addr & 0xFFFF
    if off >= 0x8000:
        rom[((bank << 15) | (off - 0x8000)) & (ROMSIZE - 1)] = image[addr]
bus = Bus(rom)
cpu = CPU(bus)
print("rom bytes", len(image), "labels", len(labels), "reset", hex(cpu.pc), "tests", hex(labels["tests"]))

W = 256
H = 224
RAMP = " .:-=+*#%@"

def luma(c):
    return (c & 31) * 2 + ((c >> 5) & 31) * 5 + ((c >> 10) & 31)

def crc(fb):
    h = 2166136261
    for v in fb:
        h = ((h ^ (v & 0xFF)) * 16777619) % 4294967296
        h = ((h ^ (v >> 8)) * 16777619) % 4294967296
    return h

frames = 0
while not cpu.stopped and cpu.steps < 3000000:
    cpu.step()
    if cpu.waiting:
        cpu.waiting = False
        frames += 1
        if frames % 6 == 1 or frames == 24:
            fb = bus.ppu.render(W, H)
            print("frame", frames, "steps", cpu.steps, "hofs", bus.ppu.hofs, "vofs", bus.ppu.vofs, "bright", bus.ppu.bright, "crc", crc(fb))
            if frames == 1 or frames == 24:
                for y in range(0, H, 16):
                    print("".join([RAMP[min(9, luma(fb[y * W + x]) * 10 // 256)] for x in range(0, W, 4)]))

w = bus.wram
def w16(a):
    return w[a] | (w[a + 1] << 8)
print("stopped", cpu.stopped, "steps", cpu.steps, "frames", frames, "ppu writes", bus.ppu.writes)
print("bcd", hex(w16(0x100)), hex(w16(0x102)), w16(0x104), hex(w16(0x106)), "ovf-flags", hex(w16(0x108)))
print("xba", hex(w16(0x10A)), "sr", hex(w16(0x10C)), hex(w16(0x10E)), "[dp],y", hex(w16(0x110)))
print("mvp", [w[0x400 + k] for k in range(10)], hex(w16(0x112)), "tsb/trb", hex(w16(0x116)))
print("mul", w16(0x118) | (w16(0x11A) << 16), 300 * 217)
print("frame bcd", hex(w16(0x22)), "frame bin", w16(0x20), "dp", cpu.d, "db", cpu.db, "e", cpu.e, "p", hex(cpu.p))
print("vram", sum(bus.ppu.vram) % 1000003, "cgram", sum(bus.ppu.cgram), "oam", sum(bus.ppu.oam[:48]))
top = sorted(cpu.hist.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
print("top", " ".join([kv[0] + "=" + str(kv[1]) for kv in top]))
