# J34 log

Branch `j34-consumidores` from `j32-velocidade` (J32 ainda nao esta em main) + merge de main (ficheiro da tarefa).

## Feito
- 1. `hash()` (9a3e531): int, float, str, bool, None, tuplo/lista (por valor), instancia com `__hash__`; dict/set/buffer e instancia com `__eq__` sem `__hash__` dao `TypeError: unhashable type`. Uma lista e o tuplo que representa, por isso `hash([1, 2])` nao da erro (CPython da). `key_error_` limpo quando `__hash__` falha dentro do `hash()`. Testes: `tests/161_hash_builtin.py`, `tests/diff/32_hash.py` (igual ao CPython). 233/233 em release.
- 2. Build `-DZEN_DISPATCH_MODE=1` em `build/` (reconfigurado, a `build/` estava em STRESS_GC; repor no fim): compila sem erros.

## Feito (cont.)
- 57: `-DZEN_DISPATCH_MODE=1` compila e a suite passa 233/233 no binario do switch (bugs.md 57 e 121: CORRIGIDO na J30).
- 86054a2: virgula final (chamada, def, len/iter/next, print, range), `__eq__` do utilizador em `in`/`index`/`count`/`==` de listas, `~ << >>` e indices de fatia so com inteiros, `%` com argumentos a mais, erro de `math.f()` na chamada e nao uma chamada tarde, classes de erro (assert sem mensagem, d.pop, set.remove, json). Testes 162, 163, diff/33. 235/235 em release.
- Agentes B e C devolveram. Ainda por corrigir (alcancaveis): 66 modo do ficheiro, 48 hasattr/getattr/setattr em modulos, 47 json chaves tuplo/bool/None, 60 struct Q e intervalos, 76 EMFILE, 103 `a.p = x, y`, 79 texto de float no json, 54 tool, 36 KeyError em strict. Decisao do utilizador: `lista.remove(x)` e por indice (documentado), CPython remove por valor.

## Em curso
- 2. Tres agentes (so leitura) a provar as entradas do bugs.md sem CORRIGIDO: A (1-35) devolveu, B (36-68) e C (76-103) a correr.
- Do A, abertos e alcancaveis: 25 (`~`, `<<`, `>>` sobre nao-numeros), 33 (indice de fatia nao inteiro), 34 (argumentos a mais em `%`).
- Achados novos do A, confirmados: `x in lista`, `lista.index/count`, `lista == lista` usam identidade em vez do `__eq__` do utilizador; virgula final numa chamada ou `def` e erro de compilacao (`f(1, 2,)`).

## Falta
- Corrigir os ABERTO alcancaveis (com teste), 57 (resultado do switch), parte 3 (`tarefas/J34/consumidores.md`), gates (corpora, diferencial, ASAN, stress, speed_gate), relatorio em portugues.
