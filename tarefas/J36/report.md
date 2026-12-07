# J36 — relatório

Branch `j36-jogos`, a partir de `origin/main` (2791518). Tudo enviado; **nada foi fundido**.

## O essencial

- O stress "como um jogo" achou o que os testes não achavam: três erros que davam **valores errados sem erro** ou
  rebentavam o processo (149, 155, 156), mais um segfault na secção 0 (140).
- Os jogos dão o mesmo estado no CPython e no zenpy: os 201 scripts do prisma3d (50 cenas, 3000 frames), os 8 jogos novos
  (20 000 frames) e dois deles durante 1 000 000 de frames com caos.
- O que um jogador sentiria é o **coletor**. Com o motor carregado uma recolha custa ~2 ms e um frame que aloca muito faz
  dezenas: a cidade passa dos 100 ms num frame. Está medido e descrito (bugs 161), **não corrigido**.

## Para decidires

1. **Coletor (161).** Marcar só os slots usados das vtables tira até ~36% de cada recolha. É uma mudança no GC com risco
   de use-after-free (cerca de oito sítios escrevem numa vtable), por isso não a fiz numa tarefa de erros.
2. **151**: um atributo posto na instância não tapa um método com o mesmo nome (valor errado sem erro). Corrigir mexe em
   todas as chamadas de método.
3. **145**: `enumerate(v)` e `zip(a, b)` não vêem o que o ciclo muda (mexe no passo de todos os ciclos `zip`).
4. **`math.hypot(x, y, z)`** passou a ser `TypeError` (dava um número errado). Se preferires que calcule, são poucas linhas.

## Erros da VM

| bugs | o quê | gravidade | estado |
|---|---|---|---|
| 140 | `s &= set()` dentro de `for x in s:` | segfault | corrigido |
| 149 | importar um módulo que importa um módulo | segfault | corrigido |
| 155 | herdar de uma classe importada no mesmo ficheiro trocava os campos | crítico | corrigido |
| 156 | `set()` e `range(0)` verdadeiros em `if`/`while`/`not`/`and`/`or` (também no main) | crítico | corrigido |
| 159 | `math.hypot` com 0, 1 ou 3 argumentos calculava com registos antigos | grave | corrigido (`TypeError`) |
| 146 | `getattr`/`hasattr` numa classe não viam variáveis de classe | grave | corrigido |
| 152, 153, 154 | campo só de `self` visível na classe; `None.x = 1`; `repr` de potências de dois | menor | corrigidos |
| 142, 144 | `dict()` de itens que não são pares; ordem de `v[f()] = g()` | menor | corrigidos |
| 136/143 | argumentos a mais (e, nas funções de módulo, a menos) | menor | parcial |
| 145, 151 | ver "Para decidires" | grave | abertos |
| 161 | custo do coletor | desempenho | aberto |
| 135, 141, 147, 148, 150, 157, 158, 160 | ver `bugs.md` | menor | abertos |

Cada correção tem teste em `tests/`.

## Secção 0

Feita com a tua alteração (nenhum ramo novo num caminho quente): operadores de set no sítio e deteção de mudança de
tamanho; `dict()` com itens que não são pares; 133 corrigido sem o bytecode crescer; 136 só onde já havia contagem.
135 e 138 ficaram abertos. Numa nota para trabalho futuro: qualquer sítio de chamada ou de erro novo dentro de
`execute()` muda a atribuição de registos do ciclo inteiro (vi +3% a +13% de instruções em programas sem relação).

## Secção 1 — os 201 scripts num motor falso

`tools/fakeengine/` (README lá). Cada cena construída do seu ficheiro, entradas aleatórias com semente, hash do estado de
cada objeto com script de 100 em 100 frames.

- 3000 frames: 50/50 cenas iguais.
- `.zbc`, 200 frames: 171/171 iguais. A primeira passagem falhou toda e deu o erro 155.
- GC stress com ASAN, 100 frames: 49/50 com recolha a cada 211 alocações; a cena pesada (`prisma-delta-gr2/jogo`) a cada
  10 007, em 20 frames. Sem erros de memória.
  Recolher a **cada** alocação não acaba com o motor carregado (50 minutos sem uma cena de 5 frames), por isso o binário de
  stress passou a aceitar `ZEN_GC_STRESS_EVERY=N` (default 1, como antes; o código só existe nesse binário).

