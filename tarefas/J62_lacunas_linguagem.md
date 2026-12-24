# J62: um script escrito à primeira tem de correr   (depois da J59)

**Medida do sucesso:** `tests/manual/natural2/*.first.py` são 8 scripts escritos em Python normal, sem adaptar nada. Hoje correm
0 de 8 sem mexer. O alvo é subir este número sem custo no caminho quente. Fontes: `J57`, `J60_log.md`, `J63_caca_natural.md` e casos
das sessões Animator e cocoshape. Tudo isto se confirma primeiro no binário atual.

## Lote A: crashes e valores errados
1. `return` em `__init__` faz o construtor devolver `None`.
2. `collect()` dentro de uma função passada a `map` liberta a lista em construção (crash).
3. Classe definida num método de uma classe com campos destrói os campos da de fora.
4. `set.add`, `xs.insert`, `xs.reverse` e outros métodos que mudam o objeto devolvem `None`, como no CPython (rever todos).
5. `n += 1` numa função sem `global`/`nonlocal` altera o nome de fora: `UnboundLocalError` ou erro de compilação claro.
6. `[a for a, b in [[1, 2, 3]]]` aceita itens a mais: `ValueError`, como no `for`.
7. `dict(obj)`: `"ab"` partido em pares; com `keys()` + `__getitem__` não acaba.
8. Instância com `__hash__`/`__eq__` não encontra chaves `str` nem lista.
9. `del obj[k]` chama `__delitem__`; `obj[1:2]` chama `__getitem__`.
10. `list(zip(it, it))` vazio; `zip` com um gerador sem fim aborta; `str(e)` sem `super().__init__`; `True & True`.
11. `f(a=1)` a uma função decorada segue a assinatura errada; `def f(a, b=2, *r)` chamada por uma nativa; `Signal.emit` com ouvinte
    nativo; `make_instance` com mais de 16 argumentos (lido, não corrido); `StopIteration` que sai de um gerador.
12. `VM::debug_frame_line` (relato do zenpy_ide): já corrigido na J55 (51914d1); falta só um teste com uma frame que está a chamar.

## Lote B: sintaxe e protocolos (por frequência)
1. **`@property`, `@x.setter` e decorador próprio em método:** só no ramo em que o campo não existe; se custar no caminho dos
   campos ou dos métodos, parar e medir outra forma.
2. **Gerador em qualquer sítio:** `g = (x for x in xs)`, `next((x for ...), None)`, com outros argumentos.
3. `yield a, b`; `yield from`; `t = 1, 2`.
4. `f(*a, 3)`, `f(*a, *b)`, `f(1, *q, 4)`, `[*a, 3]`, `{*s}`, `{**d, "y": 2}`.
5. `__call__` em instâncias (valores por omissão, nomes, herdado, `key=`, atributo, lista), no ramo de falha do `OP_CALL`.
6. `class K(mod.Base)`; `class C(object)`; `mod._private()`; parâmetros só por nome depois de `*args`.
7. `del xs[a:b]` e `xs[a:b] = ys`; `else` em ciclos; ternário em várias linhas; `...`; `class C[T]` e alias de tipo.
8. `match`, `record`, `const`, `using`, `enum` como nomes quando o contexto não é o da palavra-chave.
9. `iter`, `next`, `str.lower` como valores; `__int__`, `__float__`, `__round__`; `1 in gerador`; `__file__`.

## Lote C: biblioteca (C++ existente)
`set.update/pop`, `removeprefix/suffix`, `casefold`, `startswith` com tuplo e início, `popitem`, `dict.fromkeys`, `bit_length`, `id`,
`vars`, `map` com vários, `filter(None)`, `dict | dict`, `sys.maxsize/platform`, `for line in f`, `File.flush`, `heapq.nlargest/nsmallest`,
`random.sample/choice` sobre `range`, `time.localtime/strftime`.

## Lote D: mensagens
As da secção (c) do `J63` (`>=` que diz `'<='`, `@`, `None.x = 1`, `dict.fromkeys`, nomes internos na lista de um módulo...).

Extra, só se for pequeno: `VM::debug_set_local`, par do `debug_local`, para o depurador do zenpy_ide mudar uma local.

## Só medir e propor, não adotar (decisão do utilizador)
Tuplo escrito como tuplo; `d[k]` em falta ser `KeyError` por omissão (hoje só com `--strict`; muda scripts que existem); variável de
classe partilhada.

## Método
Um lote de cada vez, um build por lote (dois se houver falhas). No fim de cada lote: quantas `*.first.py` correm sem mexer.

## Acrescentos da sessão Animator (24/12, 20h)
- B: `for a, b, c, d, e, f, g, h, i in rows` dá "At most 8 plain names in a for target"; com `[a, ...]` funciona. Tirar o limite ou usar o caminho dos parênteses retos.

## Achados ao escrever o `deque` e o `copy` (24/12, por leitura, sem correr)
- A: `super().__init__([], maxlen=3)` sobre um `__init__` nativo perde os nomes sem avisar: em `vm_execute.inl`, no ramo `is_native(mval)`
  da chamada por `super()`, o `call_native` não recebe `skw`.
- B: `d += x` numa instância não procura `__iadd__` antes de `__add__`.
- C: `id()` não existe; tem de dar o endereço do objeto (o `copy` nativo usa-o como chave do `memo`).
- C: `re.Pattern` e `re.Match` com `__copy__` e `__deepcopy__` que devolvem o próprio (em `libzen/modules_new/builtin_re.cpp`).
