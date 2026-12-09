# CHIP-8 emulator with its own assembler. Only programs written here (no ROMs).
# Exercises: bit ops, bytearray-like lists, dict-of-bound-method dispatch,
# label resolution, timers, XOR sprite drawing with collision, BCD, keypad.

FONT = [
    0xF0, 0x90, 0x90, 0x90, 0xF0, 0x20, 0x60, 0x20, 0x20, 0x70,
    0xF0, 0x10, 0xF0, 0x80, 0xF0, 0xF0, 0x10, 0xF0, 0x10, 0xF0,
    0x90, 0x90, 0xF0, 0x10, 0x10, 0xF0, 0x80, 0xF0, 0x10, 0xF0,
    0xF0, 0x80, 0xF0, 0x90, 0xF0, 0xF0, 0x10, 0x20, 0x40, 0x40,
    0xF0, 0x90, 0xF0, 0x90, 0xF0, 0xF0, 0x90, 0xF0, 0x10, 0xF0,
    0xF0, 0x90, 0xF0, 0x90, 0x90, 0xE0, 0x90, 0xE0, 0x90, 0xE0,
    0xF0, 0x80, 0x80, 0x80, 0xF0, 0xE0, 0x90, 0x90, 0x90, 0xE0,
    0xF0, 0x80, 0xF0, 0x80, 0xF0, 0xF0, 0x80, 0xF0, 0x80, 0x80,
]

def parse_num(t, labels):
    if t in labels:
        return labels[t]
    if t.startswith("0x"):
        return int(t[2:], 16)
    if t.startswith("#"):
        return int(t[1:], 16)
    return int(t)

def reg(t):
    assert t[0] == "v", "register expected: " + t
    return int(t[1:], 16)

def assemble(src):
    lines = []
    for raw in src.split("\n"):
        line = raw.split(";")[0].strip()
        if line:
            lines.append(line)
    labels = {}
    pc = 0x200
    for line in lines:
        if line.endswith(":"):
            labels[line[:-1]] = pc
        elif line.startswith("db "):
            pc += len(line[3:].split(","))
        else:
            pc += 2
    out = []
    for line in lines:
        if line.endswith(":"):
            continue
        if line.startswith("db "):
            for b in line[3:].split(","):
                out.append(parse_num(b.strip(), labels) & 0xFF)
            continue
        parts = line.replace(",", " ").split()
        op = parts[0]
        a = parts[1:]
        if op == "cls":
            w = 0x00E0
        elif op == "ret":
            w = 0x00EE
        elif op == "jp":
            if len(a) == 2:
                w = 0xB000 | parse_num(a[1], labels)
            else:
                w = 0x1000 | parse_num(a[0], labels)
        elif op == "call":
            w = 0x2000 | parse_num(a[0], labels)
        elif op == "se":
            if a[1][0] == "v":
                w = 0x5000 | (reg(a[0]) << 8) | (reg(a[1]) << 4)
            else:
                w = 0x3000 | (reg(a[0]) << 8) | parse_num(a[1], labels)
        elif op == "sne":
            if a[1][0] == "v":
                w = 0x9000 | (reg(a[0]) << 8) | (reg(a[1]) << 4)
            else:
                w = 0x4000 | (reg(a[0]) << 8) | parse_num(a[1], labels)
        elif op == "ld":
            d = a[0]
            s = a[1]
            if d == "i":
                w = 0xA000 | parse_num(s, labels)
            elif d == "dt":
                w = 0xF015 | (reg(s) << 8)
            elif d == "st":
                w = 0xF018 | (reg(s) << 8)
            elif d == "f":
                w = 0xF029 | (reg(s) << 8)
            elif d == "b":
                w = 0xF033 | (reg(s) << 8)
            elif d == "[i]":
                w = 0xF055 | (reg(s) << 8)
            elif s == "[i]":
                w = 0xF065 | (reg(d) << 8)
            elif s == "dt":
                w = 0xF007 | (reg(d) << 8)
            elif s == "k":
                w = 0xF00A | (reg(d) << 8)
            elif s[0] == "v":
                w = 0x8000 | (reg(d) << 8) | (reg(s) << 4)
            else:
                w = 0x6000 | (reg(d) << 8) | (parse_num(s, labels) & 0xFF)
        elif op == "add":
            if a[0] == "i":
                w = 0xF01E | (reg(a[1]) << 8)
            elif a[1][0] == "v":
                w = 0x8004 | (reg(a[0]) << 8) | (reg(a[1]) << 4)
            else:
                w = 0x7000 | (reg(a[0]) << 8) | (parse_num(a[1], labels) & 0xFF)
        elif op in ("or", "and", "xor", "sub", "shr", "subn", "shl"):
            code = {"or": 1, "and": 2, "xor": 3, "sub": 5, "shr": 6, "subn": 7, "shl": 0xE}[op]
            y = reg(a[1]) if len(a) > 1 else 0
            w = 0x8000 | (reg(a[0]) << 8) | (y << 4) | code
        elif op == "rnd":
            w = 0xC000 | (reg(a[0]) << 8) | parse_num(a[1], labels)
        elif op == "drw":
            w = 0xD000 | (reg(a[0]) << 8) | (reg(a[1]) << 4) | parse_num(a[2], labels)
        elif op == "skp":
            w = 0xE09E | (reg(a[0]) << 8)
        elif op == "sknp":
            w = 0xE0A1 | (reg(a[0]) << 8)
        else:
            raise_error = 1 // 0
        out.append((w >> 8) & 0xFF)
        out.append(w & 0xFF)
    return out, labels

