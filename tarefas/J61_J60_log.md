# J61 e J60 (embebimento): log da noite de 24/12

Ramo `j62-lacunas`. Na primeira parte **nada foi compilado nem ligado**: o C++ passou, onde se diz, só no `tools/check_syntax.sh`. Os `.py` da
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
| `19ff0c5` `41294b9` `a85e922` `d380710` `599c2b3` `78900c4` | seis opções de tamanho e memória | medidas: ver "Tamanho" |

Comparado com o CPython: `fnmatch` 400 000 casos e `glob` 56 438 padrões sem diferenças; hora local em 6 fusos com
mudanças de hora, 25 200 linhas iguais fora o `fold` (não existe) e o texto de erros com valores absurdos.

Verificação de sintaxe: passam todos os C++ destes commits em Linux, incluindo o `script_modules.cpp` gerado. Com mingw passam
`platform_file`, `c_number`, `stack_bounds`, `cli/main`, `test_embedding`, `re`, `hashlib`, `copy`, `deque`, `time`, `path` e `os`; em
wasm os três primeiros e `re`. Os ramos das seis opções em `vm.cpp` não foram verificados ligados. Os CMakeLists correram só com as
funções de alvos simuladas, com as opções OFF e ON.

## Tamanho (noite de 24/12, tudo compilado na nuvem)

Corridas: `51669111466` (antes dos cortes), `51670243644` (cortes), `51670798788` (velocidade), `51672077510` (final, `12e7920`).
Clang, binário sem símbolos. Alvo: `standard` até +15 % sobre 1 073 008 (`09a5547`) e `small` abaixo.

### Para onde foram os 491 KB (1 073 008 para 1 564 608, em `b293835`)

| O quê | KB |
|---|---|
| texto dos módulos `.py` | 166,6 |
| `re` | 110,4 |
| `deque` 26,5, `hashlib` 20,6, `copy` 15,3, `base64` 12,4, `zlib` 5,4 | 80,2 |
| `time` 22,7, `builtin_methods` 19,6, `os` 9,8, `path` 5,9, `sys` 3,6, `json` 2, ficheiros 1,6 | 65,2 |
| `vm_dispatch` 29,3, compilador 23, `memory` 5, `zen_arena` 3,1, `builtin_base` 2, `lexer` 1,7, exceções 0,9 | 65 |

Contado por ficheiro objeto, já com as tabelas de unwind, que passaram de 90 para 122 KB no total. As relocações subiram 12 KB e os
símbolos exportados outros 12.

### Resultado (`51672077510`)

| Binário | Bytes | Face a `09a5547` | Instruções, programa vazio | `import functools, datetime` |
|---|---|---|---|---|
| `09a5547` | 1 073 008 | | 2 227 050 | |
| **`standard`** | **1 204 048** | **+12,2 %** | 2 285 091 | 51,3 M |
| **`small`** | **789 552** | **-26,4 %** | 2 273 741 | |
| `full` | 1 318 816 | +22,9 % | 2 286 244 | 51,3 M |
| `standard` sem nenhuma opção | 1 572 800 | +46,6 % | 2 288 048 | 47,9 M |
| `standard` com gcc | 1 453 064 | +35,4 % | 2 403 221 | 67,2 M |

O que cada opção tira ao `standard` (desligada uma de cada vez):

| Opção | Tira | Por omissão no Release deste repositório | Testes com ela ligada |
|---|---|---|---|
| `ZEN_PACK_MODULES` | 122 880 | ON | passam |
| `ZEN_NO_UNWIND` | 102 512 | ON (num host, OFF) | passam |
| `ZEN_COLD_SMALL` | 86 000 | ON | passam |
| `ZEN_EXPORT_LIST` | 40 960 | ON (num host, OFF) | passam |
| `ZEN_NO_LIBSTDCXX` | 8 256 | OFF, por decidir | passam |
| `ZEN_SMALL_FIBERS` | 0 (é memória) | OFF | passam |
| `ZEN_GC_SKIP_MAIN_FIBER` | 0 (é memória) | OFF | falham `test_embedding` e `test_multi_vm` |
| `ZEN_STRIP` | 0 aqui, a medição já tira os símbolos | OFF; o `release.yml` já faz `strip` | não corridos |

