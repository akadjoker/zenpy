# J46: um motor de física 3D em zenpy   (Opus, 2026-12-11)

**Objetivo.** Escrever em zenpy um motor de física 3D a sério: corpos rígidos com formas convexas, colisão
GJK/EPA, um solver de contactos com juntas, corpos moles acoplados aos rígidos e uma API de nós ao estilo dos motores.
O motor tem de dar exatamente o mesmo que o CPython. É uma app real, não uma sonda: o que interessa é o código com a
forma de um motor (vários módulos, hierarquias de classes, dicts com tuplos como chave, callbacks, geradores, estado
guardado e recarregado), que nenhuma app atual tem. Os bugs que aparecerem corrigem-se. A tarefa acaba com a app no
`run_real_apps.sh` e o ramo pronto para o merge.

**O que já existe e não se repete:** `tests/manual/softbody` (XPBD 2D, pano, geleia de tetraedros, caixas contra o
chão, uma corrente) e `tests/manual/physics2d`. Lê os dois antes. O motor novo é maior e tem outra forma: formas
arbitrárias umas contra as outras, broadphase, contactos persistentes, ilhas, juntas e corpos moles a tocar nos
rígidos.

**Ramo:** `j46-fisica3d`, a partir do `main` (`3642d89`).

**Regras:**
- Um build de cada vez (`pgrep -x ninja`), com `nice`, e nenhuma corrida isolada acima de ~2 min. Há um nível
  pequeno (`P3D_LEVEL=small`) para o GC stress e o valgrind.
- Corre a partir de uma pasta em ext4 (o disco do repositório é NTFS) e com o teto de memória dos READMEs.
- Só `math`, `os` e `json`, e os módulos do próprio motor.
- Tarefa, log (`tarefas/J46/log.md`) e README em PT-PT. Commits em inglês, sem linhas de atribuição.

## 0. Bug 59 e o `bugs.md` (feito pelo Opus; só falta o commit)

Está numa worktree à parte, no ramo `j46-bug59` (a partir do `main`):
`/tmp/claude-1000/-media-ctw04578-data-projects-zen-zenpy/7564cf51-5c3e-42f5-a2dd-7eb363c1fb26/scratchpad/wt59`.
- **59 corrigido:** o offset de `unpack_from` e `pack_into` é `int64_t` (antes dava SIGSEGV perto de 2^31). Teste
  `tests/214_struct_offset_bounds.py`, igual ao `python3`. Bateria: 341/341.
- **62:** marcado como CORRIGIDO na J37 (`c798967`).
- **161:** atualizado com os números atuais.
- **Lista de auditoria antiga:** os cabeçalhos passaram a `####`.

Faz o commit na worktree (`git -C <worktree> add libzen/src/builtin_struct.cpp bugs.md tests/214_struct_offset_bounds.py`,
sem o `bin/`), com uma mensagem em inglês. No fim da J46, faz o merge do `j46-bug59` no `j46-fisica3d`; se houver
conflito no `bugs.md`, ficam as duas partes. Depois remove a worktree (`git worktree remove`).

## 1. O motor (`tests/manual/physics3d/`)

Vários módulos importados uns pelos outros (não um ficheiro só), por exemplo `vmath.py`, `shapes.py`, `broad.py`,
`narrow.py`, `solver.py`, `joints.py`, `soft.py`, `world.py`, `nodes.py`, e um `main.py` com as cenas. Pelo menos:

- **Matemática:** `Vec3`, `Quat` e `Mat3` com operadores (`__add__`, `__mul__`, `__neg__`, `__getitem__`,
  `__eq__`/`__hash__` onde fizer sentido), inversa e transposta, e `Transform`.
- **Formas,** numa hierarquia `Shape` → `Sphere`, `Box`, `Capsule`, `ConvexHull`, cada uma com `support(d)`, `aabb()`
  e massa/inércia. A `ConvexHull` é construída a partir de pontos. Há também um terreno em grelha de alturas
  (heightfield), estático.
- **Broadphase:** uma árvore dinâmica de AABBs (inserir, remover, mover com margem, consulta de pares). Confirma-a
  contra a força bruta numa das cenas.
- **Narrowphase:** GJK para a distância e a interseção, EPA para a normal e a profundidade, casos rápidos
  esfera-esfera e esfera-caixa, e raycast contra todas as formas.
- **Contactos persistentes:** um manifold de até 4 pontos por par, guardado num dict com a chave `(id_a, id_b)`, e o
  warm starting.
