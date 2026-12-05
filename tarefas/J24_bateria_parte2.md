# J24 (zenpy): test battery, part 2: native objects, the pack scripts, fuzzing and performance

Starts after J23 has been reviewed and merged into `main`. Branch `j24-bateria` from `origin/main` at that point. Work
in the original project folder `/media/projectos/projects/cpp/zenpy`. One agent (Sonnet). Claude reviews and merges.
Read Round 12 and Round 13 of `bugs.md` first. The separate build folders from J23 (`build-stress/`, `build-asan/`)
are used here too.

zenpy should behave the way people who know Python expect, but it stays small, portable and fast: nothing that slows
the VM down or makes it big. The aim of this task is real bugs and edge cases: crashes, leaks, hangs, wrong values
without an error, a pack script that breaks. CPython is the reference for what a result should be; Lua 5.4 is the
reference for speed and memory. Classify differences as in J23: Bug, By design, or Missing.

## 1. Native objects freed by the GC
Tests in `tests/`, each one run normally, under stress GC and with ASAN:
- files opened without `close`, `with open` with an exception in the middle, reading and writing a closed file;
- native structs (`struct`), Images (`image`), modules with state (`random` with a seed, `json`, `os`);
- the same objects kept in lists, dicts, closures and class attributes, and freed in any order;
- thousands of iterations, so the GC runs many times.
Also look at `tests/test_embedding`: a host that registers native types and leaves them to the GC.

## 2. The pack and example scripts as a battery
- `bin/zen --check` (compile only) on the `.py` files under `/media/projectos/projects/cpp/kinetix2d-games/packs/**`
  (696 files today) and `/media/projectos/projects/cpp/iGUI-projects/animator/examples/scripts/`. Read only: never
  write anything inside `kinetix2d-games/`.
- Add a script `tools/check_corpus.sh` (or `.py`) that does this and reports how many compile. Every file that fails
  to compile but should compile (CPython compiles it with `python3 -m py_compile`) is a finding.
- Run the scripts that use plain Python only (no `anim`, no host modules) through `tools/diff_cpython.py` as well.

## 3. Fuzzing the compiler with ASAN
The harness is in `tests/fuzz` (`ZEN_BUILD_FUZZ=ON`, libFuzzer). Seed it with the scripts in `tests/` and
`tests/diff/`, and give it a dictionary of Python keywords. Fuzz for at least 30 minutes. Focus on registers, nested
`try`/`with`/`except` and nested functions. Minimise every crash with `-minimize_crash`, add it to Round 14 and keep it
in `tests/fuzz/crashes/`.

## 4. Performance: zen against CPython and Lua
- Run `benchmark_vs_python.py` on the heaviest pack scripts. Use the ones that only need plain Python, or copies with
  `anim` taken out.
- Lua 5.4.8 is installed (`/usr/local/bin/lua`). Write the same programs in Lua under `bench/lua/` (the same algorithm,
  idiomatic in each language, no tricks in one only): loops and arithmetic, function calls and recursion, table/dict and
  list work, strings and concatenation, objects (class vs table with metatable), closures, an allocation-heavy one that
  makes the GC work, and two or three taken from pack scripts. Each prints a check value that must match across the
  three.
- One script `bench/run_vs.sh` runs zen (release), python3 and lua: best of 5 wall time and peak memory (`VmHWM`), only
  with the load below 4. Also note the binary sizes (`bin/zen` stripped, `lua`, `python3` plus its libs).
- Keep the table in git (`bench/vs_python_lua.md`), so a change that makes things slower can be seen. Every case where
  zen is slower than Lua is a finding (menor), with the likely place in the code.

## Findings
Add **"Round 14 — the battery, part 2"** to `bugs.md`, in the same format as Round 13: minimal script, zen vs CPython
output, the likely place in the code, and GRAVE or menor. Nothing is fixed in this task.

## Rules
Same as J23:
- Never work around a failure silently.
- Build only what changed.
- `git add` by file name only. Commit messages in Portuguese without accents.
- Push the branch, do not merge.

At the end, fill in "Falhas encontradas" and "Onde ficou", with numbers.

## Falhas encontradas

## Onde ficou
