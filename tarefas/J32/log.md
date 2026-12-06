# J32 log

## Feito
- Secao 0: as instrucoes de J33 devolvidas. Causa: o handler de OP_JMP (e FORLOOP/FOR_NEXT) tinha `this` e `ip` a mudar de
  registo por causa da chamada de gc_collect inline no safepoint; o OP_ADDI nao mudou (o assembly e igual). Tres mudancas:
  1. o safepoint chama `VM::gc_poll()` (noinline, `preserve_most` em clang: ZEN_COLD_CALL) e recarrega `ip` de `frame->ip`;
  2. o portao de argumentos por nome em metodos de tipos de base passou para dentro do `if (arg_count & 0x40)` do prologo do INVOKE (zero custo no caminho quente).
  Contra o binario de 7a8f9b9 (pre-J33), instrucoes por programa: de -5,5% a +0,46% (pathfind), nenhum acima de 1%.
- Gates da secao 0: 227/227 em release, ASAN, stress GC e --bytecode; diferencial same 1272 diff 90 compile 38 runtime 61 cascade 10.

- Secao 1, primeiro passo: `bench/py/game_frame.py` e `bench/lua/game_frame.lua` (500 entidades x 2000 frames, estados em
  string, `Vec3` novo por frame, `.x/.z`, atan2/degrees/hypot, `str(round())`); o resultado de controlo e igual nas tres
  linguagens (218990 747573 4760 1490). Uma corrida solta com load ~5 (nao e medicao valida): zen 1,26 s, Lua 2,65 s,
  CPython 3,3 s. Ou seja, `game_frame` ja esta a ~0,5 do Lua; o objectivo de <=1,0 vai para `calls`, `pack_field` e `pack_tiles`
  (a medir com load < 4 via `bench/run_vs.sh build_release/bin/zen game_frame calls pack_field pack_tiles`).
- `run_vs.sh` apanha o `game_frame` sozinho (lista `py/*.py`). Falta: pô-lo no `tools/speed_gate.sh` (le cross_lang_bench/microbench/algo_bench).

## Falta
- Medir a tabela de run_vs com load < 4; perf annotate de `game_frame` para ver o que pesa (INVOKE, GETFIELD, Vec3(), str(round())) antes dos opcodes novos.
- Secao 1 (game_frame, opcodes de comparacao com constante, math.f() directo, .x/.y/.z, Vec3 sem frame, %/ // por potencia de 2) e secao 2/3 (calls, pack_field, pack_tiles).
