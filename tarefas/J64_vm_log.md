# J64: compilador e VM (noite de 25 de dezembro de 2026)

Base de comparação: `09a5547` (binário de 1 073 008 bytes). Tudo foi compilado e testado na nuvem (`tools/cloud_check.sh`, nome `vm`).

## Feito

| Assunto | Commits | Testes |
|---|---|---|
| `+`, `-` e `-x` que passam de 64 bits são `OverflowError` | `6dbad55`, `171b4c5`, `157b10f` | 290, 291 |
| Linhas 2 a 11 da revisão (`J65_revisao.md`): campos escondidos, membros de Enum, métodos nativos, argumentos com `*`, `.zbc --strip-debug`, `__post_init__` da base, listas alteradas no sítio | `1e4e644`, `81cf821`, `db6239d`, `49b6cab`, `4b1b749`, `57199a8`, `22e56ac` | 290 a 297 |
| Gerador largado ou fechado corre o `finally`; `yield from` fecha primeiro o de dentro | `c499fcd` e o grupo seguinte | 292 |
| `*` sozinho nos parâmetros, `property(f)`, `rf""`, `n.__str__()`, `match`, `nonlocal`, local lida antes de ter valor | `9ca6c32`, `a80870d` | 293, 294, 295 |
| `sys.exc_info`, `traceback`, `gc`, `globals()`, `sys.modules`, `sys.stdout = x`, `redirect_stdout`, `__defaults__`, `__annotations__` | `f1e7fd9` | 298, 403 |
| Variáveis de classe escritas por tuplo, `for`, `with`, anotação ou outro nome da classe; `@Base.x.setter` | `29a01bc` | 400 |
| `import dataclasses as dc`, `_: KW_ONLY` | `3697f4c` | 401 |
| `__index__` em fatias e `range`, `__pos__` | `78aff99` | 402 |
| f-string: `f"\\n"` dava uma mudança de linha (o escape era lido duas vezes) | `9f5cd2e` | 293 |
| `import a.b.c` dá o nome `a`, como no Python, e corre antes o `__init__.py` dos pacotes | `aa95d3c` | 404 |
| Proposta para `bytes` | `J65_bytes.md` | |

`import pkg.mod` dava o nome `mod`. Procurei nos projetos: nenhum script do zenpy conta com isso (os 490 casos são módulos do `python3`,
como `urllib.request`, ou têm `as`), por isso só `pkg` fica com nome.
