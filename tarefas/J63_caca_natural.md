# J63: caça com scripts naturais (2026-12-24)

Binário: `build-release/bin/zen.45e63c1`; os casos mínimos foram repetidos no `build-release/bin/zen` (17:38). Referência:
python3 3.12.3. Scripts em `tests/manual/natural2/` (`*.first.py` intocados, `*.py` contornados, `cases/` mínimos).
`tests/manual/natural2/run.sh [zen]`: 8/8 SAME em `45e63c1`, `zen` (17:38) e `09a5547`, cerca de 3 s. Nada corrigido nem compilado.

**Resultado: 0 das 8 primeiras versões correu igual.** 7 pararam (6 na compilação) ou rebentaram; a t1 correu até ao fim com
saída errada (`d[k]` em falta).

## (a) Valores errados sem aviso, novos

Não os encontrei em `zenpy_python_compat.md`, J54, J57, J60, J62 nem na FILA. Todos iguais nos dois binários.

| caso (`cases/`) | código | CPython | zen | extensão / sítio provável |
|---|---|---|---|---|
| `set_add_returns` | `[x for x in [1,2,1,3] if not (x in seen or seen.add(x))]` | `[1,2,3]` | `[]` | `add` devolve `True`/`False`. Idioma muito comum. `invoke_set.inl` |
| `list_insert_reverse_return` | `print(xs.insert(0,9)); ys = xs.reverse()` | `None`, `None` | `3`, a lista | também `zs = zs.insert(..)` numa função; `append`, `sort`, `extend`, `remove`, `clear` estão bem. `invoke_array.inl` |
| `unpack_in_comprehension` | `[a for a, b in [[1,2,3]]]` | `ValueError` | `[1]` | list comp e `sum(genexpr)`; com itens a menos dá `IndexError` (um `except ValueError` não apanha). `for` e atribuição estão certos. Alvo das compreensões no compilador (sítio não verificado) |
| `augassign_enclosing` | `n += 1` numa função interna sem `nonlocal` | `UnboundLocalError` | altera o `n` de fora (`1 1`) | alarga o caso já conhecido do `global`; `compiler_statements.cpp`, atribuição composta |
| `dict_mapping_hang` | `dict(obj)` com `keys()` e `__getitem__` | `{'ab': 1}` | não acaba (timeout) | alarga o J60 H: itera por `__getitem__(0,1,..)` e a chave em falta dá `None`, nunca `IndexError` |
| `zip_value_infinite` | `list(zip(gen_infinito(), range(2)))` | `[(1,0),(1,1)]` | **aborta** (`ct::HeapAlloc: sem memoria`, core dump) com `ulimit -v` | o doc promete `MemoryError`; o `zip` como valor materializa (J60 D cobre `map`/`filter`) |

Conhecidos, mas apanhados por estes scripts sem aviso: `d[k]` em falta é `None` (um `except KeyError` nunca corre;
`d["zz"] += "s"` dá `'nils'`); `return` no `__init__` devolve `None` (FILA a0); `dict(Counter)`/`dict(defaultdict)` com chaves de
2 letras dá lixo; `__exit__` nunca recebe a exceção (um rollback passa a commit); `type(x) == int` é `False`; tuplos são
listas; `"a" + 1`. No `45e63c1` o `*` dá a volta em 64 bits; no `zen` de 17:38 já é `OverflowError`.

## (b) Erros onde o CPython corre, novos

- `iter`/`next` usados como valor (`map(iter, rows)`, `f = next`): `NameError: name 'iter' is not defined`. Pior: basta a
  referência numa `def` nunca chamada para `itertools.islice` falhar **dentro de `itertools.py`** (`cases/iter_as_value.py`).
- `random.sample(range(10), 3)`, `random.choice(range(3))`: `object of type 'object' has no len()`.
- `__int__`, `__float__`, `__round__` de uma classe são ignorados (`int(N())` é `TypeError`).
- `io.StringIO` não existe (parte o uso normal de `csv`). Faltam também `contextlib`, `abc` e `__dict__`/`__bases__`/`__doc__`.

Já conhecidos (parámos neles): `@property` e decorador em método, gerador como valor / `next(x for ..)`, `yield from`,
`yield a, b`, `send`/`close`, `re`/`enum`/`dataclasses`/`typing`, `deque`, `heapq.nlargest`, `dict.fromkeys`, variável de
classe só de leitura, `del`/atribuir fatia, `*`/`**` em literais, `...`, `match`/`const` como nomes, `@`, `__call__`,
`abs()` sem `__abs__`, `__getitem__` com fatia, `__rmul__ = __mul__`, `map` com 2 iteráveis, `frozenset`, `vars`,
`NotImplemented`. `map(int, ..)` e `key=int` falham no `45e63c1` e **já estão corrigidos** no `zen` de 17:38, tal como a
`line 0` no traceback de lambdas. Os restantes casos de `cases/` continuam iguais no `zen` de 17:38.

## (c) Mensagens enganadoras

