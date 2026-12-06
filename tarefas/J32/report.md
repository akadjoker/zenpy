# J32 — relatório (parcial: secção 0 fechada, secção 1 avançada; `pack_field` ainda acima do Lua)

Ramo `j32-velocidade` a partir de `origin/main` (J33 fundida em 00c84b2). Medições: `perf stat` (`cycles:u`, `instructions:u`),
melhor de 5 em A/B intercalado; o load vem escrito ao lado de cada tabela (o outro agente mantém-no entre 2 e 5, por isso
a decisão usa instruções e a diferença de ciclos só conta acima do ruído, que vi chegar a 10% no mesmo binário).

## 0. O que a J33 custou: devolvido
Causa: não era o `OP_ADDI` (o assembly é igual). Eram os handlers de salto para trás (`OP_JMP`, `OP_FORLOOP`, `OP_FOR_NEXT`):
o `gc_collect` inline no safepoint obrigava o compilador a mudar `this` e `ip` de registo; e o portão de argumentos por nome
dos métodos de tipos de base juntava um teste a cada INVOKE.
Correcção: o safepoint chama `VM::gc_poll()` (fora de linha; `preserve_most` em clang) e relê `ip` de `frame->ip`; o portão passou
para dentro do bloco `arg_count & 0x40` do prólogo. Resultado contra o binário pré-J33 (7a8f9b9), instruções por programa:
de -5,5% a +0,46% (`pathfind`), nenhum acima de 1%.
Com g++ 13.3 (o que os consumidores usam, `preserve_most` ignorado): `call_m_dyn` -0,63%, `call_base` 0,00%, `for_loop_local` 0,00%;
o único programa acima de 1% é `foreach_dict` (+2,63% em instruções, +1,5% em ciclos), só com g++; todas as variantes que tentei
(`cold`, reload do `ip` só em alguns saltos) pioraram `forrange`. Nenhum aviso novo (os 370 são antigos).

## 1. Jogos
`bench/py/game_frame.py` + `bench/lua/game_frame.lua` (500 entidades × 2000 frames, forma do `enemy.py` do prisma-fps; mesmo valor de
controlo nas três linguagens). `game_frame` já está a ~0,55 do Lua: o alvo ≤ 1,0 é dos outros três.

Perfil de opcodes de `pack_tiles` (clang com `-DZEN_OPCODE_PROFILE` só em `vm_dispatch.cpp`, fora do repositório): MOVE 17,6% dos
despachos, MULK 10%, BXOR 7%, CALL 6%. A raiz dos MOVE era `x = f(...)` com `f` global: o `GETGLOBAL` ia para o registo do local,
o compilador via "callee é local" e copiava.

| mudança | efeito |
|---|---|
| 1. `x = f(...)` não copia o callee (CALLGLOBAL funde-se; num local novo a base é o próprio local); corrige o modo `eval` que ignorava o registo devolvido | pack_tiles -9,3% ciclos, -4,1% instruções |
| 2. `math.f()`: `map_get_string` (hash do selector já calculado) e `copy_native_results` com saída cedo | `math.sqrt` em ciclo: 383 → ~290 instr/chamada; game_frame -4,0%, pack_field -3,8%, pack_tiles -5,6% ciclos |

Tabela contra Lua 5.4 (load 2,1; ciclos `cycles:u`, melhor de 5, intercalado):

| programa | zen Mcic | lua Mcic | zen/lua ciclos | zen/lua instruções |
|---|---:|---:|---:|---:|
| game_frame | 3516 | 6352 | 0,55 | 0,51 |
| calls | 1696 | 1604 | 1,06 | 1,04 |
| pack_field | 2511 | 1889 | 1,33 | 1,10 |
| pack_tiles | 1811 | 1561 | 1,16 | 1,10 |

(antes da J32: calls 1,06, pack_field 1,36, pack_tiles 1,32.)

### Segunda sessão

**`foreach_dict` com g++ (+2,63%).** A instrução a mais não estava no ciclo de procura: com g++ (e também com clang) o
`iter_step_table<ObjMap/ObjSet>` ficava fora de linha dentro do `OP_FOR_NEXT`. Achado com `perf annotate` de um binário híbrido
(`vm_dispatch.o` compilado com g++, resto com clang). `ZEN_ALWAYS_INLINE` (novo em `common.h`) resolve: `foreach_dict` -12,7% em
instruções com g++ e -10,2% com clang, nenhum programa acima de +0,35% (ruído de layout).

