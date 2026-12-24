# J59 registo

## 2026-12-24, passo 1: medir (sem código novo)

`zen.09a5547`, valgrind callgrind com `--cache-sim=yes`, L1 32K/8 e o L2 real da máquina (512K/8) no lugar do LL; `split.py` separa
o custo por função e, dentro do `gc_collect`, por endereço (marcar / varrer, que o clang põe em linha). A estimativa em ciclos é
`Ir*0,35 + falhas L1*10 + falhas L2*30`; **não conta a pré-carga do hardware**, que ajuda o varrimento sequencial: o ganho real é
menor do que a percentagem diz, por isso a decisão final é pelo tempo.

Percentagem estimada de ciclos (entre parênteses, a de instruções):

| programa | alocar | `new_instance` | marcar | varrer | conteúdos | alocar + varrer |
|---|---|---|---|---|---|---|
| objs (4 M objetos) | 8,7 (4,0) | 9,0 (11,5) | 23,7 (7,7) | 18,7 (3,8) | 0,2 | **27,4** (7,8) |
| strings_many | 8,6 (4,7) | 7,1 (6,3, strings) | 4,5 (1,8) | 14,0 (4,7) | 2,0 | **22,6** (9,4) |
| bigheap (400 k vivos) | 5,7 (2,4) | 10,0 (8,4) | 17,9 (5,5) | 15,7 (2,6) | 0,4 | **21,4** (5,0) |
| softbody (60 frames) | 4,1 (1,4) | 9,5 (5,9) | 2,5 (0,8) | 9,7 (1,4) | 0,0 | **13,8** (2,8) |
| dungeon | 2,8 (1,1) | 1,4 | 3,1 (1,0) | 5,6 (1,3) | 1,1 | **8,4** (2,4) |
| fakeengine city (1000 frames) | 2,7 (1,4) | 1,1 | 2,6 (1,1) | 4,0 (1,2) | 0,3 | **6,7** (2,6) |
| calls (sem objetos) | 0 | 0 | 3,6 | 0,1 | 0 | 0,1 |

Alocar + varrer passa os 10 % em 4 dos 6 programas que criam objetos: avança-se. O custo é quase todo em falhas de cache (uma linha
por bloco no varrimento, quando se lê a cor e se escreve o elo). Achado ao lado: `new_instance` gasta 93 instruções num objeto de
2 campos, quase todas a testar campo a campo o valor inicial da classe.

## Passo 2, primeira versão (`zen.a`): bits na página + alocação por `ctz` + `& | ^` com constante

Desenho (portado de `zenc/runtime/include/zc/alloc.hpp` e `runtime/src/alloc.cpp`):
- Página de 16 KB alinhada, com cabeçalho de 256 bytes: `alloc`, `mark`, `owns`, um bit por 32 bytes (8 palavras cada). O bit sai do
  endereço sem divisão, porque todos os tamanhos de bloco usados por objetos são múltiplos de 32.
- A cor do `Obj` fica como estava; ao pôr um objeto a preto marca-se também o bit da página. O sweep faz `alloc & ~mark` por palavra
  e só lê os mortos com o bit `owns`: tipos com memória própria, string internada (tem de sair da tabela), lista com dados à parte,
  closure com upvalues, instância com campos à parte ou de classe com `native_dtor`.
- Destrutores que alocam no sweep, e o que nasce a marcar: os contentores de alocação fecham no início da recolha, por isso vão para
  páginas novas, que não são varridas. A memória só volta depois de correrem todos os destrutores.
- Sweep preguiçoso (c): não foi feito; depois de (a) o sweep é menos de 1 % estimado, não há o que adiar.
- Objetos grandes e instâncias persistentes não têm `OBJ_FLAG_PAGED` e seguem o caminho antigo. No build de stress, um morto que tem
  memória sem o bit `owns` aborta.

