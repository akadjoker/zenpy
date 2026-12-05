# J27 (zenpy): memtrack behind a build option, for one test

Start after J23, J24 and J25 are merged, from `main`, branch `j27-memtrack`. One agent (Sonnet). Claude reviews and
merges. Work in `/media/projectos/projects/cpp/zenpy` only.

## Why
ASan sees memory nobody owns. A VM that runs for hours leaks memory that is owned and never let go: interned strings,
caches, dicts kept alive by a frame. memtrack says, per call site, how many live bytes there are and how much they
grew between two moments.

## Source
Copy from `/media/projectos/projects/cpp/iGUI-projects/zenWebView/deps/zenhtml` at `f01438b` (read only, change
nothing there):
- `tools/memtrack/memtrack.hpp`, `tools/memtrack/memtrack.cpp` -> `tools/memtrack/`;
- `tests/test_memtrack.cpp` -> `tests/cpp/test_memtrack.cpp`;
- how it is wired: `CMakeLists.txt` lines 25-55 and 146-170 there; the design in `plans/memtrack-1.md`.
If zenc already has its ported copy (`/media/projectos/projects/cpp/zenc/tools/memtrack`, task Z3), start from that one.

## What to do
1. **No std.** Port the copy:
   - `std::atomic` -> `__atomic_*` builtins;
   - `std::string`, `std::unordered_map`, `std::vector`, `<algorithm>` -> mmap'd arrays and plain C (nothing in the
     tracker may call malloc);
   - `std::bad_alloc` / `new_handler` -> abort (no exceptions);
   - only what the language forces for the `operator new` / `delete` signatures stays (`std::nothrow_t`,
     `std::align_val_t` from `<new>`).
   - Rename to `ZEN_MEMTRACK`; drop zenhtml / zwv names.
2. **Build option** `ZEN_MEMTRACK` (OFF). OFF: nothing compiled or linked, `MEMTRACK_SCOPE` empty, zero cost (run
   `tools/speed_gate.sh` once to prove it). ON: defines `ZEN_MEMTRACK=1` and gives `zen_memtrack_link(target)`.
   FATAL_ERROR if combined with `ZEN_SANITIZE` in Debug, or not Linux + glibc + GCC/Clang.
3. **One test that uses it**, `test_growth` in `tests/cpp` (only in the memtrack build): one VM runs a script 1000
   times that builds and drops lists, dicts, strings, closures, classes with cycles and caught exceptions, with a
   collect each round; snapshot after round 10 and after round 1000; fail if live bytes grew more than a few KiB; on
   failure print the top 10 sites. Scopes: `compiler`, `vm`, `gc`. Every growth found is a finding: into `bugs.md`
   and "Falhas encontradas", not fixed in this task.
4. `test_memtrack` (the tracker's own tests) passes in the memtrack build.
5. The normal and ASan builds are unchanged and still pass.

## Rules
- Code comments: almost none, in English, only where something critical is not obvious from the code. No Portuguese
  anywhere in code. Strip the copied file headers to one line saying where it came from.
- No Co-Authored-By or any Claude attribution in commits.
- No std (except point 1), no exceptions, no RTTI.
- Build only what changed (`nice -n 19`, `-j4`), never while another `speed_gate` or the J22 recording runs.
- `git add` by file name only. Commit messages in Portuguese without accents. Push the branch, do not merge.
- Commit only finished chunks (a step that builds and passes its tests), never just to record progress. Keep a running
  log in `tarefas/J27/log.md` (done, found, next), updated as you go: a new window resumes from it. At about 80% of
  your context, update the log and stop; commit the log then (with the chunk, if one is finished) and push.
- Nothing worked around in silence: anything that fails goes into "Falhas encontradas".

## Falhas encontradas

## Onde ficou
