# J31 log

## Feito
- Tarefa mudada (so bugs que os jogos encontram): 119, del obj.x, split vazio, campo de classe com qualquer expressao
  (power_up.py), NameError (13), variavel do for (123), CRLF (100), lambda i=i em compreensoes (41), parametros repetidos
  (95), Signal sem lista (61). tools/game_corpus.sh 201/201 no run_tests.sh. Testes 139-146 + errors/dup_parameter*.
- Gates: release/ASAN/stress 215/215, speed_gate vs j30-base sem falhas, tabela vs em bench/vs_python_lua.md.
- Medido e deitado fora: teste de campo em falta no GETFIELD_IDXC (+13% ciclos em objects).

## Falta (nada do corpus)
- 31, 32, 28/101, 97, 78, 65, 22, 45/46, 25/73/75, 10, 9, 12/23.
