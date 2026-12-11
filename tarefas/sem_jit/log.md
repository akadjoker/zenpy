# Ramo `j40-sem-jit` — registo

Tarefa: `tarefas/J40_fecho_sem_jit.md`. Ramo a partir de `c4970a9` (último commit antes do JIT).

## 2026-12-11 — fecho do J40 e ramo novo

### 1. Ramo do JIT fechado
`j40-jit-2-guardas`: commit `653ddf6` (J40 10g: `VM::run` limpa os registos; `test_multi_vm`), com
`tarefas/J40_fecho_sem_jit.md` e a nota de paragem no fim de `tarefas/J40/log.md`.

### 2. Commits neste ramo
- **2a** `f1ffeed` — a 10g sem o JIT: `vm.cpp` (ciclo que limpa os registos no `VM::run`), `test_multi_vm.cpp`,
  `tests/cpp/CMakeLists.txt`, `run_tests.sh`. Fora: `jit_x64.cpp` e `tarefas/J40/log.md` (não existem aqui). Entrou
  também `tarefas/J40_fecho_sem_jit.md` (é a tarefa deste ramo). No `test_multi_vm` tirei "compiled code" do nome do
  1.º TEST e dos comentários ("the first with a hot loop"); o caso continua a servir: dois VMs seguidos com GC.
- **2b** `c70621b` — bug 167: o diff de `bfe64f4` em `vm.cpp` e `vm_execute.inl` só mexe no
  `external_call_stop_depth_` (guardar, pôr a -1 à volta de cada `execute()` de outra fibra, repor) — 2 sítios no
  `vm.cpp` e 5 no `vm_execute.inl`, nada do JIT. Aplicou limpo. Teste 210 e a entrada 167 do `bugs.md` com o cabeçalho
  "Round 21".
- **2c** `40173f6` — entrada 170 do `bugs.md`; o caso do `test_strict_mode` (`d[k]` em falta com `__eq__` que conta,
  sem "compiled" no texto); testes 209 e 211–232; `tests/manual/jitapps/`, `tests/manual/luabench/`,
  `tests/manual/microbench/inline_{guard,helper}_method.py`; `tarefas/J43_modulos.md` com "Ramo de partida:
  `j40-sem-jit`" (a mesma frase dizia "a partir do `main` dessa altura": passou a "a partir dele").

Fora: 168 (não é bug), 169 (só do JIT), tudo do `jit.h`/`jit_x64.cpp`/`vm_dispatch.cpp`/campos `jit*`/`ZEN_JIT`.

### 3. Build e verificação
`build-release`: Release, clang (`/usr/bin/clang++`), Ninja, `ZEN_BIN_DIR=build-release/bin`; `ZEN_JIT` nem existe
neste ramo. `nice -n 10 ninja`, sem outro build a correr. Sem bateria, sem ASAN.

- `test_embedding`: 338 passados, 0 falhados (com o caso novo do `test_strict_mode`).
- `test_multi_vm`: 3 passados.
- Testes trazidos, contra o `python3` (saída e exit):
  - 210, 211–232: iguais.
  - 209: exit 0 no zen; o `python3` falha no `wrap` (`x + 100` perto de 2^63: o zen dá a volta aos 64 bits, o Python
    não). É semântica documentada do zen, não do JIT, e o teste já o diz no comentário; o `run_tests.sh` compara pelo
    exit, por isso passa. Fica.
  - `81_gc_tuning.py` (não mudou): exit 0 no zen; no `python3` não corre (`gc_stats`), como antes.
- Apps, saída (com exit) igual à do `build-jit/bin/zen` com `ZEN_JIT_OFF=1`:
  `tests/manual/game/headless.py` (82 linhas), `jitapps/{ecosim,forth,raytrace,typechaos}.py`, `softbody/softbody.py`,
  `physics2d/{engine,physics,spatial}.py`, `microbench/inline_{guard,helper}_method.py`. `luabench/bench.py`: os 9
  checksums iguais (a saída tem tempos, por isso compara-se só essa coluna).
- `jitapps/*` também iguais ao `python3`. Os dois `inline_*` diferem do `python3` só em `[…]` vs `(…)`: no zen os
  tuplos são listas (documentado em `docs/zenpy_python_compat.md`); igual no binário antigo.
- Nota: `luabench/run.sh` continua a apontar por omissão para `build-jit` e a correr "JIT on/off"; com
  `run.sh ../../../build-release/bin/zen` as duas colunas zen são o mesmo binário. Não mexi.

### 4. Números (mesma máquina, melhor de 5, os dois binários alternados)
`uptime` no início: load average 2.43, 2.47, 3.01; no fim: 2.59, 2.50, 3.01 (22 núcleos).

| | `build-release` (ramo novo) | `build-jit` com `ZEN_JIT_OFF=1` | diferença |
|---|---|---|---|
| `test_node_engine --bench 10000 100` (b) `set_position(position()+Vec3)` | 0,5726 ms | 0,5666 ms | +1,1 % |
| (d) `_process` vazio | 0,1309 ms | 0,1331 ms | −1,7 % |
| (e) `self.position = self.position + Vec3` | 0,5793 ms | 0,5770 ms | +0,4 % |
| (f) `self.position.x += dt` | 0,4419 ms | 0,4350 ms | +1,6 % |
| signal, 1 emit para 10 000 ouvintes | 0,242 ms | 0,240 ms | +0,8 % |
| `game/headless.py` (tempo total do processo) | 0,191 s | 0,194 s | −1,5 % |

Iguais dentro do ruído; nenhuma linha passa dos 3 %. (Cada `test_node_engine` já dá o melhor de 5 internamente; aqui é
o mínimo de 5 corridas disso.)

Parado antes do merge no `main`.

## 2026-12-11 — sem rasto do JIT nos nomes e nos comentários
Testes 209, 211–232 renomeados sem `jit_` (os de nome só do JIT com nome do que testam: 216_small_methods,
218_nested_method_calls, 219_temporary_objects, 221_objects_carried_by_loop, 223_global_function_calls,
225_native_calls, 230_task_scheduler, 231_log_processor, 232_particle_methods, 213_types_change_in_loop),
`jitapps` → `scriptapps`, microbench `method_calls_str_compare_list_sum.py` e `method_calls_numeric_with_str.py`;
comentários, READMEs, o TEST do `test_embedding` e os "(J40 10g/10c)" reescritos (a função `exits` do 219 passou a
`type_change_in_method`); `luabench/run.sh` usa o `build-release` e corre só zen contra Lua (aqui não há `lua`: só
verifiquei a sintaxe e os checksums do `bench.py`). Verificado: `test_embedding` 338/338, `test_multi_vm` 3/3, testes
iguais ao `python3` (209 como antes: só o `wrap`), scriptapps, microbench, headless, softbody e physics2d com a mesma
saída de antes. `git grep -i jit` em libzen/cli/tests/CMakeLists.txt/run_tests.sh/docs: vazio.

## 2026-12-11 — ramo refeito só com as correções
`j40-sem-jit` refeito a partir de `c70621b` (2a + 2b): os testes da J40 saíram (209, 211–232, `scriptapps`, `luabench`,
os dois microbench e o caso do `test_strict_mode`); ficam o `vm.cpp`, o `test_multi_vm`, o `bugs.md` (167 e 170, esta
com o mínimo `print(*xs)`), o J43 e este log. As secções acima que falam nesses testes descrevem o que foi verificado
antes de saírem.