| hoje | texto melhor |
|---|---|
| `>=` entre instâncias diz `'<=' not supported` | dizer o operador escrito (`>=`) |
| `a @ b`: `Expected ')' after print arguments` | `operator '@' is not supported; call a.__matmul__(b)` |
| `...`: `Expected expression.` | `'...' is not supported; use pass` |
| `next(x for x in xs)`: `Expected ')' after argument to next()` | o mesmo texto do gerador como valor, com `next([..][0])` / um ciclo |
| `from enum import Enum`: `'enum' is a keyword ... pick another one` | `there is no enum module; use a class with constants` |
| `r.match(..)`: `'match' ... pick another one` (o nome é da biblioteca) | `'.match' cannot be used: 'match' is a keyword, also as an attribute` |
| `None.done = True`: `cannot set field 'done' on this type` | `'NoneType' object has no attribute 'done'` |
| `dict.fromkeys`: `'function' object has no attribute 'fromkeys'` | `dict.fromkeys is not there; use {k: v for k in keys}` |
| `dict(Counter(["abc"]))`: `dictionary update sequence element #0 has length 3` | `dict() of a Counter is not supported; use {k: c[k] for k in c}` |
| `collections.deque`: a lista de nomes inclui `28dc90f3_1` | esconder os nomes internos; dizer `deque is not there; use a list with pop(0)` |
| `iter` como valor: `name 'iter' is not defined`, apontado para `itertools.py` | `iter cannot be used as a value; use lambda x: iter(x)` (ou passar a valer como valor) |
| `v[1:]` com `__getitem__`: `'V' object is not subscriptable` | `slicing does not call __getitem__; pass the indices` |
| `range(5)[1:3]`: `'range' object is not subscriptable` | `a range cannot be sliced; use list(r)[1:3]` |
| `random.sample(range)`: `object of type 'object' has no len()` | aceitar o range, ou `pass list(range(..))` |

## (d) O que parou as 8 primeiras versões (número de scripts)

| causa | scripts | quais |
|---|---|---|
| `@property` / decorador em método | 6 | t2 t3 t4 t5 t7 t8 |
| gerador que não é o único argumento (inclui `next(..)`) | 6 | t3 t4 t5 t6 t7 t8 |
| módulo em falta (`enum`, `abc`, `contextlib`, `re`, `dataclasses`, `typing`) | 5 | t2 t3 t6 t7 t8 |
| tuplos escritos como listas | 4 | t3 t5 t6 t7 |
| `yield a, b` / `yield from` | 4 | t4 t5 t7 t8 |
| `collections.deque`, `io.StringIO`, `heapq.nlargest` | 3 | t4 t6 t7 |
| `del`/atribuição de fatia | 3 | t2 t3 t5 |
| builtins/métodos (`frozenset`, `vars`, `NotImplemented`, `fromkeys`, `send`) | 3 | t2 t3 t7 |
| `d[k]` em falta | 2 | t1 t2 |
| escrever variável de classe | 2 | t3 t4 |
| palavra-chave como nome (`const`, `match`) | 2 | t2 t6 |
| `dict()` de Counter/defaultdict | 2 | t3 t6 |
| `*`/`**` em literais | 2 | t5 t8 |
| dunders (`__class__`, `__dict__`, `__mro__`...) | 2 | t2 t3 |
| protocolos (`__call__`, `__abs__`, `@`, fatia em `__getitem__`, alias de método) | 2 | t2 t5 |
| `...`, `__init__` com `return`, `__exit__`, `iter` como valor, `map` com 2 | 1 cada | t3, t3, t3, t7, t5 |

## (e) Dez mudanças, por ordem

1. `@property` (e `@x.setter`, `@abstractmethod` aceite).
2. Gerador como expressão em qualquer sítio, com `next(gen, d)`.
3. Módulos `dataclasses`, `typing`, `abc`, `enum` (deixando de ser palavra-chave), `contextlib`, `re`.
4. `d[k]` em falta dar `KeyError` por omissão; com isso, os valores errados de (a): `set.add`, `insert`, `reverse`,
   desempacotamento, `+=` sem `global`/`nonlocal`, `return` no `__init__`.
5. Tuplo que se escreve `(1, 2)` (e `isinstance` certo).
6. `yield a, b` e `yield from`.
7. `collections` com `deque` e classes que sejam mesmo dicts; `io.StringIO`.
8. Variável de classe escrita e partilhada (`Cls.n += 1`).
9. `del`/atribuição de fatia e `*`/`**` em literais.
10. Palavras-chave contextuais (`match`, `const`, `record`), sobretudo depois de um ponto.

Estimativa por leitura das causas (não corrida): com estas, t1, t4 e t8 correriam sem mexer, talvez a t6; as outras ficam
presas na cauda (protocolos, dunders, `send`, `__exit__`, `iter` como valor).

## Notas e não verificado

- Antes de congelar, corrigi dois erros meus que o CPython acusava (t6: aspas triplas; t8: tipo de um keyframe).
- Quatro primeiras versões passam um pouco das 300 linhas (t2 414, t4 318, t3 e t8 311).
- Os geradores aleatórios de t3 e t6 nas primeiras versões passam 2**63 no produto intermédio (contra o pedido); nas
  versões finais usam multiplicador pequeno.
- Os contornos escondem o que não se mede por saída igual (classe abstrata, dataclass congelado, `send` reescrito).
- Não testados: `--strict`, `.zbc`, host embebido, módulos do utilizador entre ficheiros, `async`, GC sob carga, o código
  do HEAD posterior ao `zen` de 17:38. Os sítios em `libzen/` são palpites pelo nome do ficheiro; não li essas funções,
  salvo o `with` (`compiler_statements.cpp` ~4845).
