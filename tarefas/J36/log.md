# J36 log

Branch `j36-jogos` from `origin/main` (2791518; J35 merged at 123751d).
Baseline before any change: release `./run_tests.sh` 250/250. Speed numbers of 123751d are in `build_release/speed_gate/`.

## Section 0

- Found while probing the set item: `s &= set()` inside `for x in s:` segfaults on main (J35's `set_swap_contents` swaps
  the node table under the walk; ASAN heap-buffer-overflow in `iter_step_table`). bugs.md 140.
- 2026-12-07, change from the user: no new branch on a hot path; 135 and 138 stay open; 136 only where a count check
  already exists; 133 only if `v[i] = expr` bytecode does not grow; keep dict() pairs and the set item, slow paths only.
- DONE set: `|= &= -= ^=` rewrite the set in its own node array (`set_take`); the size is recorded when a walk starts and
  compared when it ends. The per-element step is main's. tests/172, tests/diff/41, test 115.
- DONE dict(items) (tests/173), bugs 142.
- DONE 133: 13 forms of `v[i] = expr` / `a.b.x = expr` disassembled, same size or one instruction shorter. tests/175.
- DONE 136, partial: lower-bound checks became ranges on the same compare. Open list in bugs.md 143. tests/174.
- 135 OPEN (one more by-name lookup per call is ~75 instructions, +16% on `o.m(f())` loops).
- 138 OPEN (version with OP_ZIPNEXT is commit eef4b80, reverted).
- Note for later VM work: in `execute()` any new call or error site, even in a cold case, moves the register allocation of
  the whole loop (seen +3% to +13% instructions on unrelated programs). The full method arity cap was dropped for this.
- Speed gate against main 123751d after all of the above: worst +0.04%.
- Speed gate against ee87e0e (cumulative since J34): worst +0.83% (game_frame). The script at that commit has no
  `--record`: recorded with the branch's script over those sources. The old script was run once by mistake and did a
  clean rebuild of build_release and build at ninja's default -j (inside the 4G scope).
- Fuzz gates: default seeds 0 found; GATE_START=700000 0 found. Section 0 closed.

## Section 1

`tools/fakeengine/` (ver o README): 19 jogos, 201 scripts (171 com classe de nó; os outros são dados e funções que esses
importam), 50 corridas de cena. Estado final:

- 3000 frames, hashes de 100 em 100: 50/50 iguais (a última diferença era o `repr`, bugs 154).
- `.zbc`, cada script metido no ficheiro principal, 200 frames: 171/171 iguais (a primeira passagem falhou toda: bugs 155).

Erros da VM que o motor falso achou, todos com teste:

| bugs | o quê |
|------|-------|
| 149 | segfault: importar um módulo que importa um módulo (fiber libertada a meio) |
| 155 | herdar de uma classe importada no mesmo ficheiro trocava os campos, sem erro |
| 146, 152 | `getattr`/`hasattr` numa classe; campos só de `self` apareciam como atributos da classe |
| 153 | `None.x = 1` não era `AttributeError` |
| 154 | `repr` de potências de dois |

Ficaram abertos: 147, 148, 150, 151.

Scripts que o CPython também rejeita (não são da VM; os jogos são só de leitura): `prisma-aranha/espia` lê
`Heroi._estado`, que não existe; `prisma-tank/_house_probe` lê a local `aim` antes de a atribuir. Os outros erros que os
scripts levantam no motor falso (iguais nos dois interpretadores) vêm de o motor ser falso.

## Section 2

`tools/fakeengine/games/`: shooter, platformer, roguelike, strategy, cards, fighting, racer, city. 20000 frames, hashes
de 1000 em 1000, CPython = zenpy nos 8.

| bugs | achado por | o quê | estado |
|------|------------|-------|--------|
| 156 | plataformas | `set()` e `range(0)` verdadeiros em `if`/`while`/`not`/`and`/`or` (também no main) | corrigido, tests/182 |
| 157 | estratégia | `sum()` de floats sem compensação (CPython 3.12) | aberto |
| 158 | corridas | `math.dist`/`hypot` diferem no último dígito | aberto |
| 159 | corridas | `math.hypot` com 0, 1 ou 3 argumentos calculava com registos antigos | corrigido (TypeError), tests/183 |
| 160 | medida de memória | `File.read()` vazio em `/proc` e pipes | aberto |

Construções que os jogos tiveram de evitar, todas com erro de compilação ou de execução claro (não são da J36):
expressão geradora entre parênteses como argumento (`sorted((x for x in s), key=f)`, `next((...), d)`; a mensagem é só
`Expected ')'`), `frozenset`, `self.match` (palavra reservada), `f(*seq, x)`, `yield a, b` sem parênteses, `del nome`.
Aridade (136): as funções de módulo sem verificação também aceitam argumentos a menos.

## GC stress (secções 1 e 2)

Recolher a cada alocação com o motor falso carregado não acaba (50 min sem uma cena de 5 frames). O binário de stress
passou a aceitar `ZEN_GC_STRESS_EVERY=N` (default 1, como antes; só existe com `ZEN_DEBUG_STRESS_GC`). Corrido com 211.

## Section 3

`run.py --session times` e `--session long` (`p3d_session.py`, `chaos_script.py`). Não há reload de módulo de dentro de
um script (`forget_script_modules()` é do host, entre corridas, e tem teste em test_embedding): o caos importa uma cópia
nova do script com outro nome e passa o nó vivo para ela.

- 1 000 000 frames, `fighting` e `cards`, com caos: CPython = zenpy em todos os pontos; heap e RSS dentro de 5%.
- Os stutters são o coletor. Com o motor carregado uma recolha custa ~2 ms (8845 objetos, 3.5 MB): 36% a varrer as
  vtables das classes (indexadas pelo número do seletor, quase vazias), 15% o sweep, ~8% a tabela de strings.
- `gc_tune` com chão maior: menos pausas e mais longas (luta: 3 ms a cada 27 frames passa a 34 ms de 500 em 500);
  a cidade melhora (p99 53 → 14 ms). Não mudei o default.
- Gémeos Lua (`twins/`, sem o motor, mesmo estado final): estratégia 0.73x o Lua, cidade 2.13x a 20000 frames.

## Fim

Portões todos verdes (ver report.md). Relatório em `tarefas/J36/report.md`. Não fundido.