Scripts que o CPython também rejeita (os jogos são só de leitura): `prisma-aranha/espia` lê `Heroi._estado`, que não
existe; `prisma-tank/_house_probe` lê a local `aim` antes de a atribuir.

## Secção 2 — oito jogos

`tools/fakeengine/games/`: tiros, plataformas, roguelike, estratégia (2000 unidades), cartas, luta com rollback,
corridas, cidade com save/load em JSON. 20 000 frames, hashes de 1000 em 1000: **iguais nos 8**. A luta refez ~180 000
frames em rollback sem uma dessincronização.

Para os escrever tive de evitar construções que o zenpy recusa **com erro claro** (não corrigidas):
expressão geradora entre parênteses como argumento (`sorted((x for x in s), key=f)`; a mensagem é só `Expected ')'`),
`frozenset`, `self.match` (palavra reservada), `f(*seq, x)`, `yield a, b` sem parênteses (a mensagem fala de
"multi-assign"), `del nome`, `@property`/`@staticmethod`/`@classmethod`, `yield from`, `dict | dict`, `[*a]`, atribuição e
`del` de fatias, `while ... else`, `__setitem__`/`__call__`/`__iadd__`, e os módulos `copy`, `heapq`, `collections`,
`itertools`, `functools`, `bisect`, `dataclasses`, `typing`.

## Secção 3

### Tempo por frame (zenpy release, ms, depois do aquecimento)

Cada frame faz o mesmo trabalho em todas as corridas, por isso o valor é o menor de duas (tira as paragens da máquina).
O tempo inclui o motor falso.

Os 8 jogos, 20 000 frames:

| jogo | mediana | p99 | pior | frames > 16,7 ms |
|---|---:|---:|---:|---:|
| cards | 0,02 | 0,17 | 4,11 | 0 |
| city | 0,01 | 57,3 | 109 | 1385 |
| fighting | 0,18 | 3,86 | 7,36 | 0 |
| platformer | 0,08 | 1,22 | 3,38 | 0 |
| racer | 0,04 | 0,16 | 4,12 | 0 |
| roguelike | 0,12 | 3,23 | 17,0 | 1 |
| shooter | 0,03 | 0,08 | 5,23 | 0 |
| strategy | 2,26 | 16,1 | 24,1 | 130 |

As 50 cenas do prisma3d, 3000 frames:

