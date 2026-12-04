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

## Falhas encontradas
- A causa: uma local nova dentro de um bloco fica a nivel de funcao (profundidade 1) mas o registo sai do topo
  (`next_reg`) no ponto onde e declarada. `try_statement` (dois fins) e `with_statement` repunham `next_reg` ao valor de
  antes do bloco, libertando o registo da local; o primeiro temporario seguinte (o do `import`, uma chamada, uma lista)
  apanhava-o. Nao era so o `except`: tambem falhavam `try/else`, `with` e `try/except` aninhados em `for`/`if`.
  `if`, `while` e `for` ja nao repunham `next_reg` e estavam bem.
- No mesmo bloco `except ... as e:` o `e` fica na lista de locals depois do fim do bloco (so se retira o que esta no
  topo, e a local nova esta por cima). Inofensivo agora (o registo fica reservado), mas `e` continua visivel depois do
  `except`. Nao mexido.
- `d["k"]` com a chave em falta nao levanta KeyError no modo normal (so no estrito): um teste que dependa disso nao
  dispara o `except`. Nao e bug novo, so armadilha ao escrever testes.
- Os registos `val_reg`/`act_reg` do `try` e `mgr`/`entered` do `with` ficam reservados (nao reutilizaveis) quando o
  bloco declarou uma local: custo de alguns registos por `try`/`with` assim, so nessa situacao.
- Nao verificado: `except` com fecho (closure) que captura uma local declarada dentro do `try`: o handler fecha os
  upvalues a partir de `close_reg`, que fica por baixo dessa local.

## Onde ficou
- Ramo `j19-registo-except`, sem merge.
- `Compiler::release_regs_to(top)` (compiler.cpp/compiler.h): poe `next_reg = top` mas nunca abaixo do registo de uma
  local viva. Usada nos fins de `try_statement` (com e sem finally) e `with_statement` (em vez de `next_reg = ...`).
- Teste novo `tests/109_block_locals_registers.py` (except+import, except+temporarios, duas clausulas, with, try/finally,
  try/else, if/else, for, while, aninhado, dentro de ciclo). Falhava antes, passa depois.
- `run_tests.sh`: 137 passam, 0 falham. `bin/zen --check` nos 14 scripts de animator/examples/scripts: todos ok.
