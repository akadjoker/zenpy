# J57: lacunas de compatibilidade com Python (2026-12-24)

Binário: `build-release/bin/zen.45e63c1`; referência: python3 (3.12.3). Casos em `tests/manual/gaps/`.
Nada foi corrigido nem compilado. Contagens estáticas: `ast` sobre TheAlgorithms (1350 ficheiros lidos, 21 não
parseiam) / stdlib `/usr/lib/python3.12` (531, sem `test`, `tests`, `site-packages`).

## Primeira causa por ficheiro (corpus, `results-2026-12-19-stubs.tsv`, sem nova corrida)

542 SAME, 387 SKIP_REF (o CPython falha; não analisados), **442 não-SAME** (424 ZEN_FAIL + 18 DIFF_OUT).
Os resultados são do binário de 19-12 com stubs de `doctest`/`__future__`: sem os stubs, esses dois imports barram
cerca de 480 ficheiros.

| ficheiros | causa | ficheiros | causa |
|---|---|---|---|
| 70 | módulo collections / collections.abc | 11 | nome que é palavra-chave (match, enum...) |
| 38 | outros módulos stdlib (re, timeit, copy...) | 10 | inteiros > 64 bits |
| 38 | numpy (diferenças do numpy do zen, `a[:, k]`, `@`) | 10 | `yield from` |
| 28 | outros (1-2 ficheiros cada) | 10 | módulo functools |
| 24 | módulo typing | 9 | ternário partido em várias linhas |
| 20 | `*a` dentro de literal | 9 | numpy/PIL em falta |
| 18 | DIFF_OUT (conhecidos) | 8 | membros de `sys` (maxsize) |
| 17 | `class C[T]` | 6 | gerador como valor |
| 15 | módulo itertools | 6 | alias de tipo `X = tuple[int, int]` |
| 15 | `@property` / decorador de método | 6 | `__import__` / `locals` |
| 14 | módulo dataclasses | 5 | `b"..."` |
| 14 | `__file__` | 4 | `else` de ciclo |
| 12 | `...` como corpo | 3 | função aninhada usa nome definido depois |
| 11 | import de pacote do próprio repo (artefacto do harness) | | |
| 11 | módulo string | | |

## (a) Valores errados sem aviso (não documentados)

| # | caso (`tests/manual/gaps/`) | CPython | zen | sítio / custo |
|---|---|---|---|---|
| 1 | `class_decorator_leaks`: `@reg` numa classe é ignorado e **aplica-se à `def` seguinte** | `reg C` | `reg f` | `compiler_statements.cpp` ~110-135 / 911 (compilador) |
| 2 | `max_key_builtin`: `max(-3, 2, key=abs)`; `max(["bb","aa","c"], key=len)` | `-3`; `bb` | `3`; `2` (a chave) | `builtin_base.cpp` `nat_minmax` ~2384: passa `&best`, a nativa escreve por cima (biblioteca, 1 linha) |
| 3 | `chain_is`, `chain_in`: `x is None is None`; `"a" in "abc" in ["abc"]` | `True` | `False` | `compiler_expressions.cpp` ~1310: `is`/`in` não entram em `chain_ops` (compilador) |
| 4 | `scope_augassign_modifies_global`: `total = 0; def f(): total += 5` sem `global` | `UnboundLocalError` | muda o global | `compiler_statements.cpp`, atribuição composta (compilador: erro de compilação) |
| 5 | `scope_read_before_local`: ler local atribuída só num ramo | `UnboundLocalError` | `None` | registo a nil; verificar custaria no caminho quente (VM, não recomendo) |
| 6 | `iter_zip_same`: `it = iter([1,2,3,4]); list(zip(it, it))` (no `for` está certo) | `[(1,2),(3,4)]` | `[]` | `nat_zip` ~1718: alternar os passos (biblioteca) |
| 7 | `exc_custom_noinit`: exceção com `__init__` sem `super()`: `str(e)` | `(1, 2)` | vazio; `e.args` dá `AttributeError` | criação da instância / `builtin_exceptions.cpp` (VM fora do ciclo; não sei o sítio exato) |
| 8 | `bool_bitops`, `shifts`: `True & True`, `True \| False` | `True` | `1` (também no `json.dumps`) | `vm_dispatch.cpp` `bitwise_slow` ~846 (caminho lento) |
| 9 | `dict_keys_live`: `k = d.keys(); d["b"] = 2; len(k)` | `2` | `1` (cópia; `keys() & s` dá TypeError) | `invoke_map.inl` `MAP_KEYS` (vista = tipo novo; só documentar) |
| 10 | `init_return_value`, `eq_no_hash`, `slots`: `__init__` devolve valor; classe só com `__eq__` num set; atributo fora de `__slots__` | `TypeError` / `AttributeError` | aceita | menores |
| 11 | `fstr_conv`: `f"{'é'!a}"` | `'\xe9'` | `'é'` | menor |