- **Solver:** impulsos sequenciais com atrito (dois eixos), restituição e Baumgarte (ou split impulse).
- **Juntas:** esférica, dobradiça com limites e motor, deslizante e mola.
- **Ilhas e sono:** union-find sobre os contactos e as juntas; uma ilha parada adormece e acorda quando lhe tocam.
- **Corpos moles:** XPBD com tetraedros (volume) e pano. Têm colisão contra as formas rígidas nos dois sentidos (o
  mole empurra o rígido) e autocolisão do pano por hash espacial.
- **Eventos:** callbacks `on_contact_begin`/`on_contact_end` registados pelo jogo; um deles cria e destrói corpos
  durante o passo, adiados até ao fim do passo como num motor real.
- **Nós ao estilo Godot:** `class Node` com filhos, `_ready()` e `_physics_process(dt)`. Os scripts de jogo são
  classes que estendem `RigidBody3D`, `Area3D` (com deteção de entrada e saída) e `CharacterBody3D` (`move_and_slide`
  com degraus e rampas).
- **Gravar e carregar:** o estado do mundo vai para JSON a meio de uma cena; o mundo recarregado e o original
  continuam lado a lado e têm de dar o mesmo hash até ao fim.

**Cenas** (em `main.py`, com `P3D_LEVEL` normal ou small):
1. uma pilha e uma pirâmide de caixas;
2. uma chuva de formas mistas sobre o heightfield;
3. um ragdoll de cápsulas com juntas e limites;
4. um veículo com rodas em dobradiças com motor;
5. geleia e pano sobre rígidos, com o pano a rasgar;
6. o jogo de nós: personagem, áreas, gatilhos que criam e destroem corpos;
7. gravar, carregar e comparar.

**Saída:**
- A cada N passos, uma linha por cena com um hash do estado (posições e velocidades arredondadas com `"%.6f"`),
  mais algumas contagens (pares, contactos, ilhas, corpos a dormir).
- Imprime só strings formatadas por ti. Não imprimas tuplos (o zen escreve-os como listas), nem a ordem de iteração
  de um `set` (ordena primeiro).
- Não uses `sum()` de floats, `math.hypot` nem `math.dist` (divergências documentadas). Faz as somas à mão.
- O nível normal fica abaixo de ~20 s no zen em Release; o small abaixo de ~3 s.

## 2. Contra o CPython, em três modos

Acrescenta o `physics3d` ao `tests/manual/run_real_apps.sh` (o nível normal e o `--small`) e corre-o nos três modos
da J45:
- Release;
- `build-stress` com `ZEN_GC_STRESS_EVERY=50 --small`;
- valgrind `--small`, com 0 erros e 0 fugas "definitely lost".

Depois corre de novo o script completo em Release, para ver que as outras apps continuam `ok`.

**Tempos por frame:** uma corrida no Release só com o zen, `P3D_TIMES=1`, que mede cada `_physics_process` do mundo
inteiro (mediana, p99, pior frame e número de recolhas do GC, se o zen as expuser). Os números vão para o README.
Não é para otimizar; é para sabermos.

## 3. Corrigir o que aparecer

- Para cada diferença, crash ou erro de memória:
  - reduz o caso a um reprodutor mínimo;
  - escreve uma entrada no `bugs.md` a partir do **182**, com a causa;
  - faz a correção, com um teste em `tests/` que falha sem ela.
- Uma diferença que seja do motor (um bug teu, que o CPython também tem) corrige-se no motor e não vai para o
  `bugs.md`.
- Não mudes o motor para fugir a um bug do zen. Primeiro reduz e regista; só depois, se for preciso, continua com um
  contorno marcado `# bug N`.
- **Regra de paragem:** pára e diz-me antes de continuar se:
  - um bug pedir uma mudança de desenho (mais de ~100 linhas na libzen, ou o formato do bytecode);
  - aparecerem mais de 6 bugs;
  - o motor passar de ~5000 linhas.

## Pronto quando
- O `physics3d` dá `ok` nos três modos no `run_real_apps.sh`, e as outras apps continuam `ok` em Release.
- Os bugs novos estão corrigidos, com teste.
- A bateria completa passa uma vez (`./run_tests.sh`, a partir de uma pasta em ext4).
- O README da app tem o que o motor faz, como correr, os tempos por frame e o que apareceu.
- O log `## J46` tem a tabela dos três modos e a lista dos bugs.
- Commits no `j46-fisica3d`. **Não faças o merge:** eu revejo e digo quando.
