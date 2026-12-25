# J65: revisão independente de 09a5547..ec327b2 (25/12, 01:50)

Tudo corrido no binário de ec327b2 e comparado com o CPython 3.12; o chefe confirmou o 1 e o 5. **1 a 6 e o 12 têm de estar corrigidos antes do `main`.**
Dono: **V** agente da VM (J64), **B** agente da biblioteca.

| N.º | Dono | O quê | Correção |
|---|---|---|---|
| 1 | B | `shutil.copy("a","b")` com `b` a apontar para `a` esvazia o ficheiro (perda de dados) | comparar `st_dev`/`st_ino`; `SameFileError` |
| 2 | V | método nativo chamado pela classe com um `self` errado rebenta: `slice.__str__(3)`, `io.StringIO.write(3,"x")`, `Exception.__str__(5)`, `type(f).read(3)`, `object.__new__(type(sys.path)).append("a")` | uma verificação central do recetor; `is_array` em `path_items` |
| 3 | B e V | também `iter([..])` com `__position` mudado (V, recusa central);  `setattr` nos campos escondidos de `re.Match`, `Pattern`, `finditer`, `sys.path` lê fora da memória | recusar, ou verificar tipo e tamanho no uso |
| 4 | V | `C.__members__["X"] = 5` num `Enum` e depois `list(C)` rebenta | dar uma cópia, ou `is_instance` |
| 5 | V | `match n: case [n, m]` estraga o que está a ser comparado (resultado errado sem erro); caso falhado deixa capturas; `[a, *b]` num tuplo dá `b` tuplo | copiar para um registo próprio; capturas em temporários; tirar a marca |
| 6 | V | `.zbc` com `--strip-debug`: `t = a*b; s = t % m` acima de 64 bits dá valores errados; `f.__name__` falta | guardar os intervalos dos registos |
| 7 | V | `nonlocal a` ignorado em `for a in`, `except E as a`, `def a`, `import x as a`, `class a`, `del a` | `declare_function_local` |
| 8 | V | local nunca atribuído lê `None` ou o que lá estava, em vez de `UnboundLocalError` | quando a 1.ª atribuição está num bloco condicional |
| 9 | V | `__post_init__` herdado não é chamado | percorrer as classes de base |
| 10 | B | `sys.path` contorna `set_import_sandbox` | testar também `import_sandbox_` |
| 11 | V | `xs *= 2` faz uma lista nova | estender no lugar, menos nos tuplos |
| 12 | V | `print(*l)` ou `"..".format(*l)`: se o `__str__` de um item mexe em `l`, os argumentos são reescritos ou libertados (bloqueia o `main`) | `stack_top` acima dos argumentos durante a chamada |

## Menores, com erro claro
- V: nome de compreensão contado como local (`def g(): return j` com `[j for j in ..]`, **recusa um script válido**); `l += x` com dict, set, range ou gerador;
  `C.x, C.y = 5, 6`, `C.x: int = 5`, `for C.x in`, `K = C; K.x = 5`; campo de dataclass `_: KW_ONLY`; `dc.field` com `import dataclasses as dc`;
  `@ft.total_ordering`; repr de dataclass recursiva; `RW = R|W` em `Flag`; `range(IntEnum)`; `",".join` de `(str, Enum)`; `__index__`/`__float__` em
  fatias, `range`, `chr`, `[1]*obj`; `@A.x.setter` numa subclasse; `if`/`for` depois de uma compreensão no corpo de uma classe; `+Counter`; `gen.close()`
  através de `yield from`; `.zbc` antigo recusado sem falar da versão; `slice` dentro de um tuplo; `e.__context__`
- B: `deque += [2]`; `__index__` no `deque`; `math.fsum`; `divmod(timedelta, timedelta)`; `statistics.harmonic_mean`; `fnmatch.translate`; json
  `object_hook`, `parse_float`, `allow_nan`, `skipkeys`, e `default=` que esvazia o dict; `"%*d"`; `"{0} {1}".format(*l)` com `__format__` que esvazia `l`

## Visto e sem problemas
800 programas ao acaso do núcleo da linguagem; 200 scripts ao acaso de funções nativas com ASAN; a regra `zen_alloc_owned` em todos os sítios; pilhas das
fibers e recursão; opcodes em todas as tabelas; `.zbc` estragado; mais de 300 comparações de biblioteca; `inflate`; `set_sandbox`.
Por ver: MSVC e 32 bits a correr, um host verdadeiro com `set_sandbox`, linha a linha `re`, `deque`, `json`, `copy`, `time` e `compiler_expressions.cpp`.