class Chip8:
    def __init__(self, rom, seed):
        self.mem = [0] * 4096
        for i in range(len(FONT)):
            self.mem[0x50 + i] = FONT[i]
        for i in range(len(rom)):
            self.mem[0x200 + i] = rom[i]
        self.v = [0] * 16
        self.i = 0
        self.pc = 0x200
        self.stack = []
        self.dt = 0
        self.st = 0
        self.disp = [0] * (64 * 32)
        self.keys = [0] * 16
        self.waiting = -1
        self.seed = seed
        self.cycles = 0
        self.draws = 0
        self.beeps = 0
        self.halted = False
        self.ops = {
            0x0: self.op_0, 0x1: self.op_jp, 0x2: self.op_call, 0x3: self.op_se_imm,
            0x4: self.op_sne_imm, 0x5: self.op_se_reg, 0x6: self.op_ld_imm, 0x7: self.op_add_imm,
            0x8: self.op_alu, 0x9: self.op_sne_reg, 0xA: self.op_ld_i, 0xB: self.op_jp_v0,
            0xC: self.op_rnd, 0xD: self.op_drw, 0xE: self.op_key, 0xF: self.op_f,
        }
    def rand(self):
        self.seed = (self.seed * 1103515245 + 12345) % 2147483648
        return (self.seed >> 16) & 0xFF
    def step(self):
        if self.halted or self.waiting >= 0:
            return
        hi = self.mem[self.pc]
        lo = self.mem[self.pc + 1]
        w = (hi << 8) | lo
        self.pc += 2
        self.cycles += 1
        self.ops[hi >> 4](w, (w >> 8) & 0xF, (w >> 4) & 0xF, w & 0xFF)
    def op_0(self, w, x, y, nn):
        if w == 0x00E0:
            for k in range(len(self.disp)):
                self.disp[k] = 0
        elif w == 0x00EE:
            self.pc = self.stack.pop()
        else:
            self.halted = True
    def op_jp(self, w, x, y, nn):
        if (w & 0xFFF) == self.pc - 2:
            self.halted = True   # jump to self = halt
        self.pc = w & 0xFFF
    def op_call(self, w, x, y, nn):
        self.stack.append(self.pc)
        self.pc = w & 0xFFF
    def op_se_imm(self, w, x, y, nn):
        if self.v[x] == nn:
            self.pc += 2
    def op_sne_imm(self, w, x, y, nn):
        if self.v[x] != nn:
            self.pc += 2
    def op_se_reg(self, w, x, y, nn):
        if self.v[x] == self.v[y]:
            self.pc += 2
    def op_sne_reg(self, w, x, y, nn):
        if self.v[x] != self.v[y]:
            self.pc += 2
    def op_ld_imm(self, w, x, y, nn):
        self.v[x] = nn
    def op_add_imm(self, w, x, y, nn):
        self.v[x] = (self.v[x] + nn) & 0xFF
    def op_alu(self, w, x, y, nn):
        n = w & 0xF
        vx = self.v[x]
        vy = self.v[y]
        if n == 0:
            self.v[x] = vy
        elif n == 1:
            self.v[x] = vx | vy
        elif n == 2:
            self.v[x] = vx & vy
        elif n == 3:
            self.v[x] = vx ^ vy
        elif n == 4:
            r = vx + vy
            self.v[x] = r & 0xFF
            self.v[0xF] = 1 if r > 0xFF else 0
        elif n == 5:
            self.v[x] = (vx - vy) & 0xFF
            self.v[0xF] = 1 if vx >= vy else 0
        elif n == 6:
            self.v[x] = vx >> 1
            self.v[0xF] = vx & 1
        elif n == 7:
            self.v[x] = (vy - vx) & 0xFF
            self.v[0xF] = 1 if vy >= vx else 0
        elif n == 0xE:
            self.v[x] = (vx << 1) & 0xFF
            self.v[0xF] = (vx >> 7) & 1
    def op_ld_i(self, w, x, y, nn):
        self.i = w & 0xFFF
    def op_jp_v0(self, w, x, y, nn):
        self.pc = (w & 0xFFF) + self.v[0]
    def op_rnd(self, w, x, y, nn):
        self.v[x] = self.rand() & nn
    def op_drw(self, w, x, y, nn):
        n = w & 0xF
        px = self.v[x] % 64
        py = self.v[y] % 32
        self.v[0xF] = 0
        self.draws += 1
        for row in range(n):
            bits = self.mem[self.i + row]
            yy = py + row
            if yy >= 32:
                break
            for col in range(8):
                if bits & (0x80 >> col):
                    xx = px + col
                    if xx >= 64:
                        break
                    k = yy * 64 + xx
                    if self.disp[k]:
                        self.v[0xF] = 1
                    self.disp[k] ^= 1
    def op_key(self, w, x, y, nn):
        down = self.keys[self.v[x] & 0xF]
        if (nn == 0x9E and down) or (nn == 0xA1 and not down):
            self.pc += 2
    def op_f(self, w, x, y, nn):
        if nn == 0x07:
            self.v[x] = self.dt
        elif nn == 0x0A:
            self.waiting = x
        elif nn == 0x15:
            self.dt = self.v[x]
        elif nn == 0x18:
            self.st = self.v[x]
        elif nn == 0x1E:
            self.i = (self.i + self.v[x]) & 0xFFF
        elif nn == 0x29:
            self.i = 0x50 + (self.v[x] & 0xF) * 5
        elif nn == 0x33:
            vx = self.v[x]
            self.mem[self.i] = vx // 100
            self.mem[self.i + 1] = (vx // 10) % 10
            self.mem[self.i + 2] = vx % 10
        elif nn == 0x55:
            for k in range(x + 1):
                self.mem[self.i + k] = self.v[k]
        elif nn == 0x65:
            for k in range(x + 1):
                self.v[k] = self.mem[self.i + k]
    def press(self, k):
        self.keys[k] = 1
        if self.waiting >= 0:
            self.v[self.waiting] = k
            self.waiting = -1
    def release(self, k):
        self.keys[k] = 0
    def tick60(self):
        if self.dt > 0:
            self.dt -= 1
        if self.st > 0:
            self.st -= 1
            self.beeps += 1
    def screen(self):
        rows = []
        for y in range(0, 32, 2):
            row = ""
            for x in range(64):
                a = self.disp[y * 64 + x]
                b = self.disp[(y + 1) * 64 + x]
                row += " '.:"[a + 2 * b]
            rows.append(row.rstrip())
        return rows
    def checksum(self):
        h = 2166136261
        for k in range(0, len(self.disp), 8):
            byte = 0
            for b in range(8):
                byte = (byte << 1) | self.disp[k + b]
            h = ((h ^ byte) * 16777619) % 4294967296
        return h

FIB_BCD = """
; draw the first 12 Fibonacci numbers (mod 256) as 3 BCD digits each, in a grid
    cls
    ld v0, 0          ; a
    ld v1, 1          ; b
    ld v6, 0          ; count
    ld va, 1          ; x
    ld vb, 1          ; y
loop:
    ld i, scratch
    ld b, v0
    ld v2, [i]        ; v0..v2 <- hundreds, tens, ones (clobbers v0..v2)
    ld v3, v0
    ld v4, v1
    ld v5, v2
    ld f, v3
    drw va, vb, 5
    add va, 5
    ld f, v4
    drw va, vb, 5
    add va, 5
    ld f, v5
    drw va, vb, 5
    add va, 6
    ld i, save
    ld v1, [i]        ; restore a, b
    ld v2, v0
    add v2, v1        ; next = a + b (mod 256), VF = carry
    ld v0, v1
    ld v1, v2
    ld i, save
    ld [i], v1
    add v6, 1
    sne v6, 4
    call newline
    sne v6, 8
    call newline
    se v6, 12
    jp loop
    ld i, save
    ld v1, [i]
done:
    jp done
newline:
    ld va, 1
    add vb, 7
    ret
scratch:
    db 0, 0, 0
save:
    db 0, 1
"""

BOUNCE = """
; a 4x4 ball bouncing inside a box, with a wall it collides with; counts hits in v8
    cls
    ld i, wall
    ld v0, 30
    ld v1, 8
    drw v0, v1, 8
    ld v1, 16
    drw v0, v1, 8
    ld v2, 4          ; ball x
    ld v3, 3          ; ball y
    ld v4, 1          ; dx
    ld v5, 1          ; dy
    ld v8, 0
    ld v9, 0          ; frames
frame:
    ld i, ball
    drw v2, v3, 4     ; erase
    add v2, v4
    add v3, v5
    sne v2, 0
    ld v4, 1
    sne v2, 60
    ld v4, 255
    sne v3, 0
    ld v5, 1
    sne v3, 28
    ld v5, 255
    drw v2, v3, 4     ; draw
    se vf, 0
    call hit
    add v9, 1
    ld v7, 3
    ld dt, v7
wait:
    ld v7, dt
    se v7, 0
    jp wait
    sne v9, 150
    jp end
    jp frame
hit:
    add v8, 1
    ld v7, 2
    ld st, v7
    ld v7, 0
    subn v4, v7       ; dx = 0 - dx
    ret
end:
    jp end
ball:
    db 0x60, 0xF0, 0xF0, 0x60
wall:
    db 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80
"""

KEYS = """
; wait for keys, draw the pressed hex digit, shift a pattern, random sprites
    cls
    ld vc, 2
    ld vd, 2
again:
    ld v0, k
    ld f, v0
    drw vc, vd, 5
    add vc, 5
    ld v1, v0
    shl v1
    shr v1
    xor v1, v0
    add ve, v0
    sne vc, 62
    jp scatter
    jp again
scatter:
    ld v9, 0
more:
    rnd v2, 0x3F
    rnd v3, 0x1F
    rnd v4, 0x0F
    ld f, v4
    drw v2, v3, 5
    add v9, 1
    se v9, 40
    jp more
stop:
    jp stop
"""

def run(name, src, seed, cycles_per_frame, frames, key_script):
    rom, labels = assemble(src)
    cpu = Chip8(rom, seed)
    for f in range(frames):
        if f in key_script:
            ev = key_script[f]
            if ev[0] == "p":
                cpu.press(ev[1])
            else:
                cpu.release(ev[1])
        for c in range(cycles_per_frame):
            cpu.step()
        cpu.tick60()
        if cpu.halted:
            break
    print("==", name, "rom", len(rom), "labels", len(labels), "cycles", cpu.cycles, "draws", cpu.draws, "beeps", cpu.beeps, "halted", cpu.halted)
    print("v", " ".join([str(x) for x in cpu.v]), "i", cpu.i, "pc", cpu.pc, "sp", len(cpu.stack), "lit", sum(cpu.disp), "crc", cpu.checksum())
    for r in cpu.screen():
        if r:
            print("|" + r)
    return cpu

run("fib", FIB_BCD, 1, 20, 200, {})
b = run("bounce", BOUNCE, 2, 12, 600, {})
print("hits", b.v[8], "frames", b.v[9])
script = {}
for k in range(12):
    script[5 + k * 6] = ["p", (k * 7) % 16]
    script[8 + k * 6] = ["r", (k * 7) % 16]
kc = run("keys", KEYS, 99, 10, 200, script)
print("sum", kc.v[0xE], "waiting", kc.waiting)
