# J40 fecho: o JIT fica no seu ramo, o trabalho continua sem JIT   (escrito a 2026-12-11, para o Sonnet; revisão pelo Opus)

## Porquê (medido a 2026-12-11, build-jit, Release)

O zenpy serve de linguagem de script ao kinetix, prisma3d, animator e cocos, no modelo do Godot (ver
`prisma3d-demos/games/pong3d/Assets/Scripts`): classes que estendem nós nativos, `_process(delta)` chamado pelo motor
em cada nó a cada frame, corpos que são cola (`self.position`, `Vec3(...)`, `get_node`, `math.lerp`).

No benchmark que reproduz esse modelo, `bin/test_node_engine --bench 10000 100`, o JIT não faz nada:

| por frame, 10 000 nós | JIT ligado | `ZEN_JIT_OFF=1` |
|---|---|---|
| `set_position(position() + Vec3(dt,0,0))` | 0,66 ms | 0,61 ms |
| `self.position = self.position + Vec3(...)` | 0,62 ms | 0,61 ms |
| `self.position.x += dt` | 0,47 ms | 0,45 ms |

Com `ZEN_JIT_STATS=1`: **0 funções compiladas** (o `_process` chamado pelo C++ nunca entra no JIT) e os ciclos que
chamam métodos nativos desistem no `INVOKE_VT_R`. No `game/headless.py` (3600 frames): 0,187 s com o JIT, 0,185 s
sem ele. O intérprete já é rápido para este uso: o glue_bench (README, 2026-09) dá zen 6,55 ms/frame, Lua 5.4 6,67 e
Wren 7,86 com a árvore em C++. O Lua 5.4 é um intérprete, não um JIT.

Decisão do Luis: **o JIT fica no ramo `j40-jit-2-guardas` e não continua**. O trabalho segue num ramo novo a partir do
último commit antes do JIT (`c4970a9`, ou seja `2b4e49a~1`), levando só as correções que não são do JIT.

## Regras

- Registo em `tarefas/J40/log.md` no ramo do JIT (passo 1) e em `tarefas/sem_jit/log.md` no ramo novo (PT-PT).
  Commits em inglês.
- Um build de cada vez (`pgrep -x ninja` antes), com `nice`. Sem a bateria completa e sem ASAN.
- Nada de `git stash`. Antes de mudar de ramo, o working tree tem de estar limpo (`git status`).
- **Parar antes de qualquer merge no `main`.**

## 1. Fechar o ramo do JIT

No `j40-jit-2-guardas`, um commit com a 10g que está no working tree (`vm.cpp`, `jit_x64.cpp`, `run_tests.sh`,
`tests/cpp/CMakeLists.txt`, `tests/cpp/test_multi_vm.cpp`, `tarefas/J40/log.md`) e com este ficheiro. Por exemplo:
"J40 10g: VM::run clears the script's registers (GC scanned stale values across VMs); test_multi_vm". No log, uma
linha no fim: "J40 parado aqui (2026-12-11): o JIT não ganha nada no modelo dos motores; ver
`tarefas/J40_fecho_sem_jit.md`".

## 2. Ramo novo `j40-sem-jit` a partir de `c4970a9`

`git switch -c j40-sem-jit c4970a9`. Trazer só isto, cada parte no seu commit:

**a. A 10g.** `git cherry-pick -n <commit do passo 1>`, depois tirar o que é do JIT: `jit_x64.cpp` (não existe aqui)
e `tarefas/J40/log.md`. Ficam o `vm.cpp` (o ciclo que limpa os registos no `VM::run`), o `test_multi_vm.cpp`, o
`tests/cpp/CMakeLists.txt` e o `run_tests.sh`. O `test_multi_vm` tem uma parte "o primeiro VM com código compilado":
sem JIT, essa parte continua a servir (dois VMs seguidos com GC); ajusta só o nome ou o comentário se falar no JIT.