| programa | instruções (M) | falhas L2 (M) | varrer, estimado |
|---|---|---|---|
| objs | 3226 -> 3082 (-4,5 %) | 29,9 -> 21,0 | 18,7 -> 0,6 % |
| strings_many | 2031 -> 1986 (-2,2 %) | 9,7 -> 6,3 | 14,0 -> 1,0 % |
| bigheap | 7643 -> 7542 (-1,3 %) | 44,5 -> 29,8 | 15,7 -> 0,5 % |
| softbody | 5441 -> 5390 (-0,9 %) | 11,1 -> 6,0 | 9,7 -> <0,5 % |
| city | 1667 -> 1657 (-0,6 %) | 3,0 -> 2,1 | 4,0 -> <0,5 % |
| dungeon | 1302 -> 1308 (+0,5 %) | 2,3 -> 1,5 | 5,6 -> <0,5 % |

O tempo não acompanhou (carga 26: objs -5 %, bigheap +7 %, softbody +8 %). Causa medida, faltas de página: objs 13,6 k -> 43,2 k,
bigheap 26,7 k -> 64,4 k: as regiões voltavam ao sistema em cada recolha e eram pedidas outra vez. No objs, uma corrida: user 0,79 ->
0,56 s, sys 0,05 -> 0,18 s. Memória de pico pior: objs 50,9 -> 54,2 MB, bigheap 102,2 -> 105,6 MB.

A lista de velocidade **falhou** nesta versão (selffield +7,8 %, for_loop_local +4,2 %, objects +4,1 %, method_call +3,6 %): o
`execute` mudou. Suspeitos: os três opcodes novos, ou o `obj_owns` em linha em dois sítios do `execute`. `masks.py`: -13,4 % de
instruções, -10 % de tempo.

## Segunda versão: escrita e revista, NADA medido

Diferenças da primeira:
- `& | ^` com constante retirado (ver em baixo); `obj_owns` fora do `execute` (`zen_alloc_owned`, uma chamada no lugar da antiga).
- As regiões ficam até ao que os objetos podem crescer antes da próxima recolha (`arena_obj_trim`: vivos * `grow_factor`, no mínimo
  `min_threshold`), para acabar com as faltas de página.
- Revisão: um objeto nascido enquanto se marca podia ficar com o bit `mark` numa página que esse sweep não vê (barreira de escrita
  num `extra_mark` que aloca), e a recolha seguinte tomava-o por vivo. Os bits dessas páginas são agora limpos no fim do sweep.

Compilou às 20:31 (`tools/build.sh zen`, rc 0) **antes** da última correção: o `build-release/bin/zen` atual não a tem e nunca foi
corrido. Depois da correção, `tools/check_syntax.sh` dá ok em `memory.cpp`, `zen_arena.cpp`, `vm_dispatch.cpp`.

Revisto por leitura:
- `owns`: func, fiber, map, set, buffer, struct e a sua definição, classe, struct nativo e a sua definição: sempre, em `alloc_obj`.
  Lista: `new_array_sized` e `array_regrow`. Closure: ao alocar `upvalues`. Instância: ao separar os campos (2 sítios) e ao nascer, se
  uma classe da cadeia tem `native_dtor` (percorre os pais). String: `intern_string`. Os módulos novos (`deque`, `re`, `hashlib`)
  têm `.dtor()` na classe, por isso ficam cobertos.
- `flags` do `Obj` só se escreve com `|=` depois de nascer; as instâncias persistentes passam a pô-lo a 0 (ficava lixo).
- 32 bits: máscaras em `uintptr_t`, bitmaps sempre `uint64_t`, cabeçalho cabe nos 256 bytes. `ctz64_plain` só foi lido, nunca compilado.

Riscos em aberto:
- `ClassBuilder::dtor()` chamado depois de já haver instâncias da classe: essas não têm `owns` e o destrutor não corre (antes corria).
- Memória de pico: na primeira versão subiu 3-6 % no objs e no bigheap; a segunda pode não a baixar (as páginas livres já não servem
  para dados de listas). O critério era não subir.
- Tempo: na primeira versão não houve ganho claro. Se a segunda não o mostrar, desfazer.

