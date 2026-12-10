# J41 (zenpy): varrer por páginas da arena, sem a lista `gc_next`   (plano, 2026-12-11)

Ramo `j41-gc-paginas`, a partir do `j39-vm` (9b33a80). Registo em `tarefas/J41/log.md`.

## Porque não as recolhas jovens primeiro

Medido no 9b33a80 com um contador provisório no `gc_sweep` (os recém-nascidos são o prefixo de `gc->objects` até à cabeça
da recolha anterior):

| programa | recolhas | novos | sobrevivem (bytes) | velho vivo por recolha |
|---|---|---|---|---|
| physics2d `physics.py` | 3117 | 2985 MB | 2,9 % | 0,20 MB |
| softbody | 1181 | 1141 MB | 2,5 % | 0,11 MB |
| logpipe | 31 | 12 MB | 9,6 % | 0,07 MB |
| cas | 47 | 23 MB | 1,7 % | 0,10 MB |
| sqldb | 447 | 177 MB | 2,4 % | 0,51 MB |
| fakeengine city (3000 frames) | 199 | 195 MB | 1,7 % | 0,75 MB |
| fakeengine strategy | 104 | 358 MB | 1,7 % | 1,06 MB |
| fakeengine roguelike | 89 | 81 MB | 1,4 % | 0,64 MB |

(o "velho vivo" conta só o `obj_size` dos objetos, sem os dados de listas e dicts.)

Perfil do `city` (`perf record`, 3000 frames): `gc_collect` 18,2 % do total, dos quais 60 % é o laço do sweep (a leitura da
cor do objeto seguinte na lista, falha de cache), mais `free_obj` 5,8 % e `arena_free` 5,1 %. **Libertar os mortos ≈ 22 %
do tempo, marcar ≈ 8 %.** Uma recolha jovem só corta a marcação dos velhos; os 97-98 % que morrem continuam a ser
libertados um a um pela lista. O zenjs chegou ao mesmo (`zenjs/tasks/gc-f3.md`, G1: o varrimento custa 1,1-2,8× a marcação).

Tentado e posto de parte: `__builtin_prefetch` do objeto seguinte no `gc_sweep` (softbody, physics2d, sqldb, logpipe: dentro do
ruído de ±5 % com load 4-6, nos dois sentidos).

## O desenho

Os objetos passam a viver em páginas só de objetos. O sweep percorre as páginas por ordem de endereço, em vez da lista.

- **P0. Páginas de objetos.** Uma segunda família de chunks na `Arena`, só para objetos (`arena_alloc_obj`/`arena_free_obj`),
  com as mesmas classes de tamanho. Os dados (listas, nós de dicts, campos fora de linha) ficam nos chunks de hoje. Num
  bloco livre de uma página de objetos o byte 1 (o `color` do `Obj`) é `GC_FREE` e o ponteiro da lista livre vai no
  offset 8, para o sweep distinguir livre de vivo sem bitmap. Objetos acima de 640 bytes: `malloc` com uma lista própria
  (são poucos).
- **P1. Sweep por página.** Para cada página: cada bloco branco morre. Só chama `free_obj` se o tipo tiver memória própria
  ou destrutor (lista, dict, set, buffer, fiber, instância com campos fora de linha ou nativa, string internada para sair da
  tabela); os outros (instância com campos em linha, range, método ligado, upvalue, closure sem upvalues) vão direto para a
  lista livre. A lista livre de cada classe é refeita por ordem de endereço, e a alocação seguinte fica sequencial.
  Uma página toda livre volta ao sistema quando houver mais de N livres.
- **P2. Tirar o `gc_next`.** O cabeçalho passa de 16 para 8 bytes (cada objeto perde 8 bytes). Os ~20 sítios que
  registam objetos à mão (`vm.cpp`, `vm_execute.inl`, `vm_dispatch.cpp`, `bytecode.cpp`) passam por uma só função.
  `mem_info`/`gc_stats` e `gc_sweep_all` percorrem as páginas.
- **P3. Medir de novo e decidir as recolhas jovens.** Com o sweep barato, a marcação passa a ser a maior parte de cada
  recolha nos programas grandes (bug 161). Uma recolha jovem nesse desenho varre só as páginas com recém-nascidos e
  precisa de uma barreira completa (hoje `gc_write_barrier` em 12 sítios). Plano à parte, com os números da P2.
  **Decidido (2026-12-10):** não. Com o sweep por páginas a marcação é ~6 % do city e ~3 % do softbody; o maior
  custo que sobrava era libertar os dados dos tuplos. Em vez disso:
- **P4. Listas com os valores dentro do objeto.** Um literal de lista ou tuplo até 8 itens, e os pares dos nativos,
  numa só alocação. city −24 % de ciclos. Ver o registo.

## Medir

Cada passo, contra a base, melhor de 3, `cycles:u` e `instructions:u`, com a máquina calma (load ao lado):
softbody (`SOFT_FRAMES=120`), physics2d `physics.py`, sqldb, logpipe; `fakeengine --own --games city,strategy --frames 3000
--session times --jobs 1` (mediana, p99, frames com GC); RSS máximo. Um passo que não mexe os números não entra.

Antes de cada commit: as demos (`tests/manual/*`) iguais ao CPython em release, ASAN e GC stress (tamanhos pequenos, menos de
um minuto). Uma suite completa só no fim.