**b. O bug 167** (gerador retomado por baixo de uma chamada nativa parava a meio). Está no `bfe64f4`, que também traz
as apps do JIT. Trazer só:
- `git diff bfe64f4~1 bfe64f4 -- libzen/src/vm.cpp libzen/src/vm_execute.inl | git apply -3`
- `git checkout bfe64f4 -- tests/210_generator_under_native_call.py`
- a entrada 167 do `bugs.md` (com o cabeçalho "Round 21"). Confirma que o diff aplicado só mexe no
  `external_call_stop_depth_` e no que esse bug descreve; se aparecer alguma coisa do JIT, tira-a e diz.

**c. O resto que vale sem JIT:**
- entrada 170 do `bugs.md` (`print(*xs)`, por corrigir). A 168 (não é bug) e a 169 (só do JIT) ficam de fora.
- o caso novo do `test_strict_mode` no `tests/cpp/test_embedding.cpp` (o `d[k]` em falta com `__eq__` que conta,
  `git diff 2b4e49a~1 j40-jit-2-guardas -- tests/cpp/test_embedding.cpp`): testa o intérprete também. Tira "compiled"
  do texto do TEST.
- os testes `tests/209_*.py` e `211_*.py` a `232_*.py`, e as apps `tests/manual/jitapps/`, `tests/manual/luabench/` e
  os dois `tests/manual/microbench/inline_*.py`. São scripts comparados com o `python3`: servem de testes ao
  intérprete. Cada um tem de passar no ramo novo da mesma forma que o `run_tests.sh` os compara. **Um que falhe não se
  corrige nesta tarefa:** vê se é um bug do intérprete (então vai para o `bugs.md` com o mínimo que o reproduz e diz-me)
  ou se o teste depende do JIT (então não entra). O `81_gc_tuning.py` não muda.
- `tarefas/J43_modulos.md` (`git checkout j40-jit-2-guardas -- tarefas/J43_modulos.md`). Na primeira linha,
  "Não começar antes de o J40 entrar no `main`" passa a "Ramo de partida: `j40-sem-jit`".

Nada do `jit.h`, `jit_x64.cpp`, `vm_dispatch.cpp` (as funções `jit_*`), dos campos `jit*` em `object.h`/`vm.h`, do
`ZEN_JIT` no CMake, nem dos testes que precisem do JIT.

## 3. Build e verificação

Build novo `build-release` (Release, clang, sem `ZEN_JIT`, `ZEN_BIN_DIR` próprio). Confirmar:
- `test_embedding` completo (com o `test_strict_mode`) e `test_multi_vm`: todos passam.
- `tests/210` e os testes trazidos em 2c: iguais ao `python3`.
- Apps: `game/headless.py`, `tests/manual/jitapps/*`, `softbody`, `physics2d`, `luabench`: saída igual à do
  `build-jit/bin/zen` com `ZEN_JIT_OFF=1` (o binário do ramo antigo pode ser usado só para correr).

## 4. Números para o nosso uso (para o log, tabela)

Na mesma máquina, com o `uptime` anotado, melhor de 5:

| | `build-release` (ramo novo) | `build-jit` com `ZEN_JIT_OFF=1` |
|---|---|---|
| `test_node_engine --bench 10000 100`: linhas (b), (d), (e), (f) e o signal | | |
| `game/headless.py` (tempo total) | | |

O que se espera: iguais dentro do ruído (o ramo novo não tem os ganchos do JIT no intérprete). Se o ramo novo for
mais lento em alguma linha mais de 3 %, diz-me antes de continuar.

Comparar com o Lua 5.4 não é possível nesta máquina (só há `liblua5.4.so`, sem os headers). Se o Luis instalar o
`liblua5.4-dev`, o `tests/manual/glue_bench` e o `bunnymark_raylib` (sem janela, se der) ficam para uma tarefa à parte.

## Pronto quando

- O `j40-jit-2-guardas` tem o commit da 10g e a nota de paragem.
- O `j40-sem-jit` tem os commits de 2a, 2b e 2c, o build passa e as verificações de 3 estão no log.
- A tabela de 4 está no log.
- Parado antes do merge. Mostra-me: `git log --oneline c4970a9..j40-sem-jit`, o `git diff --stat c4970a9..j40-sem-jit`
  e os testes que não entraram (com o porquê).
