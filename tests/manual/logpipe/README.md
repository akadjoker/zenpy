# Pipeline de logs (teste contra o CPython)

`logpipe.py` gera logs de servidor sintéticos com ruído e processa-os, num só ficheiro, só com `math` e `os`:

- gerador de linhas (LCG de 31 bits): campos `chave=valor` com espaços, tabs e sinais antes dos números, tags,
  `msg=` com espaços e `=`, linhas duplicadas, fora de ordem, vazias, comentários e linhas estragadas de propósito;
- parser com uma exceção própria (`ParseError`, subclasse de `Exception` com campos), `split(None, 2)`,
  `split("=", 1)`, `find`, `int()`/`float()` de texto com espaços e sinais, `ValueError` apanhado e relançado;
- etapas em geradores encadeados (`read_lines` → `parse_stage` → `level_filter` → `take_until` → `dedupe`), cada
  uma dentro de um `with` que conta o que passou, e `take_until` com `return` dentro de `with` + `try`/`finally`;
- `Record` com `__eq__`/`__lt__`/`__hash__`/`__repr__` (deduplicação num `set`, `list.sort()` sem chave);
- percentis, histograma com `__add__` e `+=`, `rjust`/`ljust`/`center` com caractere de enchimento, `%g`;
- sessões por utilizador numa máquina de estados (constantes de classe, chamada recursiva de `feed`);
- closure com `nonlocal` de duas variáveis, contador com `global`, top-k com `sort(key=lambda)`, `sorted` com
  chave que lança `ValueError` (apanhado), chaves de dict `1` e `1.0` (a mesma chave), operações de conjuntos;
- 40 tentativas (`LOGPIPE_TRIALS=n` muda) e uma soma de controlo FNV do texto.

Correr (de dentro desta pasta, com teto de memória): `python3 logpipe.py > a; zen logpipe.py > b; diff a b`.
Igual linha a linha no release (40, 400 e 3000 tentativas), no ASAN e no binário de GC stress
(`ZEN_GC_STRESS_EVERY=50`), 504 linhas. Velocidade: 3000 tentativas, zen 5,9 s, CPython 5,4 s (carga de texto).

## O que apareceu (2026-12-10)

Mensagem corrigida:
- `yield n, line` (tuplo sem parênteses) dava `Expected '=' in multi-assign`: o compilador lia `yield n` e depois
  a vírgula como o início de uma atribuição múltipla. Agora diz `A tuple needs parentheses here: write
  'yield (a, b)'`, como já dizia `x = 1, 2` (`tests/errors/yield_tuple_no_parens.py`).

Diferenças já documentadas em que o programa tropeçou (o programa foi adaptado):
- um gerador abandonado (aqui as etapas acima de `take_until` quando ele faz `return`) nunca corre o `__exit__`
  do `with` nem o `finally`; o CPython fecha-o quando a última referência desaparece. `take_until` esvazia a
  entrada antes do `return`;
- `__iadd__` é erro de compilação (o `+=` passa pelo `__add__`);
- `os.getenv(nome, default)` é um `TypeError` claro: `os.getenv(nome) or default`;
- `sum()` de floats é adição simples (o CPython 3.12 compensa): a média soma num ciclo.

Sondas antes do programa, todas iguais ao CPython: `with` aninhado com `return`/`break`/`continue` em funções e
geradores, exceção dentro de `with`, `nonlocal`/`global` em closures dentro de métodos, `sort`/`sorted` com chave que
lança, `int()`/`float()` de texto com espaços/sinais/bases/`_`, `split`/`rsplit` com `maxsplit`, chaves `1`/`1.0`/`True`.