## Por fazer amanhã (nada disto foi corrido na segunda versão)

    cd /media/projectos/projects/cpp/zenpy
    tools/build.sh zen
    B=$PWD/build-release/bin/zen.09a5547; N=$PWD/build-release/bin/zen
    # 1. resultados (hard.py: strings internadas, destrutores nativos, collect() a iterar, objetos grandes, heap que encolhe)
    cd tarefas/J59_bench
    (echo 'from gc import collect'; cat hard.py) > _h.py; python3 _h.py > _h.exp; ../../tools/run_capped.sh $N hard.py | diff - _h.exp; rm _h.py _h.exp
    for p in objs strings_many bigheap; do ../../tools/run_capped.sh $N $p.py | tr '[]' '()' | diff - <(python3 $p.py); done
    cd ../../tests/manual/dungeon; ../../../tools/run_capped.sh $N main.py | diff - <(python3 -B main.py); cd ../../..
    # 2. tempo e memória, várias vezes, B e N alternados, máquina calma; %R = faltas de página (base: objs 13,6 k, bigheap 26,7 k)
    tools/run_capped.sh /usr/bin/time -f "%U+%S s %M KB %R faltas" $N tarefas/J59_bench/objs.py     # e bigheap, softbody (SOFT_FRAMES=60)
    # 3. instruções (VALGRIND e VALGRIND_LIB como no J53)
    SECS=600 tools/run_capped.sh python3 tarefas/J53_bench/measure.py 5 $B $N -- tarefas/J59_bench/objs.py tarefas/J59_bench/bigheap.py \
      tests/manual/softbody/softbody.py tests/manual/microbench/selffield.py tests/manual/cross_lang_bench/zen/method_call.py \
      tests/manual/cross_lang_bench/zen/for_loop_local.py
    # 4. só se 1-3 passarem: o resto de tarefas/J53_bench/gate_list.txt
    # 5. bateria, precisa dos outros alvos
    tools/build.sh; ./run_tests.sh; bash tests/manual/modapps/run.sh $N
    # 6. GC stress (apaga e refaz build/; compila tudo SEM limites: correr só com a máquina livre) e depois ASAN
    ./run_tests.sh --stress-gc --filter gc

O `measure.py` põe `RLIMIT_AS` de 4 GB. No passo 3, comparar com a primeira versão: selffield **+7,8 %**, for_loop_local **+4,2 %**,
objects +4,1 %, method_call +3,6 %. Se continuarem acima de 1 %, a causa é o `execute` e a versão não passa.

Nunca experimentado: o ramo `ZEN_ASAN`, o `#ifdef ZEN_DEBUG_STRESS_GC` (aborta se um morto tem memória sem `owns`), wasm32, MSVC,
`test_gc_native`, `test_embedding`, `test_bind`, `test_multi_vm`. Na primeira versão, `tests/apps` deu 19 de 19 igual à base, a masmorra
e o `hard.py` iguais ao python3, e o `modapps` com os mesmos 3 DIFF da base (módulo `re` por embutir).

## Passo 3, `& | ^` com constante: retirado
`masks.py` -13,4 % de instruções, mas veio na mesma compilação que piorou o `execute`; não se sabe qual das duas mudanças foi. Voltar a
ele sozinho, depois do resto fechado. `mascaras_constante_parte.patch` tem compilador, opcodes, bytecode 26 e disassembler; faltam no
`vm_execute.inl` as três etiquetas no fim da `dispatch_table` e, antes do `#undef ZEN_CONST_DEOPT`, um caso por operador:
`vb = R[B], k = K[C]`; se `vb` não é int, `ZEN_CONST_DEOPT(k)`; senão `R[A] = val_int(vb op k)`, `++ip`, `NEXT()`.

## Achados fora da tarefa
- `gc_write_barrier` não faz nada entre recolhas (tudo é branco): 0,7 % das instruções do objs. Candidato a sair.
- fakeengine city: 37 M falhas L1 no compilador, sobretudo `Compiler::find_signature` (procura linear) e `VM::find_global`.
