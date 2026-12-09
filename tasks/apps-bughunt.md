# Bugs found with complex test apps (2026-12-09)

**Status: notes only. No VM code changes until the up-to-date branch is known.**
The user's latest work may not be pushed yet; the last local fetch is 2026-12-02
and SSH to GitHub was timing out on 2026-12-09.

## Verify first on the up-to-date machine

The user suspects several of these are already fixed in commits made in the last
two days that are **not pushed yet** (home PC). Before anything else, on that
machine and branch:

```bash
git fetch origin test/complex-apps && git checkout origin/test/complex-apps -- tests/apps
# build zen (Debug/ASAN for the x* checks), then:
tests/apps/bugs/check.sh path/to/bin/zen
```

- `bNN_*.py` = bugs, `gNN_*.py` = gaps: FIXED when zen prints exactly what CPython prints.
- `xNN_*.py` = memory safety: OK only when zen stops with a clean `zen runtime error`
  (run with the ASAN/UBSan build to see sanitizer reports).
- The script also diffs every app `tests/apps/NN_*.py` against CPython.
- Update the tables below with the result and delete what is already fixed.

Baseline on `origin/geradores` (2026-12-09): 0 fixed / 14 open, x03 and x04 open;
apps SAME: 01, 09, 11, 12, 13, 15, 16, 17, 18, 19 (the rest differ only by bug 1
and/or tuple printing).

## Context — read first

- This branch (`test/complex-apps`) was started from `perf/selector-dispatch-string`
  (2026-09-08), 80 commits behind `origin/main`. That was a mistake: several
  "fixes" here duplicate work already on `main`. **Do not merge the code commits on
  this branch.** Only `tests/apps/*.py` and this file are worth keeping.
- Bugs are checked against `origin/geradores` (newest branch in the local fetch; it
  contains hash-string, python-normal, split-rapido, leve, plugins-linguagem,
  desempacotar; `subprocess` is separate). Built Debug (ASAN/UBSan) from a
  `git archive` export into the scratchpad, `ninja -j2`. Its `run_tests.sh`: 107/107.

## How the apps are checked

`tests/apps/NN_*.py` use the Python subset and must print the same as CPython:
`diff <(python3 f) <(zen f)`.

| app | what it exercises | on geradores |
|---|---|---|
| 01_lisp_interp | tokenizer, recursive parser, env chain, closures, TCO loop | identical |
| 02_physics2d | Vec operator overloading, spatial grid with tuple keys | differs (bug 1) |
| 03_graphs | heap, Dijkstra, BFS, topo sort, DSU, Tarjan | only tuple printing |
| 04_sudoku | backtracking, sets, nonlocal, permutations | only tuple printing |
| 05_text | strings, f-string specs, ciphers, RLE | only tuple printing |
| 06_pipelines | generators, decorators, closures, inheritance | bug 5 + tuple printing |
| 07_gc_world | GC stress through a workload (trees, cycles, churn) | only tuple printing |
| 08_raycaster | DDA raycaster, floor casting, sprites, doors (tuple-key dict), FNV checksum | differs (bug 1) |
| 09_sector_portals | Build-style sectors/portals, per-column clipping, near-plane clip, waypoint nav through 5 sectors, 600 frames | identical |
| 10_rpg_sim | value objects, __lt__ sort, class attrs, 3-level super(), generator turns | identical after working around gaps 7–10 (only tuple printing) |
| 11_stack_vm | lexer + Pratt parser + bytecode compiler + stack VM in the guest language (526k steps) | identical |
| 12_event_ui | event bus, closures in loops (late binding / default capture), nonlocal, stateful decorators, self-unsubscribing handlers, state machine | identical after working around bug 11 |
| 13_generators | recursive generators, infinite pipelines stopped early, round-robin of live generators, genexprs in builtins | identical |
| 14_strings_json | JSON encoder/decoder in the guest language, string methods, strings at the SSO/heap boundary (14–17 chars), f-string specs | identical after gaps 12–14 + bug 13 (only tuple printing) |
| 16_chip8 | CHIP-8 emulator + assembler: dict-of-bound-method dispatch, XOR sprites, BCD, timers, keypad; 3 own programs | identical |
| 17_mos6502 | 6502 emulator + 2-pass assembler: addressing modes, N/V/Z/C, decimal ADC/SBC, stack, JMP ($xxFF) bug; sieve, 16-bit mul, sort, BCD | identical after working around bug 14 |
| 18_snes | 65816 (M/X widths, banks, DP, XCE, MVN/MVP, 16-bit BCD, sr/[dp],y modes) + assembler with range checks + PPU mode 1 (4bpp bitplanes, CGRAM, OAM, scroll, brightness) + DMA; 24 frames | identical (2.9 s Debug) |
| 19_zx_spectrum | Z80 (main/CB/ED/DD/FD/DDCB, full flags, shadow regs, IM 1/IM 2) + assembler generated as the inverse of a disassembler (796 templates) + ULA screen/attrs/flash/border + 128K paging + AY regs; own font; 48K and 128K runs | identical after bug 14 (×2) and gap 16 (6.4 s Debug) |
| 15_numbers | float repr, round half-even, divmod/floor with negatives, modular pow, bit ops, fixed point, Mandelbrot checksum | identical (tuple printing avoided) |

