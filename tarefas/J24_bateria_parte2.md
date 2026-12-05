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

**34 achados em `bugs.md`, "Round 14 — the battery, part 2", do 59 ao 92: 18 GRAVE e 16 menor. Nada foi corrigido.**

GRAVE:
- 59 `struct.unpack_from` / `pack_into` com offset perto de 2^31: SIGSEGV.
- 60 `struct` corta valores fora do intervalo (`Q` 2^40 -> 0) e contagens, sem erro.
- 61 `Signal` sem o `__init__` ou com `_listeners` trocado: SIGSEGV.
- 62 `json.loads` muito aninhado: SIGSEGV.
- 63 `json.loads` corta números com mais de 63 caracteres.
- 64 `json.dumps` escreve as chaves float de outra forma (`2.0` -> `"2"`).
- 65 os nativos ignoram argumentos por nome (`open(p, mode="w")` abre em leitura).
- 66 escrever num ficheiro aberto em leitura dá 0 sem erro.
- 67 um NUL num caminho corta o caminho.
- 68 campos de structs nativas sem verificação de tipo (host).
- 69 mais de 32 valores por omissão: escrita fora da pilha do compilador.
- 70 erro de sintaxe depois de funções com valores por omissão: o compilador rebenta.
- 71 duas instruções na mesma linha sem separador são aceites.
- 72 um byte NUL no ficheiro fonte acaba o programa sem erro.
- 73 operadores de bits sobre floats.
- 74 `int(1e300 / nan / inf)` dá `-9223372036854775808`.
- 75 um float onde se pede um inteiro é aceite.
- 84 `=` aceite como valor (`if x = 5:`); com atributo ou índice lê um registo nunca escrito (SIGSEGV no ASAN).

Menor: 76 (ficheiros por fechar esgotam os descritores), 77, 78, 79, 80, 81, 82, 83 (16 ferramentas dos packs não
compilam), 85 (harness de fuzz), 86 a 91 (mais lento do que o Lua: `loops` 1,22, `calls` 1,09, `closures` 1,10,
`pack_tiles` 1,45, `pack_field` 1,36, `strings` 1,48, `alloc` 1,32) e 92 (`benchmark_vs_python.py`).

Números:
- Objectos nativos e GC: nenhum uso depois de libertado nem fuga.
- Corpus: 712 ficheiros, 696 compilam, 16 só no CPython (ferramentas), 0 crashes, 0 tempos esgotados.
- Fuzz: cerca de 61 minutos de relógio, 4,9 milhões de execuções, 56 artefactos de crash, todos explicados (69, 70,
  73/74, 84); nenhum encravamento do compilador.
- Desempenho: 2 a 4 vezes mais rápido do que o CPython (strings: 2,3 vezes mais lento); contra o Lua ganha em
  `objects` e `tables` e perde nos outros sete.

## Onde ficou

### Fim (2026-12-05)

As quatro secções estão feitas, no ramo `j24-bateria` (não junto). Antes do último commit: suite 149 de 149 no release e
149 de 149 no `bin/zen` (ASAN+UBSan).

**Não verificado / de fora:**
- `tests/92_in_instance_gc.py` no build com stress GC + ASAN + arena em `malloc`: morto à mão ao fim de 8 minutos.
- Os scripts dos packs que precisam do `anim` não correram; o diferencial sobre os 674 só em Python puro é um sinal
  fraco (nenhum escreve nada por si).
- `test_host_output` não existe nos builds por omissão (`ZEN_HOST_OUTPUT` desligado).
- Os locais prováveis dos achados de desempenho (86 a 91) não vêm de um perfil (`perf` não autorizado na máquina).
- As medições tinham outra sessão com um benchmark de um processo a correr na máquina (carga 1,9 a 2,9).
- O `test_gc_native` e a parte das structs nativas do host (68) foram vistos com programas de teste; o animator não foi
  tocado.

**Como correr o que ficou:** `tools/check_corpus.py --list`; `bench/run_vs.sh build_release/bin/zen`; o fuzz como está
descrito no achado 85, dentro de `bwrap`.

### Handoff 1 (2026-12-05 ~12:00, written at 66% context). Read this first.

