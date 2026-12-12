# J48: dicts, sets e listas pequenos ocupam menos: log   (Opus, 2026-12-11)

Ramo `j48-contentores-pequenos`, a partir do `main` `4c2b3ca` (merge da J47). Binário de base: o `build-release` do
`main`, copiado para `zen_base` antes da mudança. Tudo corrido a partir do scratchpad (ext4), com `ulimit -v 4 GB`.
A máquina é partilhada: durante a tarde outra sessão correu um teste de carga do zenWebView (`wl2.sh`, 10+ ciclos
`while :; do :; done`, load average até 18). As medições que contam foram feitas com o load abaixo de ~3, sempre
com a base e o binário novo **alternados** na mesma janela de tempo (um binário a seguir ao outro, várias vezes).

## 1. O que mudou

`libzen/src/memory.cpp`:
- **Maps e sets:** o primeiro crescimento passa a 4 nós (eram 16) e 8 buckets (eram 16). Depois duplicam como antes.
  A carga máxima dos buckets (7/8) não mudou.
- **Os arrays de nós e de buckets dos maps e sets vêm da arena** (`table_realloc`/`table_free`, que nunca recolhem),
  em vez do `malloc`/`realloc`. Até 640 B (16 nós de map, 26 de set) um crescimento é tirar um bloco de uma lista
  livre, copiar e devolver o antigo. Acima disso a arena passa ao `malloc`, como antes.
- **`gc_blacken` de um map** percorre os nós só até `free_head`: os nós a seguir nunca foram usados desde a última
  compactação ou `map_clear` (o `map_compact_nodes` e o `map_clear` põem-nos a `nil`, o `map_alloc_node` só dá o
  `free_head`). Os sets usam uma lista livre e continuam a percorrer até `capacity`.
- **`map_reserve(gc, map, n)`** novo (em `memory.h`): espaço para `n` chaves num map vazio, numa alocação de nós e
  numa de buckets.
- **Listas: ficam com a capacidade inicial de 8.** Ver a secção 3: começar em 4 tornava 14 % mais lentas as listas
  feitas com 5 a 8 `append`, para poupar 64 B nas de até 4.

`libzen/src/builtin_json.cpp`: o `json.loads` junta os itens de cada objeto e lista numa pilha do parser e cria-o
no tamanho final (`map_reserve` + `map_set`; `new_array_inline` + `array_push_n`). É seguro porque nada recolhe
durante o parse (as alocações não recolhem e o parse não chama código do script). Uma chave repetida fica na
primeira posição com o último valor, como no CPython.

Outros sítios que assumissem 16 ou 8: nenhum. O `map_clear`/`set_clear` mantêm os arrays e não assumem tamanhos; a
cópia de dicts, os dicts dos módulos, das classes e o `**kw` passam todos pelo `map_set`.

## 2. Tamanhos (`tests/manual/sizes/sizes.py`)

Bytes por objeto (100 000 de cada, `collect()` + `mem_used()`, menos os 16 B da referência na lista):

| objeto | base | J48 |
|---|---|---|
| dict 1 chave | 773 B | **261 B** |
| dict 4 chaves | 773 B | **261 B** |
| dict 8 chaves | 1029 B | **709 B** |
| dict 20 chaves | 2117 B | 2117 B |
| set 1 | 517 B | **197 B** |
| set 8 | 517 B | **325 B** |
| lista com 3 `append` | 165 B | 165 B |
| `[f, f, f]` literal | 101 B | 101 B |
| instância com 3 campos | 101 B | 101 B |

## 3. Tempos

### O que a tarefa pedia (secção 1), base e J48 corridas uma a seguir à outra

`/usr/bin/time`, 3 corridas de cada (tempo / pico de memória):

| app | base | J48 |
|---|---|---|
| physics3d | 9,69 / 11,19 / 10,48 s, ~9 950 KB | 9,12 / 9,11 / 9,90 s, ~9 840 KB |
| sqldb | 2,35 / 2,59 / 2,62 s, ~13 330 KB | 2,30 / 2,43 / 2,46 s, ~13 010 KB |
| logpipe | 0,05 ×3 s, ~7 100 KB | 0,04 ×3 s, ~6 990 KB |
| textserver | 0,01 ×3 s, ~6 260 KB | 0,00–0,01 s, ~6 200 KB |
| game | 0,44 / 0,40 / 0,44 s, ~13 300 KB | **0,33 / 0,36 / 0,33 s, ~10 460 KB** |

Micro-teste da tarefa (`micro.py`: dict de 100 000 chaves, set de 100 000, lista de 1 000 000 com `append`, depois
200 000 dicts de 2 chaves), 4 corridas alternadas:

