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

- Secao 0 com g++ 13.3 (build_release reconfigurado com `-DCMAKE_BUILD_TYPE=Release -DZEN_BIN_DIR=.../build_release/bin` e g++, o
  pre-J33 7a8f9b9 tambem com g++, depois clang de volta na mesma pasta; atencao: mudar de compilador apaga a cache do CMake, e preciso
  repor o tipo e o ZEN_BIN_DIR). Instrucoes (`perf stat instructions:u`) contra o 7a8f9b9 com g++: `call_m_dyn` -0,63%, `call_base` 0,00%,
  `for_loop_local` 0,00%; nenhum outro programa acima de +0,4% excepto `foreach_dict` +2,63% (+1,5% em ciclos), so com g++: o
  `iter_step_table` de dicts e sets sai com uma instrucao a mais no ciclo de procura, sem relacao com o GC; com clang e 0,00%.
  O g++ ignora o `preserve_most` mas o ganho ficou (o que contava era o `gc_poll` fora de linha e o `ip` lido de `frame->ip`).
  Tentei `cold` no gc_poll e variantes do reload do ip (so em JMP/FORLOOP, so no FOR_NEXT): todas pioram `forrange` +1,4% a +3,3% com g++, ficou como estava.
  Avisos novos com g++: nenhum (os 370 sao antigos: NativeReg::flags, starts_with, arity, type-limits em invoke_map.inl:192, todos de commits anteriores a J33).
- Medicao daqui para a frente: o load fica acima de 4 (outro agente), por isso instrucoes + ciclos intercalados, melhor de N, com o load escrito ao lado de cada tabela.