As duas falhas do `ZEN_GC_SKIP_MAIN_FIBER`: os dois testes contam com o limiar antigo do coletor, que a opção muda. Lido no código,
não depurado.

### Velocidade (`51670798788`, o mesmo código com e sem as opções)

39 programas, média -0,04 % em instruções. `json` -2,8 %, `sort` -0,3 %, `re` e strings iguais. **Um passa de +1 %:** `lib_compile`
(importar sete módulos), +1,53 % em instruções e -0,2 % em tempo. Um `import functools, datetime` custa +7 % em instruções, quase tudo
de desempacotar. O compilador a `-O3` custaria parte dos 86 KB; não está medido em separado.

### Arranque

Programa vazio: +58 000 instruções (+2,6 %) face a `09a5547`. O `small`, sem os módulos novos, já tem +46 700; os módulos novos
custam cerca de 11 000 e o resto vem de fora deles. Com `ZEN_NO_LIBSTDCXX` o programa vazio desce para 599 353 (-73 %), porque o carregador
deixa de tratar a libstdc++. Falta experimentá-la com um plugin a sério (`zwv`) antes de a ligar.

### `zlib.decompress`

O `zlib` inteiro tem 3 349 bytes, contra 5 415 antes de haver `decompress`, por partilhar a tabela do CRC e os argumentos e usar `-Os`. O
`inflate` são 3 393 e já era preciso para os módulos. O custo isolado do `decompress` não foi medido. O `crc32` ficou mais lento.

### Ainda se pode cortar

- `VM::execute_plain` (111 581) e `execute_metered` (100 802) são duas cópias do intérprete. É da VM.
- `re` tem 103 KB; é o módulo mais caro. Tirar da `standard` deixava-a perto de +2,5 %.
- `-z pack-relative-relocs`: perto de 38 KB por estimativa, mas pede glibc 2.36.

### Aplicações de `tests/manual/modapps` que não dão igual

- `app_undo_history`: `Thing.made += 1` é erro de compilação. `edge_copy_random`: `hooks` lido numa função interior antes da
  atribuição, também. São do compilador.
- `edge_base64*` e `edge_datetime`: a nuvem tem o Python 3.12.16, mais rígido; no `base64` o 3.12.3 daqui responde como o zen.
- Os oito `*.first.py` também não dão igual; são do lado da VM e do compilador.

## MSVC e wasm (noite de 24/12)

Corrida `51678593353` (trabalhos `msvc` e `web` do `cloud_check.sh`): passam 379 de 380 e 378 de 379; falha só o 258, da VM, já
corrigido em `2a0cacc`.

Corrida final `51685565070`: `msvc`, `web`, `tests` e `sanitizers` verdes. A `ci.yml` completa não voltou a correr.

- `open` obedece ao `newline=` ao escrever, em todos os sistemas (era aceite e ignorado), e aceita `buffering`, `encoding`, `errors` e
  `newline` por posição. Com `newline=""` a leitura por linhas ainda converte os fins; o CPython não.
- Ficheiros em Windows: abertos com `FILE_SHARE_DELETE`, porque um registo antigo da VM pode manter vivo um `File` já largado e então uma
  recolha não chega. `remove`, `rename`, `replace` e `rmdir` recolhem uma vez e tentam de novo. Diferença para o CPython: remover um
  ficheiro ainda aberto funciona em vez de dar `PermissionError`.
- Fins de linha: a conversão é feita no `File` e o ficheiro abre sempre em binário. O modo de texto da biblioteca C erra o `tell()` com `\n`
  simples e para num Ctrl-Z.
- `localtime`, `gmtime` e `mktime` fora de 1970 a 3000: usam o ano igual do ciclo de 400 anos. O CPython em Windows dá erro.
- O 205 e o 307 mudaram só onde o CPython em Windows também dá outro número (tamanho e posição com `\r\n`).
- wasm: os erros de compilação vão para `console.error`, e é daí que o teste os lê; a musl aceita qualquer locale e mantém o ponto.

## Limites conhecidos

