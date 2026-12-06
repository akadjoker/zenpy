# J33 log

## Feito
- Passo 1: tools/game_corpus.sh tambem compila packs/*/scripts/*.py do kinetix2d-games (PIL/numpy/struct saltados e contados): 710/710 (18 saltados), prisma3d 201/201.
- 78 super().__init__ com base nativa (ObjFunc::calls_super_init, bytecode 2.20; teste 147 + test_embedding Test 10).
- 65 argumentos por nome em nativos (libzen/src/native_keywords.cpp; teste 148, errors/native_kw_*). Tambem dict.update(a=1), splitlines(keepends), zip(strict).
- a[x, y] (compiler_expressions.cpp subscript_tuple_tail; teste 149).
- 12/23 formulas longas (result_reg, return/elif libertam registo; teste 150).
- Diferencial CPython com o binario depois do 65: same 1250 diff 94 zen-compile 48 zen-runtime 61 (nao ha baseline anterior: bin/zen e ASAN).

## Falta
- 9/123 fecho em ciclo, 31/32 dunders, 28/101/97, 45/46, 22, resto dos ABERTO; gates finais (ASAN, stress, speed_gate vs j30-base, diferencial).

## Estado (meio da tarefa)
- Feitos tambem: 9/123 (alvos de for a, b), 31/32 (__bool__/__len__/__hash__/__eq__; slots 20/21, bytecode 2.21).
- Velocidade: perf stat instructions:u contra 7a8f9b9 (binario base em scratchpad zen_base_rel). Resultado: -4% a +1.8% por programa,
  mudancas de +-1 instrucao por iteracao vindas da alocacao de registos do execute() gigante (um `movq (%rsp), %r12` a mais no
  handler ADDI desde o commit do 65), nao de codigo no caminho quente; JMPIF/JMPIFNOT com bool ficou mais barato (-25M em while True).
- NAO usar `git add <pasta>`: apanha os baselines nao seguidos (tests/manual/baseline). Tive de reescrever o historico uma vez.

## Fim
- Feitos: 97, 46 (45 ja estava), 28 (erro claro), 101, 34 (%(nome)s). 22 e 102 nao tocados (ver report.md).
- Gates: 227/227 em release, ASAN, stress GC e --bytecode; corpora 201/201 e 710/710; diferencial same 1272 diff 89 compile 38 runtime 62 cascade 10.
- Velocidade: ate +1,8% em instrucoes em ciclos de ADDI (uma instrucao por iteracao: reload de um registo no handler, efeito da alocacao de
  registos do execute() desde o commit do 65). Tentei: caminho curto no ZEN_TRUTH, tirar ZEN_KEY_CHECK, mover membros do VM, passar o fiber
  em vez de stack_end: nenhum o removeu. Fica documentado, nao e um check novo no caminho quente.
- Proximo: se quiserem os <1% exactos, olhar o assembly de OP_ADDI em 66fdf80 vs dae2e80 (perf annotate) e tentar `register` pressure em call sites.
