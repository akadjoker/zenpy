# J19 (zenpy): uma variável atribuída só dentro de `except ... as e:` perde o registo

Ramo `j19-registo-except` a partir do `main`. Um agente (Sonnet). O Claude revê e faz o merge.

## O bug (achado na J17b, também no `main` antes da J17)
Numa função, uma variável local atribuída pela primeira vez só dentro de um bloco `except ... as e:`, seguida de um
`import math as mm` na mesma função: o temporário do import reutiliza o registo da variável.
`msg = str(e)` no handler, depois `import math as mm`, depois `return msg, mm.floor(2.5)` dá `[2, 2]` em vez de `['x', 2]`.
Declarar `msg = ""` antes do `try` evita-o. É muito provavelmente a causa real do ponto 5 da J17 (dungeon/PROGRESS.md
~261: «depois de `except OSError` a variável fica estragada»), que não se reproduziu sem o animator.

## O que fazer
- Achar porque o registo da local fica livre (o fim do bloco `except` liberta os registos do bloco, incluindo o da local
  nova?) e corrigir para todos os blocos que declaram locais (`except`, `with`, `for`, `if`...), não só o `import`.
- Teste com o caso acima e variantes (outro temporário em vez do import, `with`, `for`).
- Compilar uma vez, correr o teste novo e o `run_tests.sh` uma vez no fim. `bin/zen --check` nos
  `animator/examples/scripts/*.py`.
- `git add` só por nome, commit em português sem acentos, push do ramo, sem merge. «Falhas encontradas» e «Onde ficou»
  no fim deste ficheiro.