**Done**
- J28 closed on the user's answer ("accept both, use the recommended fix, merge J28, then start J24"): `3b9274b`
  (`t += (literal,)` emits plain `OP_ADD`, `add_aug_opcode` in `compiler_expressions.cpp`, test
  `tests/119_tuple_literal_iadd.py`), merged into `main` with `--no-ff` as `c62ea0f` and pushed. Before the merge, each
  under a memory cap: release 147/147, ASAN+UBSan (`bin/zen`) 147/147, `test_embedding` under stress GC 308/308,
  tests 117-119 under stress GC equal to release, 119 equal via `.zbc`, `tests/diff` corpus same 1219 / diff 113 /
  zen-compile 49 / zen-runtime 67 / cascade 23 / py-error 1. Speed gate not rerun (compile-time change only).
- `build_release`, `build` and `build-stress` are built from that code. `build-asan`, `build-stress-asan` were not
  rebuilt.
- J24: branch `j24-bateria` created from `origin/main` (`c62ea0f`). Read: this task, `bugs.md` Rounds 12 and 13, the
  J23 rules and run recipes. **No J24 section is started; nothing of J24 was run or written.**

**To do, in this order**
1. Section 3 first, so the 30+ minutes of fuzzing run in the background. New build folder (`build-fuzz/`, covered by
   `.gitignore`), `-DZEN_BUILD_FUZZ=ON -DCMAKE_CXX_COMPILER=clang++`, a new `-DZEN_BIN_DIR` inside it (`bin/fuzz_zen`
   is old, from September). Read `tests/fuzz/CMakeLists.txt` and `fuzz_compile_run.cpp` first: the harness **runs**
   the script with `zen_lib_base` and no sandbox, so a mutated seed can `open()` and write real files. Run it inside
   `bwrap` (installed) with everything read only except a corpus/crash folder in the scratchpad, no network, and a
   memory cap (`-rss_limit_mb` plus the cgroup).
2. Section 1 (native objects and the GC): tests numbered from `tests/120_`. `ZEN_MODULE_IMAGE` is OFF in every build
   folder (it needs `ZEN_PLATFORM_DIR`).
3. Section 2: `tools/check_corpus.sh`. Do **not** use `python3 -m py_compile` on the packs: it writes `__pycache__`
   inside `kinetix2d-games/`. Use `compile()` from `python3 -I`. Run pack scripts through `tools/diff_cpython.py` only
   on copies in the scratchpad, inside `bwrap` (they may write files). J23 counted 696 files in `packs/`, 38 of them
   CPython tools.
4. Section 4 last: benchmarks only with load below 4 and never during a build or the fuzzer. `bench/run_vs.sh`,
   `bench/lua/`, `bench/vs_python_lua.md`. Release binary: `build_release/bin/zen` (`bin/zen` is Debug with ASAN).
5. Findings: "Round 14 — the battery, part 2" in `bugs.md`, numbered from 59. Nothing is fixed in this task. Fill in
   "Falhas encontradas" and "Onde ficou", push, do not merge.

**How to run things**
- Everything that runs scripts goes under a memory cap (an OOM once killed the user's editor):
  `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 <command>`. `tools/diff_cpython.py` caps each child at
  1 GB; that cap does not work with an ASAN `--zen`.
- Suite against another build (never `./run_tests.sh --stress-gc`, it removes `build/`):
  `B=$PWD/build-X/bin; ZEN=$B/zen EMBED=$B/test_embedding DEBUGHOOK=$B/test_debug_hook INFO=$B/test_script_info
  GCNATIVE=$B/test_gc_native BINDTEST=$B/test_bind NODEENG=$B/test_node_engine HOSTOUT=$B/test_host_output
  ./run_tests.sh --verbose`
- Commits in Portuguese without accents, no attribution lines, `git add` by file name.

**Read first**: this section; `tests/fuzz/fuzz_compile_run.cpp`; `bugs.md` from line ~943 (Rounds 12 and 13, findings
55 to 57 for the ASAN arena blindness); in `tarefas/J23_bateria_parte1.md` "Handoff 2" (run recipes).

**Still open outside J24** (not asked, not touched): the animator needs `vm.release_function(function);` right after
`vm.run(function);` in `ScriptVm::Impl::load` (`/media/projectos/projects/cpp/iGUI-projects/animator/src/script/ScriptVm.cpp`;
bytecode is 2.16, an older VM does not load it); `bugs.md` 57 (the `switch` dispatch used by MSVC does not compile).
Leave the old `git stash` (J19) alone.