| | base | J48 |
|---|---|---|
| contentores grandes | 34,3 / 33,7 / 35,1 / 36,1 ms | 34,2 / 33,4 / 32,7 / 33,7 ms |
| 200 000 dicts pequenos | 129,7 / 126,6 / 140,3 / 141,4 ms | **51,8 / 52,9 / 50,0 / 55,9 ms** |
| page faults | 46 760 | 20 305 |

Motor falso (`--frames 3000`, 2 corridas alternadas; `heap` é a memória viva depois de um `collect()`, medida numa
cópia do `run.py` no scratchpad: o `heap` do relatório normal é uma fotografia sem recolha e muda com o ponto do
ciclo do GC em que a corrida acaba):

| | base | J48 |
|---|---|---|
| city p99 | 4,00 / 3,97 ms | 3,80 / 3,78 ms |
| city mediana dos frames com GC | 3,66 / 3,63 ms (90 frames) | 3,54 / 3,55 ms (92) |
| city pior frame | 8,97 / 8,98 ms | 9,52 / 9,70 ms |
| city memória viva | 4 307 kB | 4 233 kB |
| strategy mediana | 1,79 / 1,79 ms | 1,77 / 1,76 ms |
| strategy p99 | 3,44 / 3,43 ms | 3,42 / 3,39 ms |
| strategy mediana dos frames com GC | 3,21 / 3,32 ms (74) | 3,04 / 3,10 ms (75) |
| strategy pior frame | 4,34 / 4,38 ms | 4,69 / 4,65 ms |
| strategy memória viva | 4 460 kB | 4 393 kB |

O pior frame da city é o save do frame 2999 (`json.dumps` + `json.loads` + `to_dict`/`from_dict`). Na corrida
normal cai lá uma recolha no binário novo; na corrida que marca as recolhas o mesmo frame dá 8,7 ms na J48 contra
9,7 ms na base (com 2 recolhas). Os saves dos frames 1999 e 2499 dão igual ou melhor. O mesmo save isolado
(`save.py`, melhor de 15): 7,9–8,1 ms contra 8,2–8,3 (com `indent`: 8,2 contra 8,5). Com a memória viva menor, o
limiar (que não mexemos) baixa e há 1 ou 2 recolhas a mais, mais curtas: é aí que o pior frame se mexe.

### Micro-testes por tamanho (feitos para encontrar os casos piores), melhor de 7, base → J48

- dict feito chave a chave, 20 000 dicts: 1 chave 2,03 → 1,13 ms; 3: 2,61 → 1,68; 5: 3,17 → 2,52;
  8: 4,23 → 3,77; 9: 4,54 → 4,48; 12: 5,41 → 5,34; 16: 7,89 → 7,10.
- set: 1: 2,68 → 1,72; 3: 3,42 → 2,44; 5: 4,16 → 3,44; 9: 5,80 → 5,72; 16: 9,53 → 8,97.
- `dict(zip())` + `set()` + `list()` + compreensão de dict: 1: 12,4 → 8,5; 5: 16,8 → 13,3; 16: 32,0 → 28,8.
- `json.loads` de 4 000 objetos de 8 chaves com uma lista de 6 (recolha fora do tempo): 2,98 → 2,68 ms (−10 %).
- **Pior caso que fica:** um dict de 9 a 16 chaves feito chave a chave num ciclo apertado (o `to_dict` da city:
  literal de 1 chave + 8 `getattr`) dá **+5 %** (1 200 dicts: 0,43 → 0,45 ms), porque faz mais um crescimento
  (8 → 16 nós, ~20 ns). Com 8 chaves dá igual. No save inteiro fica abaixo do que se ganha no resto.

### O caminho até aqui (o que se mediu e se deitou fora)

1. **Só os tamanhos iniciais (4 nós, 4 buckets, listas 4), com `malloc`:** dicts pequenos muito mais leves, mas um
   dict feito chave a chave ficou +27 % com 5 chaves e +65 % com 9 (4,6 → 7,6 ms): cada crescimento é um `realloc`
   dos nós, um dos buckets e o rebuild das cadeias, ~75 ns. O `json.loads` +12 %.
2. **Buckets a 16 desde o início, nós 4 → 8 → 16:** 4 → 8 ficou barato (o `realloc` mantém os índices, não é preciso
   refazer as cadeias), mas 8 → 16 (320 → 640 B) continuou a custar ~115 ns: blocos dessa ordem saem das listas do
   glibc que o tcache não cobre.
