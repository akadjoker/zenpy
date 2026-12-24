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