| mudança | efeito (instruções, mesmo binário antes/depois) |
|---|---|
| `-literal` dobrado em compilação; `x = True/False/None` direto no local | `-1` em listas e comparações: menos 1 despacho cada |
| cadeia `a <= b < c` como condição: dois `LEJMPIFNOT`/`LTJMPIFNOT` fundidos (reescrita no sítio) | pack_field -6,6% despachos |
| `OP_CALLMOD` (bytecode 2.22): `math.f(x)` chama o nativo sem o prólogo do INVOKE (cache de nó por nome, validada a cada uso) | `math.sqrt` 296 → 188 instr/chamada, `math.floor` 307 → 206 |
| `max`/`min` de números sem lista; `abs`/`int`/`float` sem `gc_pause` | `max(x, y)` 504 → 217 instr/chamada, `int(x)` 151 → 134, `abs` 135 → 118 |
| `OP_LTKJMPIFNOT/LEK/GTK/GEK`: `d < 0.5`, `n > 1000` sem carregar a constante | pack_field -5,4% (com o CALLMOD num local novo) |

Resultado agregado das duas sessões contra o binário de 743b385 e do início (instruções): game_frame -13,2% e depois -15,6%, pack_tiles -5,2%
e -5,4%, pack_field -1,8% e -5,4%, calls 0,00%.

Um bug meu apanhado pelo `run_tests.sh --bytecode`: os membros novos do `Compiler` (`cmp_chain_`, `imported_global_count_`) não tinham
inicializador; o `compile_eval` (o `eval()` em tempo de execução) lia lixo e `tests/97` caía só a partir do `.zbc`. Corrigido com inicializadores.

Tabela contra Lua 5.4 (`cycles:u`, melhor de 5; **load 4 a 11, fora do limite de 4**: o outro agente manteve a máquina ocupada, e o Lua de `pack_tiles`
foi de 1643 a 2003 Mcic entre corridas, por isso as razões abaixo são indicativas e a tabela final de `run_vs.sh` fica por fazer):

| programa | zen/lua ciclos (início da J32) | zen/lua ciclos (agora) |
|---|---:|---:|
| calls | 1,10 | 1,06 |
| pack_field | 1,25 | 1,16 a 1,29 |
| pack_tiles | 1,26 | 0,89 a 1,10 |
| game_frame | — | 0,36 a 0,43 |

`pack_field` por partes (ciclos, corrida única): sem `levels` 1498 Mcic, sem a segunda passagem de `levels` 1686, completo 2458. Ou seja `disc`/`seg` são ~61%,
a primeira passagem de `levels` ~8%, a vizinhança 3×3 ~31%. O que sobra aí: `(ox != 0 or oy != 0) and ...` entre parênteses compila como valor
(LOADI/EQ/NOT/JMPIF), `for oy in [-1, 0, 1]` aloca uma lista por volta, `0 <= e < w` ainda carrega o 0, e `int()`/`max()`/`min()` custam CALLGLOBAL + MOVE dos argumentos.

### Gates desta sessão
- Release 232/232, `--bytecode` 232/232, ASAN 232/232; diferencial CPython: same 1272, diff 90, compile 38, runtime 61, cascade 10 (igual ao início).
- Testes novos: 158 (literal dobrado, bool/None no local, cadeias), 159 (max/min de números), 160 (comparações com constante).
- `tools/speed_gate.sh` passou a escrever os relatórios em `build/speed_gate/` (`SPEED_REPORT_DIR`), já não suja `tests/manual/baseline/`.

## Falta
`pack_field` (valor entre parênteses com `or`, listas literais em `for`, `CALLGLOBAL` de `int`/`max`/`min`), constantes nas operações de bits (`SHR`/`BAND` em `hash3`),
`.x/.y/.z` de Vec3, `Vec3(...)` sem frame, `%`/`//` por potências de 2; GC stress do estado final; `tools/speed_gate.sh` contra `j33-base.md` e a tabela final de
`bench/run_vs.sh` + `bench/vs_python_lua.md` com load < 4.