3. **Nós 4 → 16 diretamente:** ~28 ns, mas os dicts de 5 a 8 chaves perdiam o ganho de memória e ainda ficavam +17 %.
4. **Arena para os arrays dos maps e sets:** todos os crescimentos até 640 B ficam baratos; os dicts pequenos passam
   a ser mais rápidos do que na base. Com buckets a começar em 4 sobravam 3 rebuilds até às 9 chaves (+5 % com 9 e
   12); com **8 buckets** (mais 16 B) os 9 e 12 empatam e o resto melhora. Os sets seguem o mesmo.
5. **Listas a 4:** a lista de 3 `append` desce de 165 para 101 B, mas as de 5 a 8 `append` ficam +14 % (2,18 →
   2,48 ms; o crescimento das listas passa pelo `array_push_slow`/`zen_realloc`). Fora do limite de 2 %: ficam a 8.
6. **`json.loads` no tamanho final:** tirou o custo dos crescimentos dentro do parse.

Uma armadilha nas medições: numa primeira volta o build do `json.loads` tinha falhado (`ct::vector` em vez de
`ct::Vector`) e o `grep ... | head` escondeu o erro; o binário medido era o anterior. Daí em diante cada build foi
verificado sem `head`.

**Um efeito do glibc que não é desta mudança:** num micro-teste que repete 15 vezes o dict de 100 000, o set de
100 000 e a lista de 1 000 000 (`micro3.py`), a lista ficou 13,5 → 21 ms, com 19 000 → 65 000 page faults. Sozinha a
lista dá igual nos dois (13,5 ms). Com `MALLOC_TRIM_THRESHOLD_=134217728` a base também vai para 21 ms, e com
`MALLOC_TOP_PAD_=67108864` os dois dão 13,5 ms: é o limiar dinâmico do `mmap` do glibc, que, conforme a ordem dos
`free` anteriores, deixa a lista de 16 MB crescer por `mremap` (sem cópia) ou pelo heap (com cópia e faults). No
`micro.py` da tarefa o efeito vai ao contrário (base 46 760 faults, J48 20 305). Os experimentos com `malloc` (passo 3
acima) também o mostravam. Não mexemos no alocador do sistema.

## 4. Verificação

- Bateria (`run_tests.sh`, `build-release`, a partir do ext4): **350 de 350**, e **350 de 350** com `--bytecode`.
- Teste novo `tests/222_json_loads_sized.py` (chave repetida, vazios, aninhados, 40 chaves, listas de 9 e 100, e
  crescimento depois do `loads`; valores do CPython): ok no Release, no GC stress `EVERY=7` e no ASAN.
- `run_real_apps.sh` em Release: **all ok** (25 linhas), digests do gamehost iguais (pong `00f532be206ecd5e`,
  shooter `1306f9c1ecab38a4`, reload `e9e6614fccb3769d`).
- `build-stress`, `ZEN_GC_STRESS_EVERY=50 --small`: tudo ok menos o `physics2d`, que dava `TIMEOUT` (120 s). A base
  compilada da mesma maneira (numa worktree do `main`, Debug com `-DZEN_DEBUG_STRESS_GC`) também dá `TIMEOUT`: os
  31,5 s da J45 foram com outro build. O `physics2d` era a única app sem nível pequeno: ganhou `P2D_FRAMES`
  (`--small` corre 300 frames, o normal continua a 900). Com ele: **ok (45,5 s)**. A J48 contra a base no mesmo
  build de stress, `EVERY=200`: sqldb 7,1 contra 6,9 s, softbody 3,1 contra 3,1 s (com a máquina calma; com o teste
  de carga da outra sessão os tempos tinham ido a 90 s, nos dois).
- Valgrind não está instalado; no lugar dele o ASAN (`build-asan`, `--small`). As 19 apps deram ok à primeira; os
  seis jogos do gamehost davam `CRASH`: um erro do host de teste, mais antigo do que a J48 (bug 185, leitura para lá
  da tabela do `math`, que o valgrind da J45 não via). Corrigido: **all ok**.

## 5. Ficheiros

- `libzen/src/memory.cpp`, `libzen/include/zen/memory.h` (`map_reserve`), `libzen/src/builtin_json.cpp`.
- `libzen/include/zen/module.h`: o comentário do `NativeLib` (as tabelas não terminam em nulo).
- `tests/manual/gamehost/gamehost.cpp` (bug 185), `tests/manual/physics2d/physics.py` (`P2D_FRAMES`),
  `tests/manual/run_real_apps.sh` (`--small` com 300 frames do `physics2d`).
- `tests/manual/sizes/sizes.py`, `tests/222_json_loads_sized.py`.
- `CHANGELOG.md` (`## Unreleased`), `bugs.md` (Round 24, bug 185).
