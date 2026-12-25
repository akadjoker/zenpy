# J64: segunda caça, dez programas em Python simples (2026-12-25)

Programas em `tests/manual/natural3/`, 100 a 250 linhas cada, escritos para o `python3` e só depois corridos no zen, sem os alterar.
`tests/manual/natural3/run.sh [zen] [-v]` compara a saída e o código de saída. A isto juntei 138 casos pequenos do que um programador
escreve sem pensar, e contei em 2 684 ficheiros `.py` deste PC quantos usam cada coisa: é o número entre parênteses nas tabelas.

## Resultado

| Binário | Iguais |
|---|---|
| primeira corrida (`70794b5`) | **2 de 10** (n03, n10) |
| só com as correções da biblioteca (`20cb830`, corrida `51692460797`) | **5 de 10** (mais n01, n02, n09) |
| com o trabalho da VM ainda por entregar (corrida `51693422645`) | **7 de 10** (mais n05, n06) |

O que falta nos três, com esse último binário:

| Programa | Falta | Caso mínimo |
|---|---|---|
| n04 | o primeiro `auto()` de uma `Flag` perde-se: `TAKE` desaparece e os outros descem um | `class T(Flag): TAKE = auto(); LIGHT = auto()` dá `LIGHT=1`. O teste 283 também falha |
| n07 | `"a" + 1.0` dá `"a1"` em vez de `TypeError` | ver o ponto 1 da lista |
| n08 | `"area" in shape.__dict__` depois de uma `cached_property` é `False` | o valor é guardado com o nome `_cached_C.x` |

Dos 138 casos pequenos, 57 ainda diferem com esse binário (eram 76 antes dos últimos módulos).

## Para a VM e o compilador, por ordem de frequência

### Primeiro: valores errados sem aviso

1. **`texto + número` junta em vez de dar `TypeError`.** `"a" + 1` dá `"a1"`, `1 + "a"` dá `"1a"`, `"a" + None` dá `"anil"` e `[1] + "x"` dá
   `"nilx"`. Um `except TypeError` nunca corre e o `nil` vai parar ao texto do utilizador. **Pode mudar sem medo:** nos 3 247 scripts dos projetos
   só três sítios somam um texto com um número à vista, e são testes do zenpy. O que não se vê no texto (uma variável) só se sabe correndo.
2. **`len`, índices e `upper` de um texto com acentos contam bytes:** `len("é")` é 2, `"héllo"[1]` é meio carácter, `"é".upper()` fica `é`.
   Escolha antiga da linguagem, mas nota-se em português.
3. **`__slots__` não recusa** um nome que não está lá (o CPython dá `AttributeError`).

### Depois: o que não corre

| O quê | Ficheiros | Caso mínimo | Hoje |
|---|---|---|---|
| `b"..."`, `bytearray` (86), `bytes` (75), `memoryview` (36) | 251 | `b"PK\x03"[0]` | erro de compilação. Um texto já é uma sequência de bytes: aceitar o prefixo `b` como texto fazia compilar 108 scripts dos projetos, mas `b"a"[0]` daria `"a"` e não `97` |
| `x[a:b, c]` | 119 | `m[:, 1]` | feito pela VM; falta `del m[:, 1]` (teste 280) |
| `sys.version_info.major` | 65 usam `version_info` | `sys.version_info.major` | é um tuplo sem nomes; comparar com `(3, 8)` funciona |
| `globals()`, `locals()` (28), `exec()` (26), `compile()` (27), `__import__` (38) | 58 | `globals()["x"]` | `NameError` |
| `threading.Thread` | 52 | `Thread(target=f).start()` | `NotImplementedError` com o motivo; `Lock`, `RLock`, `Event`, `Semaphore`, `local` existem |
| `sys.modules` | 33 | `sys.modules[__name__]` | não existe |
| duas classes de base | 32 | `class C(A, Mixin)` | erro com explicação |
| `traceback.print_exc()` (18), `format_exc()` (9), `sys.exc_info()` (13) | 43 importam `traceback` | `except E: traceback.print_exc()` | falta à VM dizer qual é a exceção que está a ser tratada; o resto do módulo é `.py` |
| inteiros com mais de 64 bits | 20 | `2 ** 100` | erro de compilação ou `OverflowError` |
| atribuir a um atributo de um módulo | 17 | `sys.stdout = buf` | `AttributeError`; também impede `contextlib.redirect_stdout` |
| `.to_bytes`, `.from_bytes`, `.hex` | 14 | `(5).to_bytes(2, "big")` | sem `bytes` |
| classe dentro de classe | 13 | `class A: class B: pass` | erro com explicação |
| `async def` | 11 | `asyncio.run(main())` | sem ciclo de eventos |
| `f.__annotations__`, `f.__defaults__` | 11 | `f.__annotations__` | `AttributeError`; `inspect` (72 importam) precisa deles |
| `class A(B, chave=1)`, metaclasses | 10 | `class M(type)` | só `metaclass=ABCMeta` |
| `__setattr__` | 9 | | erro com explicação |
| `type("A", (), {})` | 8 | | `TypeError` |
| `class S(str)`, `class I(int)` | menos de 8 | `class S(str): pass` | erro com explicação; `dict`, `list` e `tuple` já dão no binário da VM |
| `rf"..."` e `fr"..."` | 4 nos projetos | `rf"\d{n}"` | erro de compilação. É só do lexer |
| `for a, (b, *c) in xs` | 1 nos projetos | | erro com explicação |
| números complexos, `__set_name__` | poucos | `2j` | erro |
| `+obj` | poucos | `__pos__` | diz `bad operand type for unary -` |

