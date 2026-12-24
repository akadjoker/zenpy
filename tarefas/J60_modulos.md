# J60: módulos   (depois da J59 e da J61). Refeita a 2026-12-24 depois de ver ramos e projetos irmãos

**O plano que manda é a `J43_modulos.md`** (2026-12-11): API de cada módulo, casos de fronteira, perfis de build ao estilo do
mruby e módulos escritos na linguagem embutidos. Dela só está feito `heapq` (J47) e o essencial de `sys` (J51). As regras de
build da J43 estão velhas: valem as de agora (só `build-release`, lock comum, `-j2`). Esta página só diz o que mudou desde então.

## O que já existe e se aproveita
| Módulo | Já escrito em | Falta |
|---|---|---|
| `re` | motor em `containers/include/ct/regex.hpp`; ligação antiga em `zenvm/libzen/src/builtin_regex_lre.cpp` (outro motor, API que não é a do Python) | ligar o `ct::regex` com a API do Python (a J43 dizia que não havia motor) |
| `base64`, `hashlib` | `zenvm/libzen/src/builtin_base64.cpp`, `builtin_crypto.cpp` (md5, sha256) | nomes do Python; sha1 e sha512 |
| `csv` | `zenvm/libzen/src/builtin_csv.cpp` (parse, stringify) | `reader`, `writer`, `DictReader`, `DictWriter` |
| `zlib`, `zipfile` | `zenvm/libzen/src/builtin_zip.cpp`, com miniz | API do Python; a escolha do miniz vinha marcada como decisão do Luis |
| `logging` | `zenvm/libzen/src/builtin_log.cpp` | API do Python |
| `ini`, `easing`, `utf8`, `file` binário | `zenvm/libzen/src/` | só se um programa pedir |
| `sqlite`, `audio`, `raylib`, `sdl2`, `opengl`, `glm`, `stb_*`, `dnn`, `gif` | `zenpy_projects/modules` | nada: ficam fora do zenpy, como plugins |

A zenvm usa quase o mesmo `NativeLib` (o zenpy ganhou `flags`): portar é sobretudo mudar nomes e mensagens.
Por escrever de raiz: `collections`, `itertools`, `functools`, `operator`, `string`, `copy`, `bisect`, `textwrap`,
`statistics`, `datetime`, `typing`.

## Ordem
1. J43a: perfis, opção para o `xml`, módulos na linguagem embutidos. 2. `collections`, `itertools`, `functools`, `operator`,
`string`, `copy`, `bisect`. 3. `re`. 4. `base64`, `hashlib`, `csv`. 5. `datetime`, `statistics`, `textwrap`, `logging`. 6. `zlib`.
Uso contado no TheAlgorithms (1587 ficheiros): collections 165, typing 125, dataclasses 57, itertools 33, string 21, functools 18.

## Ramos (vistos a 2026-12-24)
Tudo está em `main`, exceto:
- `j40-jit-1-template`, `j40-jit-2-guardas`: o JIT, fechado por decisão. Não mexer.
- `script-info`: já está em `main` por outro commit.
- `origin/test/complex-apps`: 20 commits de 2026-12-09, por juntar. Corridos com o zen de `45e63c1`: 23 programas iguais ao
  CPython. **Um bug que ele corrigia (7a4d806) continua em `main`:** objetos sem `__hash__` como chave de dict/set têm todos hash
  0 (20 mil num set: ~3400 ms, CPython 3 ms); vai corrigido no passo D da J55. Nenhum módulo lá dentro. **Vale a pena trazer para `main` só
  `tests/apps/`** (emuladores 6502, CHIP-8, SNES, Spectrum, Lisp...), não o código, que está 470 commits atrás.
  Diferenças que ficam: tuplos escritos como listas (8 programas, a mais comum), escrita em variável de classe, `@property`,
  `yield a, b`, `startswith` com início, `match` como nome.

## Pedido da sessão Animator (24/12, 20h)
- `glob`: `glob.glob("dir/*.png")` chega (com `iglob` e `**` se for barato), sobre `os.listdir` e um `fnmatch` pequeno, em `.py` embutido.