## Open bugs on `origin/geradores`

### 1. Tuple dict/set keys are never found — high
```python
d = {}
d[(7, 3)] = 0.0
print(d[(7, 3)], (7, 3) in d)      # zen: None False   CPython: 0.0 True
```
Cause: tuples are `ObjArray`; arrays have `obj.hash == 0` and `objects_equal()`
compares them by identity (`memory.cpp`, `hash_value` VAL_OBJ: `h = v.as.obj->hash`).
Breaks every grid-keyed dict (`grid[(x, y)]`), common in games. Apps 02 and 08.
A measured fix existed on this branch (commit 7a4d806): content hash for arrays,
out-of-line slow path, +0.78% Ir on a str-key dict microbench.

### 2. Set/dict of instances is O(n²) — high (performance)
```python
class A: pass
s = set()
for i in range(20000): s.add(A())     # ~5 s Debug, 1.08 s Release
```
Same cause: every non-string object hashes to 0 → one bucket. Fix idea: identity
hash from the address (GC is non-moving), only when `hash == 0`.

### 3. `str.repeat(n)` heap overflow — high (memory safety)
```python
"ab".repeat(1073741825)
# UBSan: signed integer overflow: 1073741825 * 2 cannot be represented in type 'int'
# ASAN: requested allocation size 0xffffffff80000002
```
`invoke_string.inl:273` `int32_t new_len = str->length * n;` → `malloc(new_len)` +
memcpy of `n` copies, no NULL check. `s * n` (OP_MUL) already does it right.

### 4. `pad_left` / `pad_right` width — medium
`invoke_string.inl:315,339` `int32_t width = (int32_t)args[0].as.integer;` then
`malloc(width)` without NULL check: 2**32+5 becomes 5; 2**31-1 asks 2 GB unchecked.

### 5. Lambda default `k=k` in a comprehension takes the last value — high
```python
adders = [lambda x, k=k: x + k for k in range(5)]
print([f(10) for f in adders])     # zen: [14, 14, 14, 14, 14]   CPython: [10, 11, 12, 13, 14]
```
On `main`: compile error ("A lambda default must be a number, string, ..."); on
`geradores` it compiles but the default is not captured per lambda. Not investigated.

### 6. `struct.pack("<Q", x)` truncates to 32 bits — medium
```python
struct.unpack("<Q", struct.pack("<Q", 10**15))   # zen: (2764472320,)
```
`builtin_struct.cpp:206` `uint64_t v = (uint64_t)(unsigned)val.as.integer;`

### 11. `list.remove(x)` removes by INDEX, not by value — high (silent)
```python
xs = [10, 3, 5, 7]
xs.remove(3)
print(xs)            # zen: [10, 3, 5]   CPython: [10, 5, 7]
["a", "b"].remove("a")   # zen: "remove() expects 1 integer argument"
```
`invoke_array.inl` `arr_remove`: "arr.remove(idx) → remove at index". Same name as
Python's `list.remove(value)` with different semantics: any ported code that removes
ints is silently wrong. Found by 12_event_ui (`handlers.remove(fn)`).

### 13. Strings inside containers print without escaping — medium
```python
print(["a\nb", "q's", "t\tx", "back\\s"])
# zen: ['a<newline>b', 'q's', 't<TAB>x', 'back\s']
# CPython: ['a\nb', "q's", 't\tx', 'back\\s']
```
The container repr writes the raw characters: real newline/tab, single backslash,
and `'q's'` (not even a valid literal). Same for dict keys/values. Misleading in logs
and breaks anything that round-trips printed output.

