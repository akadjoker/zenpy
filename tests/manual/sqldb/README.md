# Base de dados SQL em memória (teste contra o CPython)

`sqldb.py` é uma base de dados SQL num só ficheiro, sem módulos além de `os`:

- tokenizer (números, strings com `''`, comentários `--`, posição de cada token) e parser descendente recursivo
  para `CREATE TABLE`, `CREATE [UNIQUE] INDEX`, `INSERT` (várias linhas, lista de colunas), `SELECT` (`DISTINCT`,
  `*` e `t.*`, aliases, `JOIN` / `LEFT JOIN ... ON`, `WHERE`, `GROUP BY` com expressões, `HAVING`, `ORDER BY` com
  várias chaves `ASC`/`DESC`, por posição ou alias, `LIMIT`/`OFFSET`, `IN (SELECT ...)`, `BETWEEN`, `LIKE`,
  `IS [NOT] NULL`), `UPDATE`, `DELETE`, `BEGIN`/`COMMIT`/`ROLLBACK`, `EXPLAIN`;
- colunas com tipo (`INT`, `REAL`, `TEXT`) e `NULL` com lógica de três valores (`AND`, `OR`, `NOT`, `IN` com
  `NULL` na lista, `NOT IN` de uma subquery que devolve `NULL`); divisão inteira e `%` truncados para zero como no
  SQLite; agregados `COUNT(*)`, `COUNT(DISTINCT x)`, `SUM`, `AVG`, `TOTAL`, `MIN`, `MAX` (classes com herança e
  `super()`); funções `ABS UPPER LOWER LENGTH COALESCE IFNULL ROUND SUBSTR`;
- as expressões compilam-se para closures; o pipeline de linhas são geradores encaixados (join recursivo);
- índices em B-tree (grau mínimo 3, chaves com listas de rowids; apagar deixa a lista vazia), chave primária e
  índices `UNIQUE`; um planeador que escolhe o índice (igualdade > `IN` > `BETWEEN` > um só limite > scan) para a
  primeira tabela e índice por igualdade para as tabelas do join, e imprime o plano;
- transações com log de desfazer (inserções, remoções, alterações, `CREATE TABLE`, `CREATE INDEX`), e cada
  instrução é atómica (um `INSERT` de três linhas em que a terceira falha não deixa nenhuma);
- exportação e importação CSV (aspas, vírgulas, aspas e mudanças de linha dentro de campos, espaços nas pontas,
  `""` para texto vazio e campo vazio para `NULL`) com ida e volta verificada;
- dados de um LCG de 31 bits; 260 `SELECT` gerados (predicados aleatórios com `OR`/`NOT`/`NULL`, projeções,
  `DISTINCT`, ordem, limites), 80 `GROUP BY`, 60 joins/subqueries e 50 transações gerados, cada um comparado com
  um avaliador de força bruta escrito à parte (lógica de três valores à mão, merge sort com comparador) e, para os
  `SELECT` e joins, também com o planeador desligado (só scans); um teste de B-tree com graus 2, 3 e 5 contra um
  dicionário; 33 casos de erro (erros de sintaxe com a posição e um `^`, coluna/tabela/função desconhecida,
  coluna ambígua, tipos, `UNIQUE`/`NOT NULL`, agregados mal usados, transações).

O que imprime: as tabelas e os planos de 27 consultas fixas, os erros, uma demonstração de transações, uma linha
por consulta gerada (`rows=`, checksum e `ok`), o estado dos índices (altura, nós, chaves, entradas) e um resumo.
No fim: `failures: 0`.

Correr (de dentro desta pasta, com teto de memória): `python3 sqldb.py > a; zen sqldb.py > b; diff a b`.
`SQLDB_LEVEL=small` corre menos consultas e menos dados.

Igual linha a linha no release, no ASAN e no binário de GC stress (`ZEN_GC_STRESS_EVERY=50`), 1240 linhas. O zen
corre em 4,7 s, o CPython em 3,9 s (ASAN com GC stress 106 s, GC stress 471 s; o join sem índice é o que mais pesa).

## O que apareceu (2026-12-08)

O programa deu o mesmo que o CPython à primeira, depois de um contorno:

- **Uma expressão geradora fora de uma chamada não compila**, e a mensagem engana:
  `g = (x * 2 for x in xs if x > 1)` dá `Error at 'for': Expected ')' after expression.` O
  `zenpy_python_compat.md` só fala da expressão geradora passada a uma chamada. Contornado com uma função
  geradora (`keep()` em `run_select`).

Erros do zen encontrados ao lado, com programas pequenos (reprodutores em `scratchpad/sqldb/bug*.py`):

- `"a" + None` e `"a" + [1]` dão `anil` (o `nil` do C a passar para o texto); o CPython dá `TypeError: can only
  concatenate str (not "NoneType") to str`. `"a" + 1` dá `a1` e `1 + "a"` dá `1a` (o compat diz que `+` com
  operandos que não aceita é `TypeError`; fora do modo estrito não é).
- `"%d" % "12"`, `"%d" % None`, `"%x" % "y"` dão `0`, `"%f" % "x"` dá `0.000000`: valor errado em silêncio; o
  CPython dá `TypeError: %d format: a real number is required, not str`.
- `format(True, ">5")`, `f"{True:5}"` e `"{:>3}".format(False)` dão `" True"`, `"True "`, `"False"`; o CPython
  formata o bool como inteiro quando há especificação (`"    1"`, `"    1"`, `"  0"`).

Depois disto, no zen (`tests/199_format_types.py`, `tests/errors/genexp_outside_call.py`,
`tests/errors/percent_d_string.py`): a expressão geradora fora de uma chamada tem uma mensagem clara; `%d`/`%x`/`%f`
de um não-número é `TypeError`; um bool com especificação formata-se como inteiro. O `+` de texto com outra coisa
fica como está fora do modo estrito (é assim de propósito; `zen --strict` dá o `TypeError`) e passou a estar
documentado, tal como a lista abaixo. O contorno `keep()` ficou no programa.

Em falta, com erro claro mas fora da lista do `zenpy_python_compat.md`: `set.update`, `set.pop`,
`set.intersection_update`/`difference_update`, `frozenset`, `str.format_map`, `str.casefold`,
`str.removeprefix`, `str.translate`/`str.maketrans`, `dict.fromkeys`; `issubset`/`issuperset`/`isdisjoint`
aceitam só um set (`TypeError: issubset() expects a set`); decoradores em métodos (`@property`,
`@staticmethod`, `@classmethod`) são um erro de compilação claro. `getattr(s, "update")` e `hasattr(xs, "sort")`
não veem os métodos dos tipos nativos (`object has no attribute 'update'`, sem dizer o tipo).

Já conhecidos (contornados): tuplos impressos como listas (só se imprime texto formatado; `"%s" % [1, 2]` é um
`TypeError` no zen porque a lista é tratada como tuplo de argumentos, por isso usa-se `str(xs)`), chaves de dicionário
em falta (usa-se `.get`), não há `sys` (o nível vem de `os.getenv`), `{}["k"]` não levanta `KeyError`.
