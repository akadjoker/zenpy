# J31 addendum: what the games actually run (Claude, 2026-12-06)

Source: the 187 game scripts of `/media/projectos/projects/cpp/prisma3d-games/*/assets/scripts/` (33 744 lines,
19 games), parsed with `ast`; per-frame = the bodies of `_process`, `_physics_process`, `update` and the like (182
functions). Bytecode from `zen --dis-only prisma-fps/assets/scripts/enemy.py`.

## What a frame does (share of the operations in per-frame functions)
| operation | share |
|---|---:|
| `self.attr` load | 24.7% |
| `other.attr` load (`v.x`, `player.global_position`, `self._dir.z`) | 14.4% |
| `self.attr` store | 6.5% |
| `+`, `*`, `-` | 17.1% |
| `self.method()` | 5.7% |
| `obj.method()` (engine objects) | 3.8% |
| `math.*` (max, abs, min, clamp, sin, cos, degrees, atan2, sqrt, hypot) | 3.5% |
| plain function calls (`keyboard_check`, `hud_text`, `raycast`) | 3.2% |
| compare with a constant (`> 0.0`, `<= 0.0`, `== "idle"`, `== None`) | ~6% |
| `str()` / `round()` for the HUD, every frame | 2.0% |
| `Vec3(...)`, `Color(...)` | 1.9% |
| `for` loops (range or collection) | 0.4% |
| `%` / `//` by a constant | 0.1% (8 by a power of two in all the games) |

Games do short straight-line code per entity per frame. Long loops, recursion and integer division are rare.
`calls.py` (fib/ack) and `loops.py` do not look like this. `objects.py` is the closest.

## What the bytecode shows (enemy.py, `_physics_process`, `move`)
1. **Compare with a constant goes through a register:** `x <= 0.0` is `LOADK` + `LEJMPIFNOT`; `self._state == "dead"`
   is `GETFIELD_IDX` + `LOADK` + `EQJMPIFNOT`. `x != 0.0` inside `and`/`or` becomes `LOADK`, `EQ`, `NOT`, `JMPIF` (4 ops),
   and the result of a boolean expression assigned to a local is moved twice (`MOVE R6 = R10`, `MOVE R2 = R6`).
   Wanted: compare-with-constant-and-jump opcodes (`EQK`/`LTK`/`LEK`... with the jump), `!=` as one compare, and
   `and`/`or` results targeted into their final register.
2. **`math.f(...)`** is `GETGLOBAL math` + `INVOKE` through the generic module path (the dict-method switch J30 saw),
   and `math.degrees(math.atan2(...))` loads `math` twice. Wanted: a direct native call for a module function with a
   guard that the global still holds that module (one compare), and `MOVE`-free argument setup.
3. **`v.x` on a `Vec3`** is a generic `GETFIELD` by name (`K[1]`), and `Vec3` is already an inline value
   (`VAL_VEC3`). Wanted: a fast path or opcode for `.x/.y/.z` on vector values.
4. **`Vec3(a, b, c)`** is `CALLGLOBAL` to a native through the general call path. Wanted: build the inline value
   without a call frame.
5. **`str()` of numbers for the HUD every frame:** each one creates and interns a string. Measure it in the frame
   benchmark below before deciding.

## Benchmark to add first: `bench/py/game_frame.py` (+ `bench/lua/game_frame.lua`)
Shaped on `Enemy._physics_process` / `move`: 500 entities, 2000 frames. Each entity has ~30 attributes, a string
state compared with literals in an `if/elif` chain, timers updated with `math.max(t - dt, 0.0)`, a direction `Vec3`
read by `.x/.z`, `math.atan2`/`math.degrees`/`math.hypot`, `self.method()` calls (3-5 per frame), a new `Vec3` every
frame, and one `str(round(x))` per entity per frame. The Lua twin uses tables with a metatable and string states. It
goes into `bench/run_vs.sh` and the speed gate, and it is the first target of J31 next to `calls`.
