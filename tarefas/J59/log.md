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

## Segunda versão (à espera da vez de compilar)
- `& | ^` com constante retirado; `obj_owns` fora do `execute` (`zen_alloc_owned`).
- As regiões ficam até ao que os objetos podem crescer antes da próxima recolha (`arena_obj_trim`).
