# J31 log

## Feito
- Tarefa mudada pelo utilizador (2026-12-06): so bugs que os jogos encontram; a velocidade foi para a J32. Nao havia
  trabalho de velocidade por guardar: o que estava por commitar eram correcoes.
- 119 (metodo nativo como valor), `del obj.x` (OP_DELFIELD, bytecode 2.19), `split("")`, campo de classe com qualquer
  expressao (power_up.py), `tools/game_corpus.sh` (201/201) ligado ao `run_tests.sh`. Testes 139-142 iguais ao CPython.
- A/B da primeira parte (release vs binario de base): instrucoes +0,0% em todos os programas.

## Achado
- `self.x` apos `del self.x` num metodo le `None` (leitura por indice sem teste); documentado em bugs.md 119.

## Falta
- 13 (NameError), 31, 32, 41, 100, 28/101, 95, 97; depois 78, 65, 61, 10, 12/23, 22, 9, 45/46, 25/73/75.