## Falta
- Medir a tabela de run_vs com load < 4; perf annotate de `game_frame` para ver o que pesa (INVOKE, GETFIELD, Vec3(), str(round())) antes dos opcodes novos.
- Secao 1 (game_frame, opcodes de comparacao com constante, math.f() directo, .x/.y/.z, Vec3 sem frame, %/ // por potencia de 2) e secao 2/3 (calls, pack_field, pack_tiles).

## Secao 1 (continuacao)
- Perfil de opcodes (clang -DZEN_OPCODE_PROFILE so em vm_dispatch.cpp, ligado aos .o de libzen.a no scratchpad, nada no repo): em `pack_tiles` MOVE e 17,6% dos
  despachos (23M); em `pack_field` MOVE 7,4%, LOADI 7,4%, MUL/ADD 9% cada. Raiz em `x = f(...)` com f global: GETGLOBAL ia para o registo do
  local, o chamador via "callee e local" e copiava (`GETGLOBAL; MOVE; args; CALL; MOVE`).
- Mudanca 1 (compiler_expressions/statements): o callee global nao vai para o `dest` (prefixo com dest=-1) e, num local novo, a chamada usa o proprio
  registo do local como base (`fresh_local_reg_`). `CALLGLOBAL` passa a fundir-se nestas chamadas. Corrige tambem um bug latente: o modo eval ignorava o registo
  devolvido por `expression(0)` (agora faz MOVE) — `tests/156_call_into_new_local.py`.
  A/B (interleaved, melhor de 5, load 3,4): pack_tiles -9,3% ciclos / -4,1% instrucoes; nenhum programa perde >1% em instrucoes (game_frame +1,1% e vec_math +1,4% em ciclos com as mesmas instrucoes: ruido).
- Mudanca 2 (module call path, medida em `math.sqrt(i)` num ciclo de 3M: 383 -> ~290 instrucoes por chamada):
  - `copy_native_results` ficou `noinline` com saida cedo para 1 resultado/1 pedido (o corpo generico gastava ~70 instrucoes por chamada de nativo, em todos os CALL/INVOKE de nativos);
    a versao em macro dentro do `execute()` dava mais -7% nesse ciclo mas +1,8% de instrucoes em `call_m_dyn`/`foreach` (disposicao do codigo), por isso nao ficou.
  - `map_get_string` (hash do selector ja calculado, sem hash_value nem values_equal) no caminho `math.f()` de `invoke_map.inl`.
  A/B contra a mudanca 1 (melhor de 5, load 2,2): game_frame -4,0% ciclos/-3,8% instr; pack_field -3,8%/-2,3%; pack_tiles -5,6%/-3,8%; strings -2,7%; nenhum programa acima de +0,1% em instrucoes
  (`vec_math` +9% em ciclos com instrucoes iguais: ruido, o mesmo binario varia 480-557M entre corridas). `tests/157_module_calls.py`.
- Tabela atual (vs.sh, load 1,9, ver acima): game_frame 0,55; calls 1,06; pack_field 1,36; pack_tiles 1,32 (antes das mudancas 1 e 2).
- Proximos candidatos medidos: (a) saltos `JMPIF` fundidos (LTI/LE/EQ... "jump if true") para cadeias `or` — `if a < 0 or b < 0: return` gasta LTIJMPIFNOT+JMP por operando; (b) `GETGLOBAL math; INVOKE` -> chamada directa guardada;
  (c) `MOVE` de argumentos (`pack_tiles` ainda 17% MOVE); (d) `.x/.y/.z` em Vec3 e `Vec3(...)` sem frame (so contam no game_frame).
- Gates do estado commitado (mudancas 1 e 2): 229/229 em ASAN, stress GC e --bytecode; diferencial same 1272 diff 90 compile 38 runtime 61 cascade 10; corpora 201/201 e 710/710 (mudanca 1).

## Sessao 2026-12-06 (continuacao)
- `foreach_dict` com g++ (+2,63%): a causa nao era uma instrucao a mais no ciclo, era o `iter_step_table<ObjMap/ObjSet>` ficar FORA de linha em g++ (e em clang)
  no OP_FOR_NEXT (perf annotate de um binario hibrido: vm_dispatch.o g++ + resto clang). `ZEN_ALWAYS_INLINE` (common.h) em `iter_step_table`:
  foreach_dict -12,7% instrucoes com g++, -10,2% com clang; nenhum programa acima de +0,35% (ruido de layout). Commit a0a0754.
- `tools/speed_gate.sh` escreve os relatorios em `build/speed_gate/` (`SPEED_REPORT_DIR` em speed_report.sh); os gate-*.md untracked foram movidos para la.
- Compilador (commit 743b385): `-literal` dobrado (LOADI/LOADK), `x = True/False/None` direto no local (retarget de LOADBOOL/LOADNIL),
  cadeia `a <= b < c` como condicao = dois LEJMPIFNOT/LTJMPIFNOT fundidos reescritos no sitio (`chain_cond_jumps`). `tests/158`. pack_field -6,6% despachos.
- `OP_CALLMOD` (commit 836095c, bytecode 2.22): prefixo de 1 palavra antes do OP_INVOKE quando o receptor e um global ligado por `import`; se o receptor e um
  modulo (is_module, sem slots) e o nome e um nativo, chama-o ali (cache de no por nome, validada em cada uso) e salta o INVOKE, senao cai no INVOKE.
  `max/min` de numeros sem `ct::Vector`; `abs/int/float` GC_SAFE (sem gc_pause). Instrucoes por iteracao (3M): math.sqrt 296->188, math.floor 307->206,
  max(x,y) 504->217, abs 135->118, int 151->134. Instrucoes: game_frame -13,2%, pack_tiles -5,2%, pack_field -1,8% (alem dos -6,6% de despachos acima). `tests/159`.
- Ciclos (melhor de 5, load ~4,3, instrucoes e ciclos nao tem o mesmo ruido): calls 1,06, pack_field 1,29, pack_tiles 1,10, game_frame 0,43 (zen/Lua).
- Gates deste bloco: 230/230 release, diferencial same 1272 diff 90 compile 38 runtime 61 cascade 10.

- Commit 0dd4179: `OP_LTKJMPIFNOT/LEK/GTK/GEK` (compare com constante numerica fora do int8, K <= 255, `imm_kind` 3; o while com literal grande ja nao hoista, funde),
  `OP_CALLMOD` tambem com o receptor num local novo (C = registo do receptor). Instrucoes contra o binario do commit 743b385: game_frame -15,6%, pack_field -5,4%,
  pack_tiles -5,4%, calls 0,00%. `tests/160`. Bug apanhado pelo `--bytecode`: membros novos do Compiler (`cmp_chain_`, `imported_global_count_`) sem
  inicializador; o `compile_eval` (eval em tempo de execucao) lia lixo e `tests/97` caia so a partir do .zbc. Agora com inicializadores no .h (commit 09dff7e).
- Gates do estado final: 232/232 release, `--bytecode`, ASAN; diferencial same 1272 diff 90 compile 38 runtime 61 cascade 10 (iguais ao inicio da sessao).
- Tentei e larguei: `base` do INVOKE no registo do local novo (`d = math.sqrt(x)` sem MOVE) so pega na primeira atribuicao e nao em `d = math.sqrt(..) / r`; nao ficou.
- Ciclos com load 4-11 (outro agente; ver o ruido: o Lua de pack_tiles foi de 1643 a 2003 Mcic entre corridas): pack_tiles 0,89-1,10, pack_field 1,16-1,29, calls 1,06, game_frame 0,36-0,43.

## Falta (atualizado)
- pack_field e o que sobra: `levels` (31% do tempo) com `(a != 0 or b != 0) and ...` entre parenteses vira valor (LOADI/EQ/NOT/JMPIF), `for oy in [-1,0,1]` aloca uma lista por volta,
  `0 <= e < w` ainda carrega o 0; `seg`/`disc` (61%): chamadas `int()`/`max()`/`min()` via CALLGLOBAL com MOVE dos argumentos.
- Constantes nas operacoes de bits (SHR/BAND com LOADI/LOADK: 2 despachos por hash3 em pack_tiles); `x = math.f(...)` ainda faz MOVE do resultado; `.x/.y/.z` e `Vec3()` sem frame; `%`/`//` por potencia de 2.
- Gate de velocidade (`tools/speed_gate.sh tests/manual/baseline/j33-base.md`), tabela final de `bench/run_vs.sh` e `bench/vs_python_lua.md` com load < 4: o load ficou entre 4 e 11 toda a sessao.
- GC stress do estado final (a correr no fim da sessao: ver o commit seguinte se passou).

## Fecho da sessao
- GC stress do estado final: 231/232, a unica falha era `test_debug_hook` ("caller's local hidden while it calls"): regressao da mudanca 1 desta tarefa
  (`x = f(...)` sem MOVE: `start_pc` do local passou a coincidir com o ip guardado do chamador). Corrigido em `VM::debug_local` (frame que chama: o ip e o da
  instrucao seguinte, recua 1). `build_release/bin/test_debug_hook` 9/9. Os gates dos `bin/test_*` do run_tests.sh vem do `bin/`, que o stress deixou antigo: reconstruir antes de repetir.
- Nota do utilizador: estes testes so apanham o basico; os bugs reais aparecem nos consumidores (animator, Kinetix2D, prisma3d). E o que a J34 (`consumidores.md`) vai cobrir.