### 14. Multi-line list/dict literal + postfix inside a block fails to compile — medium
```python
if 1:
    c = [1,
         2][0]          # also {...}["k"] and {...}.get("k")
    print(c)
# zen (main and geradores): [line 4] Error at '': Expected expression.
```
Only inside an indented block, only when the bracketed literal spans lines AND is
followed by `[...]` or `.attr`. Top level works; multi-line `(...)` and calls work.
Probably the NEWLINE/INDENT handling after the closing bracket. Found by 17_mos6502,
hit again twice in 19_zx_spectrum (decode tables written as `[...multi-line...][y]`).

### Not re-checked on geradores
- `str.replace` / `str.join` size in `int` (overflow → short malloc) on the old base;
  both rewritten on geradores — check there.
- `OP_ITER_ELEM` map branch scans nodes from 0 per index → O(n²) if `for k in d`
  uses it (old base).
- `array_sort_int` (public API, no callers) kept the pivot in `int32_t`.

## Already fixed on main/geradores (found again here, nothing to do)

`nonlocal c; c += 1`; `for a, _ in`; `a if c else b` evaluating `a` first;
`//` and `%` with int64 and `INT64_MIN // -1` SIGFPE; struct 'I'/'q' unpack; int
defaults in `def`; GC not marking `ObjFunc::source`; indices and slices with 2**32.

## Known gaps (not bugs, recorded only)

Tuples print as lists; `__repr__` (only `__str__`).

Found by 10_rpg_sim on geradores (original version kept in the scratchpad as
`10_rpg_sim_decorators.py`; the committed app works around them):

7. Class body fields must be literals: `registry = {}` → "A class body field must be a
   number, string, True, False or None."
8. Decorators on methods: `@property`, `@x.setter`, `@staticmethod`, `@classmethod` →
   "Expected method definition in class body." (plain `@deco` on functions works).
9. User `__hash__` / `__eq__` are ignored for dict/set keys:
   `P(1) in {P(1): "a"}` → False (`P(1) == P(1)` is True). Instances are keyed by
   identity (and, today, all hash to 0 — bug 2).
10. `yield t, e` (bare tuple) → "Expected '=' in multi-assign."; `yield (t, e)` works.

Found by 14_strings_json / 15_numbers:

11. (see bug 11 above — that one is a bug, not a gap)
12. `str.split(sep, maxsplit)` → "split() expects zero args or a string separator";
    `str.startswith(prefix, start)` → "starts_with() expects a string".
13. `str.expandtabs`, `str.encode` missing.
14. `json` module has `stringify`/`parse`, not `dumps`/`loads`; and `hasattr(module, name)`
    returns False even for existing functions (`hasattr(json, "stringify")`).
16. `match` is a hard keyword: `def match(...)` → "Expected function name." In Python it
    is a soft keyword (valid as a name). `case` and `type` work as names.
17. `sum([0.1] * 10)` → 0.9999999999999999; CPython ≥ 3.12 uses compensated summation
    and prints 1.0 (older CPython matched zen).

Checked OK on geradores (no action): f-string specs (`>5`, `^5`, `03d`, `.3f`, `,`,
`x`, `08b`, `.0%`, `+.2f`, `g`, `.2e`, `!r`, `=`), `%` formatting, `str.format`,
`format()`, partition/rpartition, title/swapcase/center/zfill/rjust, replace with
count, find with start.

## Next

Notes only, no VM changes. Run every app on CPython and on a geradores build
(`git archive origin/geradores | tar -x -C <scratch>/ger-src`, cmake Debug, `ninja -j2`).

Planned apps (user asked 2026-12-09), all with OWN programs/graphics, no ROMs/BIOS:
1. DONE `18_snes.py` — 65816 core (M/X 8/16-bit regs via REP/SEP, 24-bit banks, direct
   page, emulation mode XCE, MVN/MVP, new addressing modes) + an assembler with
   `.a8/.a16/.i8/.i16`, + PPU mode 1 subset (4bpp bitplane tiles, 15-bit CGRAM,
   OAM sprites, scroll, DMA WRAM→VRAM). Headless frames + checksums.
2. DONE `19_zx_spectrum.py` — Z80 core (main + CB/DD/ED/FD prefixes, flags incl.
   half-carry/parity, IX/IY+d), ULA screen 256×192 bitmap + 8×8 attributes + flash,
   48K first, then 128K paging + AY register model.
3. Later: 68000 (Neo Geo-style sprite video), random-program differential fuzzer,
   bytecode round-trip of all apps, complexity scaling (n/2n/4n) hunt.

When code changes are allowed again: confirm the current branch, branch from it,
re-run apps/snippets, one fix per commit with cachegrind numbers + regression test.