| jogo / cena | mediana | p99 | pior | frames > 16,7 ms |
|---|---:|---:|---:|---:|
| bike-racer / menu | 0,64 | 5,52 | 35,6 | 5 |
| bike-racer / estoril | 0,65 | 5,32 | 37,3 | 4 |
| fisica-playground / plano | 0,10 | 0,20 | 4,72 | 0 |
| fisica-playground / carro | 0,08 | 0,19 | 4,30 | 0 |
| fisica-playground / plano_script | 0,17 | 0,27 | 5,25 | 0 |
| fisica-playground / ragdoll | 0,09 | 0,17 | 5,71 | 0 |
| prisma-aranha / jogo | 0,05 | 0,09 | 3,35 | 0 |
| prisma-aranha / bench_a | 0,02 | 0,05 | 3,16 | 0 |
| prisma-aranha / folha | 0,75 | 4,44 | 7,97 | 0 |
| prisma-burnout / rk_21 | 0,27 | 0,58 | 5,58 | 0 |
| prisma-car / estoril | 0,23 | 0,47 | 5,83 | 0 |
| prisma-cmr / stage | 0,14 | 0,24 | 5,57 | 0 |
| prisma-cmr / _show | 0,13 | 0,21 | 7,36 | 0 |
| prisma-delta / menu | 0,04 | 4,59 | 59,0 | 1 |
| prisma-delta / sniper | 0,96 | 4,46 | 8,89 | 0 |
| prisma-delta / marka_breakdown | 0,03 | 0,05 | 3,15 | 0 |
| prisma-delta / mogadishu_mile | 0,02 | 0,04 | 3,99 | 0 |
| prisma-delta / arma_teste | 0,03 | 0,06 | 3,81 | 0 |
| prisma-delta-gr2 / jogo | 42,9 | 414 | 1293 | 2830 |
| prisma-delta-gr2 / tanque_prova | 5,52 | 30,4 | 100 | 89 |
| prisma-delta-gr2 / granada | 0,03 | 0,06 | 15,7 | 0 |
| prisma-fight / fight | 0,36 | 3,94 | 6,69 | 0 |
| prisma-fight / viewer | 0,12 | 0,82 | 9,54 | 0 |
| prisma-final / stage1 | 1,12 | 5,76 | 9,88 | 0 |
| prisma-final / mixamo | 0,78 | 5,44 | 8,12 | 0 |
| prisma-final / pickup | 0,01 | 0,04 | 5,37 | 0 |
| prisma-final / weapon | 0,01 | 0,03 | 4,13 | 0 |
| prisma-fps / level | 0,35 | 3,35 | 7,18 | 0 |
| prisma-fps / door | 0,05 | 0,08 | 4,33 | 0 |
| prisma-fps / enemy | 0,05 | 0,08 | 6,25 | 0 |
| prisma-fps / impact | 0,01 | 0,03 | 3,40 | 0 |
| prisma-gancho / mede | 0,03 | 0,05 | 4,18 | 0 |
| prisma-mx / menu | 0,35 | 0,78 | 11,4 | 0 |
| prisma-mx / boot_camp__yamaha_125 | 0,36 | 0,76 | 10,1 | 0 |
| prisma-racer / none | 0,14 | 0,21 | 5,53 | 0 |
| prisma-rogue / rogue | 0,55 | 3,74 | 6,98 | 0 |
| prisma-rogue / minion | 0,02 | 0,04 | 4,12 | 0 |
| prisma-scifi / level | 0,21 | 2,72 | 3,98 | 0 |
| prisma-scifi / shots | 0,29 | 3,02 | 5,47 | 0 |
| prisma-shoter / arena | 1,80 | 11,6 | 21,6 | 2 |
| prisma-shoter / _fire | 1,40 | 10,9 | 14,4 | 0 |
| prisma-shoter / _fling | 1,64 | 10,9 | 17,6 | 1 |
| prisma-shoter / _hits | 1,57 | 10,1 | 15,5 | 0 |
| prisma-shoter / _kills | 1,62 | 11,2 | 16,0 | 0 |
| prisma-shoter / _perf | 1,48 | 10,6 | 18,0 | 2 |
| prisma-shoter / _pose | 1,14 | 10,4 | 16,1 | 0 |
| prisma-shoter / socom_test | 0,04 | 0,08 | 8,29 | 0 |
| prisma-strike / m1_poder_aereo_ilha | 0,80 | 1,60 | 40,0 | 4 |
| prisma-tank / batalha | 3,23 | 14,3 | 22,7 | 9 |
| prisma-tank / _stress | 3,23 | 15,7 | 21,7 | 20 |

### O que faz os frames longos

Muitas cenas têm milhares de "stutters" pela regra de 3x a mediana só porque a mediana é de microssegundos; o que conta é
o orçamento de 16,7 ms.

- **Coletor.** Na luta, plataformas, roguelike, tank, shoter e na maioria das cenas com trabalho a sério, mais de três
  quartos dos frames lentos são os que recolhem: 2 a 15 ms por recolha, conforme o heap. Uma recolha com o motor carregado: 2,2 ms para 8845 objetos (programa vazio: 0,01 ms);
  36% vtables, 15% sweep, ~8% tabela de strings.
- **Muitas recolhas num frame.** O limiar é `max(2 x vivo, 4 MB)` e um tuplo de dois custa ~190 bytes (CPython 56).
  Cidade: até **75 recolhas num frame**, 1385 frames acima de 16,7 ms, pior 109 ms. Roguelike: até 15 num frame, pior
  17 ms (o CPython faz esses frames em ~3 ms).
- **Chão do coletor** (`gc_tune`): chão maior dá menos pausas e mais longas. Luta: ~3 ms a cada 27 frames passa, com
  64 MB, a ~34 ms de 500 em 500. Cidade (2000 frames): p99 53 → 29 (16 MB) → 14 ms (64 MB). Não mudei o default.