Erros enganadores ou onde o CPython corre (também bugs):

- `key_kwargs_leak`, `sorted_key_min`: `sorted(x, key=max)`, `key=min`, `key=sorted`, `max(x, key=max)` dão
  `'int' object is not iterable`: a nativa chamada como chave herda os `kwargs` da de fora (`vm.cpp`
  `call_native_from_cpp` ~407: guardar e limpar `kwargs_`). Biblioteca.
- `exc_in_gen_in`: `1 in g()` (gerador) dá `argument of type 'object' is not iterable` (`OP_CONTAINS`, ramo lento).
- `object_base`: `class C(object):` dá `NameError` em execução. `subclass_list/dict/int`: `superclass must be a class`.
- `ternary_multiline`: `(a\n if c else b)` não compila (`compiler_expressions.cpp` ~146: contar parênteses).
- `arity_ctor_noinit`: `C(1, 2)` sem `__init__` é `RuntimeError`, não `TypeError`.

**Já documentados (uma linha cada):** `+ - *` dão a volta em 64 bits; `d[k]` em falta é `None` sem strict; tuplos são
listas (print, `type`, `==`, `isinstance`, `t[0] = x` aceite, lista num set); `type(x)` de não-instância é string,
logo `type(x) is int`, `type(x) == int` e `type(x) in (int, float)` dão `False` (é a armadilha mais fácil; o doc não
diz isto); `"a" + 1` sem strict; `/` e `*` nos parâmetros não obrigam; strings são bytes; `map` é imediato e
reutilizável (`zenpy_base.md`), tal como `zip`/`enumerate`/`reversed` como valor; `math.sqrt(-1)`, `log` dão
`nan`/`-inf`; `json.dumps` escreve UTF-8; `readlines` sem `\n`; mudar dict durante o `for`; ordem dos sets.

## (b) Lacunas por utilidade

Ficheiros = corpus / stdlib que usam (não é o mesmo que "desbloqueados"). C = só compilador, B = só biblioteca,
VM = opcode ou verificação na VM.

| funcionalidade | ficheiros | zen hoje | custo | onde |
|---|---|---|---|---|
| `import doctest` / `__future__` / `typing` | 764/4, 282/5, 124/15 | ModuleNotFoundError | C (ignorar) ou B | `import_statement`; módulo vazio |
| `collections` (deque 24/20, defaultdict 16/5, Counter 13/4, namedtuple 1/31), `.abc` | 162/66 | idem | B; defaultdict talvez VM (`d[k]` em falta) | novo `builtin_collections.cpp` |
| `return a, b` / tuplo real | 134/173 | lista (documentado) | VM, decisão de desenho | - |
| `...` (Ellipsis, corpo de função) | 56/7 | erro de compilação | C | `compiler_expressions.cpp` prefixo |
| `@dataclass` | 56/1 | módulo em falta | C (gerar `__init__`, `__repr__`, `__eq__`) | `class_declaration` |
| `__repr__`, operadores, `__iter__`, `__len__`, `__lt__` | muitos | funciona | - | - |
| `isinstance(x, (A, B))` | 33/65 | funciona | - | - |
| `class C(object)` / `object()` | 33/102 | NameError | C (base ignorada) + B | `class_declaration` |
| `itertools` | 33/40 | módulo em falta | B (chain, count, islice, product, permutations, combinations, pairwise) | novo módulo |
| keyword-only | 5/128 | só `*` sem obrigar; após `*args` erro | C + ligação de args | `compiler_statements.cpp` ~641 |
| `__file__` | 30/8 | NameError | C | compilador (como `__name__`) |
| `*a` em literal `[*a, *b]`, `(*a, b)` | 25/7, 5/12 | erro claro | C (+ nativa extend genérica) | literal de lista |
| `functools` (lru_cache, partial, reduce, wraps) | 18/55 | módulo em falta | B | novo módulo |
| `@property` / `@x.setter` | 21/80, 0/18 | erro claro | VM no ramo de falha do `OP_GETFIELD`/`SETFIELD` (não toca campos) | `vm_execute.inl` ~3515 |
| decorador próprio em método | 26/94 (inclui property) | erro claro | C | corpo da classe |
| `bytes`, `.encode/.decode` | 11/96; 18/94 | erro | VM (tipo novo) | - |
| ternário em várias linhas | 18/14 | erro | C | `compiler_expressions.cpp` ~146 |
| `yield from` | 17/28 | erro claro | C (ciclo; sem valor de retorno nem `send`) | `yield` ~3629 |
| `sys.maxsize`, `sys.platform` | 10/20, 0/47 | AttributeError | B | `builtin_sys.cpp` |
| `raise ... from`, `__cause__` | 7/77 | causa descartada | VM/B | exceções |
| `else` em `for`/`while` | 9/60 | erro claro | C | `compiler_statements.cpp` ~1960 |
| atribuir a fatia / `del` de fatia | 16/37, 0/20 | erro claro | C + B (nativa) | `store_to_lhs` |
| `__class__` | 6/117 | erro claro | C (`type()` não serve para não-instâncias) | - |
| herança múltipla | 0/153 | erro claro | VM, não vale | - |
| `bytearray` | 2/42 | NameError | VM/B | - |
| `class C[T]`, `Generic[T]`, alias `X = list[int]` | 22/1, 2/2, 11/6 | erro (alias: `'function' object is not subscriptable`) | C | compilador |
| gerador como valor, `next(x for ...)` | 12/30 | erro claro | C (função geradora escondida) | `compiler_expressions.cpp` ~289 |
| `__slots__`, `__getattr__`, `__call__`, `__contains__` | 3/44, 0/17, 2/23, 7/21 | ignorado, ignorado, TypeError, funciona | VM no ramo de erro | `OP_CALL`, `OP_GETFIELD` |
| `id`, `vars`, `frozenset`, `globals` | 2/41, 0/19, 1/25, 12/37 | NameError | B (`frozenset`: VM se for hashable) | `builtin_base.cpp` |
| `str.lower` como valor | 0/17 | erro claro | C (lambda) | compilador |
| `startswith((a,b))` / com início | 1/16, 1/6 | erro claro | B | `invoke_string.inl` |
| `for line in f`, `readline` | 8/6, 3/38 | erro claro | B / VM (iterar File) | `builtin_io.cpp` |
| `t = 1, 2`, `yield a, b` | 3/61, 2/15 | erro claro | C | ~4637, ~3639 |
| `.setdefault` ok; `set.update/pop`, `dict.popitem/fromkeys`, `removeprefix`, `casefold`, `int.bit_length`, `range.index`/fatia | até 8 cada | AttributeError | B | `invoke_*.inl` |
| `map` com vários iteráveis, `filter(None)`, `dict \| dict` | 0/9 (filter) | erro claro | B | (`map`/`\|`: ver J54) |
| `match ... case x() as s`, `match`/`enum`/`record` como nomes | - | erro | C | lexer/parser |
| `print` como valor, `flush=` | - | erro claro | C/B | - |
| `enum` | 6/18 | palavra-chave | C + B | - |

