# J36 (zenpy): stress the VM the way games do, not with more unit tests

Branch `j36-jogos` from `origin/main` after J35 is merged. Work in `/media/projectos/projects/cpp/zenpy`. One agent.
Claude reviews and merges. The user, 2026-12-06: "vamos ter que ser criativos a stressar as duas VMs da forma que os
jogos fazem; criar baterias de testes já mostrou que não faz nada". The holes zenpy had were found by the animator
running real scripts for hours, not by tests. So this task runs real game code, for many frames, under both CPython
and zenpy, and compares the state of the game.

## 0. First: what J35 left open (fix each with its test before section 1)
Found by Claude reviewing J35 or listed open in `bugs.md`. Each fix stays on a slow path; if one costs speed in
`tools/speed_gate.sh`, leave it open in `bugs.md` with the measured cost, as 134 and 139 are.
- `dict(zip(keys))` (items of length 1): CPython raises `ValueError` (`dictionary update sequence element #0 has
  length 1; 2 is required`), zenpy `TypeError`. `TypeError` only when the item is not a sequence. Mutant
  `missing_arg_class` seed 772 of `GATE_START=700000 tools/fuzz/gate.sh`.
- `s |= t`, `s -= t`, `s &= t`, `s ^= t` inside `for x in s:` change the set in place (J35) but do not raise
  `RuntimeError: set changed size during iteration` the way `s.add()` does.
- No new branch on a hot path: the 1% gate does not see costs that add up task after task.
  - bugs.md 133 (`v[f()] = g()` evaluates `f()` first): only if the bytecode for `v[i] = expr` does not grow; otherwise
    open, with the instruction count.
  - 136 (extra arguments to `str`/`list`/`dict`/`set` methods are ignored): only where a method already checks its argument
    count (`< n` becomes `!= n`); a method with no check stays open.
  - 135 (`obj.wrong_name(f())` calls `f()` first) and 138 (`zip` builds the pairs up front) stay open: the fix would touch
    every method call and every zip loop.
- After the fixes, run `GATE_START=700000 tools/fuzz/gate.sh` too (a seed range the generator was not tuned on): 0 found.

## 1. A fake engine in pure Python: the 201 prisma3d game scripts run for thousands of frames
J34 ran the game scripts only at module level; the per-frame method bodies never ran. The scripts are Godot-shaped:
`class X(Node)`, `self.get_node(...)`, `self.get_tree()`, `Vec3`/`Vec2`, `position`/`rotation`, `delta`, `raycast`,
`queue_free`, signals, `load`, `play_sound` (counts measured by Claude: `delta` 1382, `Vec3` 1110, `get_node` 574).
- `tools/fakeengine/` (pure Python, runs the same under CPython and zenpy): `Node` with a tree, groups, `get_node`
  by path, `queue_free` at the end of the frame, signals; `Vec3`/`Vec2` with the operators the scripts use; `Input`
  driven by a seeded monkey (random presses and holds, plus scripted sequences: run, jump, shoot, pause);
  `raycast` against a deterministic world of boxes; `load` returning stub resources; sounds counted, not played.
  Read the prisma3d bindings (`/media/projectos/projects/cpp/prisma3d`, read only) to match names and signatures;
  only what the scripts call.
- Each game's scene is built from its scene file (or, when that is too hard, from the nodes its scripts reference),
  then 3000 frames at a fixed `delta`, a hash of every script object's state every 100 frames. CPython and zenpy
  must print the same hashes; zenpy also through `.zbc` and the GC stress binary on a shorter run.
- A difference is reduced (J35's reducer, or by hand down to the method) to a test in `tests/` with its fix. A
  script that is wrong for CPython too is listed, not fixed (prisma3d-games is read only).

## 2. Games written the way people and models write them
Write 8 small but complete games in plain Python on the fake engine, 200-500 lines each, genres not titles: a
shooter with bullet pools and waves, a platformer on a tile map, a roguelike with a generated dungeon, A* and
items in dicts, a strategy game with 2000 units and a spatial grid, a card game heavy on strings, dicts and sorting,
a fighting game state machine with frame data and a **rollback** (snapshot the state with `copy`/dicts, restore 8
frames back, resimulate, every frame), a racer with splines and `math`, a city builder with a save/load to JSON
every 500 frames. Each runs 20 000 frames with the monkey, hashes every 1000, CPython = zenpy.

## 3. What games feel and tests do not
- **Frame time.** Time of every frame in zenpy release: report median, p99 and worst after warm-up for every game
  of sections 1 and 2. A frame above 3x the median is a stutter: find what made it (a GC cycle, a dict resize, a
  string build) and fix the cause or write it down with numbers. GC pauses are what a player notices.
- **Long sessions.** Two games of section 2 run 1 000 000 frames: memory at the end within 5% of the middle.
- **Chaos.** In the same run: spawn and destroy 5000 nodes in one frame, reload a script module mid-game, raise an
  exception in an `update` every 500 frames (the engine catches it and goes on), a recursion 900 deep. No crash,
  no leak, the same hashes as CPython where CPython survives.

## Rules
- J35's `tools/fuzz/gate.sh`, both corpora, release, `--bytecode`, ASAN and the GC stress run (alone) at the end.
- `tools/speed_gate.sh main` under 1% in instructions per program, and in the report also against ee87e0e (cumulative
  since J34: `git checkout ee87e0e && tools/speed_gate.sh --record`, then back) (the numbers of main 123751d are already recorded in
  `build_release/speed_gate/`; for another base: `git checkout <base> && tools/speed_gate.sh --record`, then back); a game of section 2 that is slower than Lua's twin by
  more than 1.5x goes in the report with its profile (no Lua twins needed except for the two slowest).
- No `std` in new C++ code. Code comments: almost none, in English. No new build folders, no copies, no worktrees.
  prisma3d, prisma3d-games and kinetix2d-games are read only. No subagents that build or run suites.
- Every build, test and measured run under `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.
- No Co-Authored-By or any Claude attribution in commits. `git add` by file name only. Push after every commit; do not merge.
- Keep `tarefas/J36/log.md`; report in Portuguese in `tarefas/J36/report.md`.
