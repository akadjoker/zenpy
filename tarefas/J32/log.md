# J32 log

## Feito
- Secao 0: as instrucoes de J33 devolvidas. Causa: o handler de OP_JMP (e FORLOOP/FOR_NEXT) tinha `this` e `ip` a mudar de
  registo por causa da chamada de gc_collect inline no safepoint; o OP_ADDI nao mudou (o assembly e igual). Tres mudancas:
  1. o safepoint chama `VM::gc_poll()` (noinline, `preserve_most` em clang: ZEN_COLD_CALL) e recarrega `ip` de `frame->ip`;
  2. o portao de argumentos por nome em metodos de tipos de base passou para dentro do `if (arg_count & 0x40)` do prologo do INVOKE (zero custo no caminho quente).
  Contra o binario de 7a8f9b9 (pre-J33), instrucoes por programa: de -5,5% a +0,46% (pathfind), nenhum acima de 1%.
- Gates da secao 0: 227/227 em release, ASAN, stress GC e --bytecode; diferencial same 1272 diff 90 compile 38 runtime 61 cascade 10.

## Falta
- Secao 1 (game_frame, opcodes de comparacao com constante, math.f() directo, .x/.y/.z, Vec3 sem frame, %/ // por potencia de 2) e secao 2/3 (calls, pack_field, pack_tiles).
