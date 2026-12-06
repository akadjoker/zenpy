# J32 — relatório (parcial: secção 0 fechada, secção 1 a meio)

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

## Falta
`pack_field` (1,33 em ciclos mas 1,10 em instruções: o IPC do zen é mais baixo, ver desvios do despacho), saltos "se verdadeiro"
fundidos para cadeias `or`, chamada directa de `math.f()` com guarda, `.x/.y/.z` de Vec3, `Vec3(...)` sem frame, `%`/`//` por potências de 2;
tabela final de `bench/run_vs.sh` com load < 4 e `bench/vs_python_lua.md`.
