# J59 registo

## 2026-12-24, passo 1: medir (sem código novo)

`zen.09a5547`, valgrind callgrind com `--cache-sim=yes`, L1 32K/8 e o L2 real da máquina (512K/8) no lugar do LL; `split.py` separa
o custo por função e, dentro do `gc_collect`, por endereço (marcar / varrer, que o clang põe em linha). A estimativa em ciclos é
`Ir*0,35 + falhas L1*10 + falhas L2*30`; **não conta a pré-carga do hardware**, que ajuda o varrimento sequencial: o ganho real é
menor do que a percentagem diz, por isso a decisão final é pelo tempo.