- **Heap grande.** `prisma-strike` tem 174 MB de heap e uma recolha de ~40 ms a cada ~670 frames.
- **Não é a VM:** `bike-racer` e `prisma-delta/menu` carregam uma cena num frame (o CPython demora o mesmo);
  `prisma-delta-gr2/jogo` é a física bruta do motor falso (o zenpy é mais rápido que o CPython: mediana 87 contra 121 ms).

### Sessões longas e caos

`fighting` e `cards`, 1 000 000 de frames, com: 5000 nós criados e destruídos num frame (20 vezes), um script
"recarregado" a meio (10 vezes), uma exceção num `update` de 500 em 500 frames (2009 apanhadas) e recursão de 900.
Sem crash, CPython = zenpy em todos os pontos.

| jogo | heap a 500 000 | heap a 1 000 000 | RSS a 500 000 | RSS a 1 000 000 |
|---|---:|---:|---:|---:|
| fighting | 4 027 534 | 4 027 625 (+0,0%) | 41 160 kB | 42 408 kB (+3,0%) |
| cards | 4 136 079 | 4 132 394 (-0,1%) | 42 212 kB | 42 596 kB (+0,9%) |

Não há reload de módulo de dentro de um script (`forget_script_modules()` é do host, entre corridas, e tem teste em
`test_embedding`): o caos importa uma cópia nova do script com outro nome e passa o nó vivo para ela. As dez são na
primeira metade, porque cada uma deixa um módulo vivo nos dois interpretadores.

### Gémeos em Lua (os dois jogos mais lentos)

`tools/fakeengine/twins/`: só a lógica do jogo, sem o motor e sem entradas, o mesmo gerador escrito em script. Os três
interpretadores acabam no mesmo estado. 20 000 frames, segundos de CPU:

| jogo | zenpy | Lua 5.4 | CPython 3.12 | zenpy / Lua |
|---|---:|---:|---:|---:|
| estratégia | 64,5 | 88,1 | 67,6 | 0,73 |
| cidade | 21,7 | 10,2 | 11,1 | **2,13** |

A cidade passa o limite de 1,5x. Perfil: 26% `gc_collect`, 26% interpretador, 10% `free_obj`, ~10% alocar e realocar,
~5% hash e comparação das chaves-tuplo. O gémeo usa um inteiro como chave de célula (é como se escreve em Lua); o jogo em
Python usa tuplos, que no zenpy são listas de duas alocações.

Dentro do motor falso a diferença é maior: a cidade gasta 8,0 s contra 1,1 s do CPython (2000 frames), quase tudo no
coletor, por causa do custo fixo de cada recolha.

## Portões

Todos com a VM final.

| portão | resultado |
|---|---|
| `tools/fuzz/gate.sh`, seeds por defeito e `GATE_START=700000` | 0 encontrados (2000 programas + 1000 mutantes cada) |
| `./run_tests.sh` release | 260/260 |
| `./run_tests.sh --bytecode` | 260/260 |
| ASAN | 260/260, sem erros |
| GC stress, sozinho | 260/260, sem erros |
| corpora | prisma3d 201/201; packs 720/720 (18 ferramentas de CPython saltadas) |
| `tools/diff_cpython.py` | 1484 iguais, 84 diferentes (main: 1480 e 87); nenhuma regressão |
| speed gate contra main (123751d), 30 programas | pior **+0,07%** (`bench/py/strings.py`) |
| speed gate contra ee87e0e (acumulado desde a J34) | pior **+0,87%** (`bench/py/game_frame.py`) |
| secções 1 e 2 repetidas no fim | 50/50 cenas, 171/171 em `.zbc`, 8/8 jogos |

Onde não segui as regras à letra:

- Em ee87e0e o `speed_gate.sh` antigo foi corrido uma vez por engano e reconstruiu `build_release` e `build` com o `-j` por
  defeito do ninja (dentro do limite de 4 GB). Os números de ee87e0e foram gravados com o script da branch.
- O `gate.sh` corre os programas com os 10 jobs que o próprio script define (compila com `-j4`).

## O que não fiz

- Não fundi.
- O coletor não foi mexido (ver 1 em "Para decidires").
- Os gémeos Lua não guardam o jogo em JSON (o Lua não tem), por isso a versão medida da cidade também não.
