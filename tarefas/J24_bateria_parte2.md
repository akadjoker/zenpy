# J24 (zenpy): test battery, part 2: native objects, the pack scripts, fuzzing and performance

Starts after J23 has been reviewed and merged into `main`. Branch `j24-bateria` from `origin/main` at that point. Work
in the original project folder `/media/projectos/projects/cpp/zenpy`. One agent (Sonnet). Claude reviews and merges.
Read Round 12 and Round 13 of `bugs.md` first. The separate build folders from J23 (`build-stress/`, `build-asan/`)
are used here too.

zenpy is not meant to be 100% CPython: it is a fast language for game engines, and speed comes first. Classify
differences the same way as in J23: Bug, By design, or Missing.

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

## 4. Performance with real scripts
Run `benchmark_vs_python.py` on the heaviest pack scripts. Use the ones that only need plain Python, or copies with
`anim` taken out. Keep the numbers in a file in git (for example `bench/packs_baseline.md`), so a change that makes
things slower can be seen.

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