- Fora de Windows, `read()` em modo de texto deixa `\r\n` como está, e `readline()` converte; o CPython converte nos dois.
- O `open` recolhe quando faltam descritores mesmo dentro de `map` ou `sort`, onde `collect()` espera (`VM::collect_from_script`): por rever.
- Em wasm a guarda da recursão vê a pilha do programa, não a do próprio node.
- O `deque` aparece como `deque` na lista, mas o que se importa é `_collections` (e `from collections import deque`).
- O `regex.hpp` original, em `containers`, tem o mesmo erro do `long` em 32 bits. Não lhe mexi.
- `docs/zenpy_re.md` ainda diz que `re.match` não compila: tirar o parágrafo quando o compilador aceitar o nome.
- J61, ponto 5 (`elif` no topo do ficheiro) é do compilador. Não lhe mexi.

## Tamanho às 00:30 de 25/12 (corrida `51693889680`, `ccd31c6`)

| Binário | Bytes | Face a `09a5547` |
|---|---|---|
| **`standard`** | **1 339 248** | **+24,8 %** (o alvo era +15 %, 1 233 959) |
| `small` | 871 488 | -18,8 % |
| `full` | 1 458 096 | +35,9 % |

O `standard` subiu 135 KB desde o fecho anterior (1 204 048). Antes de um corte de 16 KB feito agora, a subida era de 152 KB: os
módulos `.py` 31 KB (empacotados), `dataclass_source` 33, `vm_dispatch` 27, compilador 16, `io` 6, exceções 5, `os` 5, ficheiros 4, `sys` 4, `math` 3,
`errno` 3, o resto 15. O corte: `dataclass_source` e `errno` passaram para a lista dos compilados para tamanho (`ZEN_COLD_SMALL`).

Os dezasseis módulos novos somam cerca de 23 KB; passá-los para o perfil `full` não chega ao alvo e um `import argparse` deixava de dar. Só
tirar o `re` (103 KB) chega perto (cerca de 1 236 000), e não o fiz: é dos módulos mais usados (362 de 2 684 scripts).

`os.cpu_count()` usava `std::thread` e partia a ligação com `ZEN_NO_LIBSTDCXX`; já não usa (`6785eba`).

## Tamanho às 02:00 de 25/12

| Binário | `20cb830` | Agora (corrida `51705689807`) | Face a `09a5547` |
|---|---|---|---|
| **`standard`** | 1 355 632 (+26,3 %) | **1 142 512** | **+6,5 %** |
| `small` | 883 776 | 756 800 | -29,5 % |
| `full` | 1 474 480 | 1 265 456 | +17,9 % |

Dos 213 KB a menos, 105 são da VM (um só ciclo do intérprete, `6dbad55`). O resto é daqui; o que se corrigiu da revisão J65 custou 8 KB.

Por ficheiro, código mais constantes, antes de ligar:

| Ficheiro | Antes | Depois | |
|---|---|---|---|
| `vm_dispatch.cpp` | 321 691 | 216 986 | -104 705 |
| `builtin_re.cpp` | 103 748 | 58 400 | -45 348 |
| `dataclass_source.cpp` | 33 497 | 18 703 | -14 794 |
| `builtin_subprocess.cpp` | 29 658 | 24 917 | -4 741 |
| `builtin_methods.cpp` | 18 872 | 14 256 | -4 616 |
| `builtin_random.cpp` | 21 379 | 17 185 | -4 194 |
| `builtin_exceptions.cpp` | 20 357 | 16 374 | -3 983 |
| `builtin_hashlib.cpp` | 16 831 | 12 861 | -3 970 |
| `builtin_math.cpp` | 24 912 | 21 106 | -3 806 |
| `builtin_base64.cpp` | 10 297 | 6 699 | -3 598 |
| `script_modules.cpp` | 72 696 | 69 184 | -3 512 |
| `builtin_deque.cpp` | 20 950 | 18 022 | -2 928 |
| `builtin_xml.cpp` | 16 003 | 13 680 | -2 323 |
| `builtin_os.cpp` | 14 313 | 12 032 | -2 281 |
| `process_posix.cpp` | 11 273 | 9 324 | -1 949 |
| `builtin_base.cpp` | 66 975 | 65 028 | -1 947 |
| `builtin_errno.cpp` | 3 038 | 1 466 | -1 572 |
| `builtin_time.cpp` | 15 149 | 13 589 | -1 560 |
| `builtin_struct.cpp` | 7 757 | 6 581 | -1 176 |
| `builtin_net.cpp` | 4 157 | 3 512 | -645 |
| `builtin_file.cpp` | 11 707 | 11 062 | -645 |
| `debug.cpp` | 17 996 | 17 422 | -574 |
| `builtin_sys.cpp` | 7 468 | 7 042 | -426 |
| `builtin_io.cpp` | 10 730 | 10 304 | -426 |
| `compiler.cpp` | 42 630 | 43 387 | +757 |
| `compiler_expressions.cpp` | 45 703 | 46 628 | +925 |
| `builtin_path.cpp` | 8 920 | 9 933 | +1 013 |
| `builtin_json.cpp` | 25 935 | 27 518 | +1 583 |
| `native_args.cpp` | 2 502 | 4 413 | +1 911 |
| `compiler_statements.cpp` | 77 652 | 82 562 | +4 910 |