`__eq__`, `__hash__`, ordenação estável, `reverse=`, divisão e resto de negativos, `repr` de floats, `try/finally`
com `return`, closures em ciclos, `nonlocal`, ordem do dict após `del`, fatias com passo negativo, formatação
(`%`, f-string, `format`), `walrus`: **iguais ao CPython** nos casos testados.

## (c) Primeiros 10 propostos (só compilador ou biblioteca)

Antes destes: os bugs 1, 2, 3 e a fuga de `kwargs` de (a), todos pequenos.

1. `typing`, `__future__`, `collections.abc` aceites e ignorados (+ alias de tipo, `class C[T]`, `...`, `object`): só compilador, destrava o maior número de ficheiros antes de correr uma linha.
2. `collections.deque` e `Counter` (e `namedtuple`): biblioteca; o maior grupo de primeira falha (70). `defaultdict` à parte, por poder pedir VM.
3. `*a` em literais: compilador; erro muito frequente em código comum.
4. Ternário em várias linhas: compilador, poucas linhas, é Python válido que hoje dá erro sem explicar.
5. `itertools`: biblioteca; 33 / 40 ficheiros.
6. `functools` (`lru_cache`, `cache`, `reduce`, `partial`): biblioteca, pouco código.
7. `yield from` sem `send`: compilador, desdobra num `for`.
8. `else` em ciclos: compilador, um salto.
9. Métodos em falta (`set.update/pop/difference_update`, `removeprefix`, `startswith` com tuplo, `popitem`, `fromkeys`, `bit_length`): biblioteca, cada um independente.
10. `__file__` e `sys.maxsize`/`platform`: trivial (14 + 8 primeiras falhas).

A seguir, se couber: `@dataclass`, atribuição a fatias, `t = 1, 2`.

## Não verificado

- O corpus não foi corrido de novo com o `45e63c1`; os 387 SKIP_REF não foram analisados.
- J54 pontos 1-6, 9, 10, 13 ficaram de fora (a ser corrigidos). Nota: `int` como chave já está alterado no código.
- Não testados: `--strict`, `.zbc`, host embebido, módulos entre ficheiros, `async`, threads, GC sob carga.
- As classes de custo vêm de leitura parcial do código; "VM" e os itens 7 de (a) e `@property` são os menos certos.
- Contagens `ast` são aproximadas (ex.: `for line in f` só quando `f` vem de `open`; `set.update` não se conta).
