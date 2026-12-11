# J47 — registo

Tarefa: `tarefas/J47_codigo_natural.md`. Ramo `j47-codigo-natural` a partir do `main` (`a6aebd8`).
Binários: `build-release` (clang, Release, sem JIT, `ZEN_BIN_DIR=build-release/bin`), refeito a 2026-12-11 porque a
pasta não existia nesta cópia. Sondas e programas corridos a partir do scratchpad (ext4), com `ulimit -v 4 GB`.

## 1. O que a J46 contornou

A sessão que escreveu o `physics3d` já não existe; a lista sai do código e do log da J46. O log diz o que evitou de
propósito (`sum()` de floats, `math.hypot`/`math.dist`, imprimir floats sem formato, percorrer `set` sem ordenar). O
código mostra o resto: 0 `enumerate`, 0 `zip`, 0 `.items()`, 14 `for i in range(len(...))`, 21 `1e30` no lugar de
`float("inf")`, 0 `@property`/`@staticmethod`/`@classmethod`, 0 `with`, 0 `yield from` (o `walk()` faz
`for n in c.walk(): yield n`), 0 `any`/`all`/`reversed`/fatias, 0 `__repr__` impresso, 0 variáveis de classe escritas.

Uma sonda de 3 a 10 linhas por ponto (`python3` contra `zen`):

| # | código natural | resultado no zen | classe |
|---|---|---|---|
| 1 | `sum([0.1] * 10)` | `0.9999999999999999` (CPython `1.0`) | documentado (bug 157) |
| 2 | `math.hypot(3.1, 4.7)`, `math.dist(...)` | igual nos casos da sonda | documentado (158: pode diferir no último dígito) |
| 3 | `print(0.1 + 0.2)`, `str(1/3)`, floats em listas | igual; só `(3.0,)` sai `[3.0]` | igual (o tuplo: documentado, "tuples are lists") |
| 4 | `print(list(s))` de um `set` de ints | ordem de inserção (CPython: ordem do hash) | **não documentado** (ver abaixo) |
| 5 | `float("inf")`, `-math.inf`, `min`/`max` com eles | igual | igual (o `1e30` não era preciso) |
| 6 | `for k, v in d.items()` | igual | igual |
| 7 | `enumerate`, `zip`, `dict(zip(...))` | igual; `list(enumerate(...))` sai `[[1, 'a'], ...]` | igual (pares como listas: documentado) |
| 8 | `@property` (com setter), `@staticmethod`, `@classmethod` | erro claro ao compilar: "Decorators on methods ... are not supported inside a class" | **erro que o documento não prevê** |
| 8b | `Body.count += 1` (contador na classe) | erro claro ao compilar | documentado ("A class variable cannot be written through its class") |
| 9 | `any`, `all`, `reversed`, `xs[::-1]`, `xs[2:6:2]` | igual | igual |
| 10 | `__repr__` com f-string, `print(obj)`, `[obj]`, `"%s" % (obj,)` | igual | igual |
| 11 | `with` com `__enter__`/`__exit__`, exceção a sair | `__exit__` recebe `None` (CPython: o tipo) | documentado |
| 12 | `yield from c.walk()` | erro claro ao compilar | documentado |
| 13 | `try: f() except NameError:` | igual | igual |
| 14 | `*args`, `**kw`, closures em lista | igual; `args` impresso como lista | igual (tuplo como lista: documentado) |
| 15 | decorador de função ao nível do módulo | funciona | igual |

Dois pontos fora do documento:
- **Ordem de um `set`.** O zen percorre um `set` pela ordem de inserção; o CPython pela ordem da tabela de hash (para
  ints pequenos, quase sempre por valor). Nenhum dos dois promete uma ordem, e o `physics3d` ordenava antes. Não é bug:
  falta uma linha no documento.
- **Decoradores em métodos.** O erro é claro e diz o que fazer, mas o documento só fala de decoradores para dizer que
  ficam numa linha própria. Falta a linha. Se entram no zen decide-se com a contagem da secção 2.

## 2. Escrita às cegas

Escritos por um agente novo que só leu a secção 2 da tarefa (não abriu nada do repositório nem correu o `zen`):
`tests/manual/natural/strategy.py` (867 linhas), `level_editor.py` (951), `ecosystem.py` (842). Correm no CPython 3.12
(0,2 s, 0,04 s, 2,5 s), duas corridas iguais byte a byte, e acabam em `ok`.

## 3. Primeira corrida no zen (sem mudar nada)

Os três param ao compilar, cada um no primeiro erro:
- `strategy.py:55`: `@classmethod`, "Decorators on methods ... are not supported inside a class";
- `level_editor.py:87`: `__rmul__ = __mul__`, "a class variable cannot hold a method";
- `ecosystem.py:82`: `yield from`.

Contagem nos três programas (grep) do que o zen não tem:

| o que falta | sítios | erro | no documento |
|---|---|---|---|
| decoradores em métodos: `@classmethod` 8, `@property` 5, `@staticmethod` 4, `@x.setter` 2 | **19** | claro, ao compilar | sim (acrescentado na secção 1) |
| módulo `heapq` (`heappush`/`heappop`) | 6 chamadas, 1 programa | `ModuleNotFoundError`, ao correr | não |
| `frozenset` | 3 | `NameError`, ao correr | sim |
| `yield from` | 2 | claro, ao compilar | sim |
| `__rmul__ = __mul__` (método com outro nome na classe) | 1 | claro, ao compilar | não |

Os decoradores em métodos passam a regra de paragem (mais de 10 sítios). `@property` não se contorna com uma
mudança local: quem lê `u.hp`, `u.alive`, `u.pos` passa a chamar `u.hp()` em todo o programa, e `@classmethod` /
`@staticmethod` usados como fábricas (`Unit.from_dict(d)`, `GameMap.generate(...)`) passam a funções do módulo.
Parado aqui para a decisão do utilizador.