Os três do compilador e o `vm_dispatch` mudaram pelo trabalho da VM.

### O `re`: de 104 para 58 KB (pedido: 50)

O alvo não foi atingido. Porque custava tanto: o ficheiro inteiro a `-O3`, quando só o `Runner` corre por carácter; dois leitores completos do
mesmo padrão (o tradutor e o `Parser` do motor); um verificador de argumentos só seu. Não havia tabelas Unicode nem cópias dos modelos por
tipo. O que ficou é código espalhado: a função maior é o tradutor, com 5,7 KB; o `Runner::exec` tem 4.

- 224 000 padrões ao acaso contra o CPython 3.12, e mais 16 000 depois das correções da J65: velho e novo iguais em todas as linhas. Contra
  o CPython sobram as recusas já declaradas e uma diferença antiga: `lastindex` quando grupos repetidos fecham no mesmo sítio
  (`(?=(?>[^ab]{2,}\n*\S){1,2}(?P<n>[^ab])+)(\D??)`).

### Como

- `ZEN_SMALL_BEGIN` / `ZEN_SMALL_END` (`common.h`, só clang): o que um script chama uma vez fica pequeno e os ciclos do mesmo ficheiro ficam a
  `-O3`. Uma função guarda o atributo da **primeira declaração**: uma declaração antecipada dentro da zona faz lenta a função lá fora (aconteceu no `json`).
- Os ficheiros que esperam pelo sistema vão a `-Oz`. O compilador fica em `-Os`: a `-Oz` os `import` pediam 18 % mais instruções.
- Os comentários dos módulos `.py` entram como linhas vazias (os números das linhas ficam). O que está entre aspas triplas fica como está; onde o
  `embed_modules.cmake` não o distingue (aspas triplas depois de `#` ou de outra aspa na linha), a construção para e diz o ficheiro e a linha.

### Velocidade

Instruções antes e depois dos cortes, na mesma VM (`51702724143`): `lib_re` 0,0 %, `lib_json` +0,2 %, `lib_random` -2,7 %, `lib_deque` -2,2 %,
`lib_compile` -0,9 %, `lib_hash` +3,5 % (tempo +1,8 %). Essa comparação leva também um acerto da VM no salto do ciclo, que ajuda todos.
O `re` novo contra o de antes do leitor (`51701026391`): +2,3 % de instruções, +0,1 % de tempo.

### Por fazer

- `-z pack-relative-relocs`: perto de 38 KB por estimativa, mas pede glibc 2.36.
- As mesmas zonas pequenas em `vm.cpp` e `vm_dispatch.cpp` (ordenar, criar a VM, importar): são da VM.

## Revisão J65, linhas da biblioteca

- 1, 3 e 10 corrigidos em `abc4694`, com o teste 355 (também em ASAN) e um teste do host para o `sys.path`.
- O mesmo padrão noutros sítios: o `os.walk` tinha-o; `shutil.move` de uma pasta para dentro de si própria por uma ligação copiava e depois
  apagava a origem; `zen --dump a.py a.py` escrevia por cima do script. O `realpath` passou a seguir ligações e há `os.path.samefile`.
- Da VM, comunicados: o iterador de lista (`__position`) e os argumentos de `f(*xs)` numa função nativa, que ninguém segura
  (é essa a causa do `format(*l)`; o `print(*l)` tem o mesmo).
- Das menores ficaram feitas todas as outras de B (teste 356). `math.fsum` com muitos números grandes escrevia fora da sua tabela.
- O `CPython` não aceita `__index__` no `maxlen` do `deque`; aqui também não.
