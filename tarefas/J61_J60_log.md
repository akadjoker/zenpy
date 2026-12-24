# J61 e J60 (embebimento): log da noite de 24/12

Ramo `j62-lacunas`. **Nada foi compilado nem ligado.** O C++ passou, onde se diz, só no `tools/check_syntax.sh`. Os `.py` da
biblioteca correram no CPython 3.12 e, quando dava, no zen antigo (`zen.09a5547`).

## Passos

| Commit | O que mudou | Por provar |
|---|---|---|
| `bb05105` | `run_tests.sh`: pasta do binário (`ZEN_BIN`), `.exe`/`.js`, `--without=`, reconstrói na vez da máquina (2,5 GB, `-j2`) e no CI sem ela; `ci.yml`, `release.yml` | o `--stress-gc`, que reconstrói |
| `014a78c` | testes sem `mkdtemp`, `unistd` nem caminhos Unix; em wasm não há threads e todos os programas têm `.js` | tudo fora de Linux |
| `f4fb760` | pilha em MSVC e wasm, sem `sigtimedwait` em macOS, 8 MB em mingw | MSVC e macOS só lidos |
| `439c291` | posições de 64 bits, caminhos UTF-8 e consola em Windows, `platform_file.*` | Windows a sério |
| `1d40195` | números com `.` em qualquer locale, `c_number.*` | velocidade do `str(float)` e do lexer |
| `8b8ffc6` | módulos `.py` dentro do binário, perfis `small`/`standard`/`full`, opção por módulo, `zen --modules` | o CMake nunca foi configurado, só `cmake -P` |
| `bf75454` | `deque`, `copy`, `base64`, `hashlib`, `zlib` no build | ligação e testes 341, 342 |
| `9411808` | `glob` e `fnmatch` | dentro do binário; em ficheiros passam no zen antigo |
| `a490589` | `check_syntax.sh` com `TARGET=mingw` ou `wasm` | |
| `4742bd5` | `datetime` e `logging` em hora local | precisa do `time.localtime` da J62 (a cópia de trabalho tem-no) |
| `8553543` | `re` no build; `regex.hpp` com `long long` no `unroll` | ligação; `re.match` espera pela palavra `match` do compilador |
| `0b3379c` | `test_platform.h` sem `process.h` | |
| `19ff0c5` `41294b9` `a85e922` `d380710` `599c2b3` `78900c4` | seis opções de tamanho e memória, todas OFF | tudo: ver em baixo |

Comparado com o CPython: `fnmatch` 400 000 casos e `glob` 56 438 padrões sem diferenças; hora local em 6 fusos com
mudanças de hora, 25 200 linhas iguais fora o `fold` (não existe) e o texto de erros com valores absurdos.

Verificação de sintaxe: passam todos os C++ destes commits em Linux, incluindo o `script_modules.cpp` gerado. Com mingw passam
`platform_file`, `c_number`, `stack_bounds`, `cli/main`, `test_embedding`, `re`, `hashlib`, `copy`, `deque`, `time`, `path` e `os`; em
wasm os três primeiros e `re`. Os ramos das seis opções em `vm.cpp` não foram verificados ligados. Os CMakeLists correram só com as
funções de alvos simuladas, com as opções OFF e ON.

## Amanhã, por esta ordem

```bash
tools/build.sh zen                                    # reconfigura sozinho; primeiro sinal de vida do CMake novo
build-release/bin/zen --modules
for n in 340 341 342 343 344 345; do build-release/bin/zen tests/${n}_*.py; done
tests/manual/modapps/run.sh                           # todos SAME; app_re_* e edge_re precisam de `re`
tools/build.sh && ./run_tests.sh
```

Se falhar, `git bisect` nos commits de cima. Para os hosts: o `seek` de `ZenIO` passou a `int64_t` (prisma3d
`ZenScripting.cpp:748` e zenforms `Script.cpp:436` usam `long`, que só em Windows deixa de servir).

Perfis: `cmake build-release -DZEN_MODULES_PROFILE=small && tools/build.sh zen`, e voltar com `=standard`.

## Opções por medir (uma de cada vez, e voltar a OFF)

| Opção | Comando depois de `cmake build-release -D<opção>=ON && tools/build.sh zen` |
|---|---|
| `ZEN_STRIP` | `ls -l build-release/bin/zen` |
| `ZEN_NO_UNWIND` | `size build-release/bin/zen` e o `speed_gate.sh` |
| `ZEN_NO_LIBSTDCXX` (com a anterior) | `ldd build-release/bin/zen`; `perf stat -r 200 build-release/bin/zen um.py` |
| `ZEN_EXPORT_LIST` | `size`; e `import zwv` ainda funciona (a verificação dos símbolos está na mensagem do commit) |
| `ZEN_SMALL_FIBERS` | RSS com 5000 corrotinas vivas; testes de fibers |
| `ZEN_GC_SKIP_MAIN_FIBER` | `gc_stats()` no início; `speed_gate.sh` |

As frames de fiber crescerem mesmo a pedido obriga a mexer no intérprete; `ZEN_SMALL_FIBERS` tira quase tudo (112 KB para 14).

## Limites conhecidos

- Em wasm a guarda da recursão vê a pilha do programa, não a do próprio node.
- O `deque` aparece como `deque` na lista, mas o que se importa é `_collections` (e `from collections import deque`).
- O `regex.hpp` original, em `containers`, tem o mesmo erro do `long` em 32 bits. Não lhe mexi.
- `docs/zenpy_re.md` ainda diz que `re.match` não compila: tirar o parágrafo quando o compilador aceitar o nome.
- J61, ponto 5 (`elif` no topo do ficheiro) é do compilador. Não lhe mexi.