Só no texto que se imprime: `print(type(1))` dá `int` em vez de `<class 'int'>`, `frozenset({1})` sai `{1}` e `slice(1, 2, None)` sai
`<slice object>`.

`__getattr__` (22), `"s" * (a != b)` (13), `def _`, `Flag`, `class L(list)` e `@f.register` com anotação já estão no binário da VM.

Procurei e está bem: um gerador que se chama a si próprio aguenta 300 níveis.

## O que corrigi

**Módulos novos na biblioteca:** `argparse`, `pathlib`, `shutil`, `tempfile`, `fractions`, `threading` (sem `Thread`), `warnings`, `types`, `platform`,
`timeit`, `pprint`, `html`, `shlex`, `getopt`, `queue`, `binascii`; `collections.abc` e as classes dele em `isinstance`; `StrEnum`, `TypedDict`.

**Diferenças em módulos que já havia:**

| Caso | Antes | Agora |
|---|---|---|
| `f.read()` e linhas com `"\r\n"` ou `"\r"` | ficavam | `"\n"`; `newline=""` e `"rb"` deixam-nas |
| `os.stat`, `lstat`, `scandir`, `system`, `getpid`, `cpu_count`, `devnull`, `pardir` | não existiam | existem |
| `os.path.relpath`, `getmtime`, `islink`, `lexists`, `commonprefix`, `normcase`, `sep` | não existiam | existem |
| `open(Path("a"))`, `os.remove(Path("a"))` | `TypeError` | aceitam `__fspath__` |
| `math.sqrt(obj)`, `math.floor(obj)` | `TypeError` | usam `__float__`, `__floor__`, `__ceil__`, `__trunc__` |
| `"texto" % {}` | `TypeError` | texto |
| `open("x", "x")` em Linux | `EINVAL` | cria, ou `FileExistsError` |
| `datetime.strptime` | recursão num gerador | iterativo |
| `json.JSONDecodeError` | sem lugar do erro | classe com `msg`, `lineno`, `colno`, `pos` |
| `json.dumps(x, cls=E)` | não existia | existe, com `JSONEncoder` |
| `sys.path.insert(0, d)` | sem efeito no `import` | o `import` procura lá |
| `sys.executable`, `isatty`, `getrecursionlimit`, `getdefaultencoding`, `intern` | não existiam | existem |
| `r"""a"" b"""` | perdia uma aspa | fica como está |
| `isinstance(defaultdict(), dict)` | `False` | `True` |

Testes 347 a 353; o que os módulos pequenos fazem e não fazem está em `docs/zenpy_small_modules.md`.

**Módulos que ainda não há**, por número de scripts que os importam: `unittest` 119, `inspect` 72, `socket` 52, `traceback` 43, `signal` 40,
`urllib.parse` 38, `optparse` 30, `zipfile` 27, `stat` 24, `pickle` 19. `inspect` e `traceback` esperam pela VM; `urllib.parse` e
`optparse` são `.py` simples.
