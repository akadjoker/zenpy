# Motor de física 3D (teste contra o CPython)

Um motor de física 3D em Python puro, com a forma de um motor (vários módulos, hierarquias de classes, dicts com
tuplos como chave, callbacks, geradores, estado gravado e recarregado), só com `math`, `os` e `json`. O mesmo código
corre no CPython e no zen e a saída tem de ser igual linha a linha. ~4660 linhas.

| módulo | o quê |
|---|---|
| `vmath.py` | `Vec3`, `Quat`, `Mat3` (inversa, transposta, linhas por `m[i]`), `Transform`, o hash FNV-1a da saída |
| `shapes.py` | `Shape` → `Sphere`, `PolyShape` → `Box`/`ConvexHull`/`Triangle`, `Capsule`, `Heightfield`: suporte, AABB, massa e tensor de inércia, raycast, distância com sinal. A `ConvexHull` faz-se a partir de pontos (planos por força bruta, faces ordenadas, massa e inércia por tetraedros, pontos repetidos tirados por um `set` de `Vec3`) |
| `broad.py` | árvore dinâmica de AABBs com caixas gordas, rotações de equilíbrio, pares, raycast e a verificação por força bruta |
| `narrow.py` | GJK (distância, pontos testemunha e interseção), EPA, esfera-esfera, esfera-caixa, esfera-triângulo, recorte de faces (até 4 pontos), cápsula deitada numa face, terreno por triângulos |
| `body.py`, `solver.py` | o corpo rígido; manifolds persistentes no dict `(id_a, id_b)`, warm starting, impulsos sequenciais com atrito em dois eixos, restituição e Baumgarte |
| `joints.py` | esférica com cone, dobradiça com limites e motor, deslizante com limites, mola |
| `soft.py` | XPBD: geleia de tetraedros (volume) e pano (esticar, flexão, rasgar, autocolisão por hash espacial); colisão contra os rígidos nos dois sentidos |
| `world.py` | o passo: forças, broadphase, narrowphase, eventos `on_contact_begin`/`on_contact_end`, ilhas por union-find, sono e acordar, solver, posições, corpos moles; criar e destruir corpos durante o passo fica adiado para o fim; raycast, consulta por forma; gravar e carregar em JSON |
| `nodes.py` | `Node` (filhos, `_ready`, `_physics_process`, `get_node`, sinais, `queue_free`, `walk()` como gerador), `SceneTree`, `RigidBody3D`, `StaticBody3D`, `Area3D` (entrada e saída), `CharacterBody3D` (`move_and_slide` com degraus, rampas e agarrar ao chão) |
| `main.py` | as sete cenas |

Cenas: `stack` (pilha de 8 e pirâmide de 15 caixas, raios), `rain` (24 formas mistas sobre um heightfield 12×12, a
broadphase comparada com a força bruta em cada passo), `ragdoll` (dois bonecos de 11 corpos com esféricas com cone e
dobradiças com limites), `vehicle` (chassis e 4 rodas em dobradiças com motor, que invertem a meio; elevador num
trilho deslizante segurado por uma mola), `soft` (geleia sobre uma esfera e uma caixa, pano preso nos cantos que rasga
com uma caixa pesada, pano pendurado numa barra que dobra sobre si), `game` (o jogo de nós: personagem que segue
pontos por um gerador, rampa, degraus, áreas que fazem nascer caixas e uma bomba; a bomba, num callback de contacto,
sai do mundo e cria três estilhaços dentro do passo; zona que mata, plataforma de salto), `save` (grava a meio, carrega
e continua os dois mundos lado a lado; o JSON regravado é igual e os hashes também até ao fim).

A cada N passos, uma linha por cena com o hash do estado (`"%.6f"` das posições, rotações e velocidades) e contagens
(corpos, pares, manifolds, contactos, ilhas, a dormir).

## Correr

De uma pasta em ext4, com teto de memória (o script `tests/manual/run_real_apps.sh` já o faz):

    python3 .../physics3d/main.py > a; build-release/bin/zen .../physics3d/main.py > b; diff a b

- `P3D_LEVEL=small`: cenas mais pequenas (GC stress e valgrind).
- `P3D_ONLY=rain`: uma cena só.
- `P3D_TIMES=1`: mede cada passo do mundo (o `step` do mundo, ou o `physics_frame` da árvore de nós no jogo, que inclui
  os `_physics_process`) e o número de recolhas do GC (`gc_stats()`, só no zen). Usa `time.perf_counter`; a saída
  deixa de ser comparável.

| nível | zen (Release) | CPython 3.12 |
|---|---|---|
| normal | 5,4 s | 10,4 s |
| small | 0,9 s | 1,7 s |

## Os três modos (2026-12-11, `run_real_apps.sh`)

| modo | resultado |
|---|---|
| Release, nível normal | ok (5,4 s) |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50`, `--small` | ok (9,4 s) |
| valgrind, `--small` | ok (22,4 s): 0 erros, 0 fugas "definitely lost" |

## Tempos por frame (zen Release, `P3D_TIMES=1`, nível normal)

| cena | passos | mediana | p99 | pior | média | recolhas (máx. num passo) |
|---|---|---|---|---|---|---|
| stack | 240 | 0,04 ms | 14,2 ms | 14,5 ms | 2,1 ms | 183 (5) |
| rain | 300 | 6,7 ms | 13,9 ms | 14,1 ms | 6,8 ms | 770 (5) |
| ragdoll | 300 | 5,8 ms | 8,2 ms | 8,5 ms | 5,4 ms | 754 (4) |
| vehicle | 300 | 0,7 ms | 1,4 ms | 1,6 ms | 0,8 ms | 104 (1) |
| soft | 200 | 2,5 ms | 2,8 ms | 2,8 ms | 2,5 ms | 150 (1) |
| game | 420 | 1,6 ms | 2,9 ms | 3,3 ms | 1,5 ms | 292 (2) |
| save | 250 | 0,2 ms | 1,7 ms | 1,7 ms | 0,6 ms | 64 (1) |
| todas | 2010 | 1,6 ms | 13,5 ms | 14,5 ms | 2,8 ms | 2317 (5) |

O pior passo é o início da pilha (33 manifolds, 132 contactos, antes de as caixas adormecerem); a mediana da pilha é
quase zero porque depois disso está tudo a dormir. O CPython, na mesma máquina, leva cerca do dobro em cada cena
(mediana 2,9 ms, p99 24,4 ms, pior 32,3 ms). Não foi otimizado: é para se saber.

## O que apareceu

Nenhum bug do zen: à primeira corrida a saída foi igual à do CPython nos dois níveis, e os três modos deram `ok`.
Os erros que apareceram eram do motor (o CPython fazia o mesmo) e foram corrigidos no motor: os pares entre corpos a
dormir saíam da broadphase e perdiam o manifold; o filtro dos contactos do terreno tinha o sinal trocado (tudo
atravessava o chão); a restrição de volume tinha um fator 6 a mais (a geleia explodia); o impulso devolvido ao rígido
pelas partículas contava a mesma penetração em cada sub-passo (o peso subia acima de onde partiu).
