# J46 — registo

Tarefa: `tarefas/J46_fisica3d.md`. Ramo `j46-fisica3d` a partir do `main` (`3642d89`).

## J46

### 1. O motor (`tests/manual/physics3d/`)
- 11 módulos, 4661 linhas (4060 sem linhas em branco): `vmath`, `shapes`, `broad`, `narrow`, `body`, `solver`,
  `joints`, `soft`, `world`, `nodes`, `main`. Só `math`, `os` e `json` (o `time` só com `P3D_TIMES=1`). O que cada
  um faz está no README da app.
- Sete cenas: pilha e pirâmide, chuva de formas mistas sobre um heightfield (broadphase contra força bruta em cada
  passo: 0 diferenças), ragdolls, veículo com rodas em dobradiças com motor e elevador de mola num trilho, geleia e
  panos (um rasga, outro dobra sobre si numa barra), o jogo de nós, gravar/carregar/comparar.
- Coisas da linguagem que o motor usa de propósito: operadores (`__add__`, `__mul__`, `__rmul__`, `__neg__`,
  `__truediv__`, `__getitem__` de `Vec3` e `Mat3`), `Vec3` num `set` (`__eq__`/`__hash__`, para tirar pontos repetidos
  do invólucro), dicts com tuplos como chave (manifolds, arestas da EPA, cache de triângulos, hash espacial do pano),
  `set` de tuplos ordenado (pares, eventos), geradores (folhas da árvore, `Node.walk()` recursivo, a "IA" do
  personagem com `next()`), callbacks e sinais com `*args`, função aninhada que fecha sobre locais, chamadas com
  palavras-chave entre módulos, `super().__init__`, hierarquias de três níveis, JSON de ida e volta com floats.
- Erros do motor (o CPython fazia o mesmo; corrigidos no motor, não vão para o `bugs.md`): pares entre corpos a dormir
  perdiam o manifold; filtro dos contactos do terreno com o sinal trocado; restrição de volume com um fator 6 a mais;
  impulso das partículas no rígido contado em cada sub-passo. Ajustes de cena: lombas mais baixas e motor mais lento
  no veículo; o segundo pano numa barra fina, para haver autocolisão.

### 2. Contra o CPython, nos três modos
`physics3d` acrescentado ao `tests/manual/run_real_apps.sh` (nível normal, e `P3D_LEVEL=small` com `--small`).
Binários do `main` (`build-release` e `build-stress` de 11 de dezembro, 14:43; o ninja não tinha nada para refazer).

| modo | physics3d |
|---|---|
| Release, nível normal | ok (5,4 s) |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50`, `--small` | ok (9,4 s) |
| valgrind (memcheck), `--small` | ok (22,4 s): 0 erros, 0 fugas "definitely lost" |

Igual à primeira corrida, sem nenhuma diferença. Script completo em Release depois disso: **all ok** (as 22 linhas,
com o `physics3d`). CPython: 10,4 s no normal, 1,7 s no small (o zen leva cerca de metade).

**Tempos por frame** (zen Release, `P3D_TIMES=1`, nível normal, 2010 passos): mediana 1,56 ms, p99 13,5 ms, pior
14,5 ms (o início da pilha, com 132 contactos), média 2,8 ms; 2317 recolhas do GC, no máximo 5 num passo. Por cena no
README. CPython: mediana 2,9 ms, p99 24,4 ms, pior 32,3 ms.

### 3. Bugs
**Nenhum bug do zen apareceu.** Não há entradas novas no `bugs.md` (a próxima continua a ser a 182). Os bugs abertos
lidos antes (135, 137, 138, 157, 158, 161, 181) não foram tocados: o motor não usa `sum()` de floats, `math.hypot` nem
`math.dist`, imprime só strings formatadas e ordena os `set` antes de os percorrer.

### 4. Bateria
`./run_tests.sh` a partir de uma pasta em ext4: **340 passaram, 0 falharam**, os testes C++ incluídos.

### 5. Passo 0: bug 59 (depois da revisão)
Bug 59 (offsets de 64 bits no `struct`; `bugs.md`: 62 corrigido na J37, 161 medido de novo, lista antiga da auditoria
rebaixada) feito na worktree `j46-bug59` (`0d28af9`) e juntado a este ramo sem conflitos. `build-release`
recompilado; bateria a partir de uma pasta em ext4: **341 passaram, 0 falharam** (com o `214_struct_offset_bounds`);
`run_real_apps.sh` em Release: all ok.
