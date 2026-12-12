# J50: três valores errados sem aviso, só se forem de graça: log   (Sonnet, 2026-12-12)

Ramo `j50-valores-errados`, a partir do `main` `7c6cfcd` (o commit `013f6fd` só traz a tarefa). Base do speed gate:
`013f6fd` (`tools/speed_gate.sh --record` feito antes de mexer no código, com `build_release`, clang). Binário de base
copiado para o scratchpad (`zen_base`). Sem commits. Tudo com `nice -n 19`, `ninja -j2`, `systemd-run ... MemoryMax=4G`.
Limite da tarefa: +0,2% de instruções em qualquer programa do gate, memória por objeto (`sizes.py`) igual, bytecode dos
programas sem o caso igual (252 ficheiros de `bench/py`, `tests/`, `tests/manual/{cross_lang_bench/zen,microbench,sizes}`,
`zen --dump x.zbc --dis-only`; dumps da base e de cada passo comparados com `diff -r`).

## Resultado

| caso | estado | pior programa do gate | memória | bytecode |
|---|---|---|---|---|
| 1. `enumerate`/`zip` nas compreensões (145) | corrigido | +0,01% (`game_frame`, `strings`) | `sizes.py` igual; 200 000 elementos: 77 540 KB -> 48 668 KB | 3 dos 252 mudam (os que têm o caso: `148`, `84`, `176`); os outros iguais |
| 2. `global` mudado por uma função no ciclo (187) | corrigido no topo do ficheiro | +0,00% (com o 1) | igual | nenhum dos 252 muda |
| 3. argumentos a mais (136, 143) | corrigido em parte | +0,05% (`tables`, `strings` +0,03%) | igual | não toca no compilador |

Estado final, gate completo contra `013f6fd` (limite 0,2%): `speed gate: 30 programs, worst +0.05% (limit 0.20%) ok`.
As outras linhas: `strings` +0,03%, o resto entre -0,00% e +0,00%.

## 1. `enumerate`/`zip` ao vivo nas compreensões

`Compiler::comprehension_into` (`compiler_expressions.cpp`) usa agora o `OP_ZIPNEXT`, como o `for`, quando o iterável de
uma cláusula é `zip(...)`/`enumerate(...)` e a chamada acaba num `if`, `for`, `]`, `}` ou `)`: a deteção é a
`builtin_zip_call_ahead` do `for` (ganhou o parâmetro `comprehension`, que muda só o que pode vir depois do `)`), e a
leitura dos argumentos foi extraída para `zip_call_arguments` (o `for` chama-a; o código gerado do `for` não mudou: os 249
ficheiros sem compreensões sobre zip têm bytecode igual). Nomes simples e tantos como as fontes: `ZIP_SPREAD`, sem pares.
Sem opcode novo nem mudança do formato do bytecode. Vale para lista, set, dict e o gerador passado a uma chamada (as quatro
chamadas de `comprehension_into`).
- `[up(i, x) for i, x in enumerate(v)]` dá `[1, 2, 3, 4]` (CPython igual); set, dict e `sum(... for ... in enumerate(v))` também.
- Micro-teste (`m1.py`: 10 voltas de três compreensões sobre listas de 200 000, uma de dict): base 0,70 / 0,64 s e 77 540
  / 77 664 KB; novo 0,35 / 0,37 s e 48 668 / 48 604 KB. Instruções: 2 861 109 079 -> 1 930 905 169 (-32%).
- Speed gate com só este caso: pior +0,01%. `tests/225`.
- `z = zip(a, b)`, `enumerate(zip(a, b))`, `list(zip(a, b))` continuam a construir os pares (documentado). Verificado: no
  CPython `[bump(i, y) for i, (x, y) in enumerate(zip(a, b))]` vê a mudança de `b`, no zenpy não (o `zip` de dentro é um valor).

## 2. Função que muda o global do ciclo (187)

`Compiler` guarda os nomes que uma `def` declara `global` (`fn_globals_`, 32 nomes, só `global` e só dentro de funções;
`declared_global_by_def`). No `for_statement`, no ramo de variável global (`outer_global >= 0 || unpack_globals`) do
topo do ficheiro, `own_variable` fica verdadeiro se um dos nomes está lá: o corpo usa então o próprio global (o
`SETGLOBAL` a cada volta já existia) em vez do registo do ciclo. Ciclos sem o caso: mesmo bytecode (252 ficheiros).
- `for i in range(3): f(); print(i)` com `def f(): global i; i = 9` dá `9 9 9` e depois `9` (CPython igual); também
  `for k in [1,2,3]`, `for a, b in ...`, e o valor depois do ciclo. `tests/226`.
- Speed gate: pior +0,00%.
- Fica (documentado): um ciclo dentro de uma função que declara o nome `global` (`def run(): global i; for i in range(3): f()`
  imprime `0 1 2`, o CPython `9 9 9`; depois do ciclo o valor é o certo). A tarefa dizia só o topo do ficheiro; tirar a
  condição `state_->parent == nullptr` em `for_statement` cobriria-o (muda o código só desses ciclos): não o fiz, e fica
  para o utilizador decidir. Uma função definida depois do ciclo não existe ainda quando ele corre (NameError), por isso
  esse caso não se põe no topo do ficheiro.

## 3. Argumentos a mais

Macro `NO_ARGS()` em `vm_execute.inl` (`arg_count != 0` com `__builtin_expect`, `TypeError: m() takes no arguments (N
given)`), mais limites nos casos que já tinham um ramo para o argumento.
Feito (`tests/227`): `str.upper`, `lower`, `reverse`, `title`, `capitalize`, `swapcase`, `isalpha`/`isdigit`/`isalnum`/
`isspace`/`isupper`/`islower`; `list.copy`, `reverse`, `clear`, `pop` (mais de 1, dentro do ramo que já existia),
`sort` (mais de 1 posicional); `dict.keys`, `values`, `items`, `copy`; `set.values`, `copy`; em `builtin_random.cpp`
`seed` (até 2, como no CPython), `randrange`, `randint`, `uniform`, `choice`, `shuffle`, `sample`; `os.getcwd`.

Medições (cada uma contra `013f6fd`, acumuladas com 1 e 2):

| passo | pior | |
|---|---|---|
| A: str (upper, lower, reverse, title/cap/swap, is*), list.copy, dict keys/values/items/copy, set values/copy | +0,05% (`tables`), `strings` +0,04% | fica |
| B1: `list.pop` (no ramo) e `list.sort` | +0,00% | fica |
| B2: `list.reverse`, `list.clear`, `dict.clear`, `set.clear` | +2,82% (`call_m_typed`), +2,47% (`method_call`), +1,33% (`call_m_void`), +1,21% (`call_m_dyn`), +1,12% (`foreach`), +0,36% (`binary_trees`) | desfeito |
| só `list.reverse` (sem os `clear`) | +0,05% | fica |
| `list.reverse` + `dict.clear` + `set.clear` | +2,82% (os mesmos programas) | `dict.clear`, `set.clear` desfeitos |
| `list.reverse` + `list.clear` | +0,05% | fica |
| C: `str.len`, `list.len`, `dict.size`, `set.size` | +2,82% (os mesmos programas) | desfeito |
| `strip`/`lstrip`/`rstrip` com mais de 1 argumento (no ramo do argumento) | +2,82% (os mesmos programas) | desfeito |
| random + os.getcwd (outros ficheiros, fora do `execute`) | +0,05% | fica |

Os programas que sobem não chamam nenhum destes métodos: são chamadas de métodos de classes. O efeito é do código gerado
do `execute` (o clang muda alguma coisa com uns cases a mais); a causa exata não foi investigada, só medida. Não se
contornou: as correções que o provocam estão desfeitas. Por isso `len`/`size`/`dict.clear`/`set.clear`/`strip` ficam como
estavam. Atenção: este tipo de salto aparece e some com mudanças pequenas no `execute`; quem mexer nos cases dos
métodos tem de voltar a correr o gate.

Documentado como ainda ignorando argumentos a mais (verificado com `zen`): `d.clear(1)`, `st.clear(1)`, `s.strip("a", 1)`,
`lstrip`, `rstrip`, os métodos só do zenpy (`len`, `size`, `sub`, `slice`), `time.time(1)`, `time.sleep(0, 1)`,
`json.loads("1", 2, 3)`, `math.prod([1], 2, 3)`. Não se mexeu em `net.*` nem `http.ping`.

## O `None` por campo em falta (resto do 139)

Não se mexeu. O texto da entrada 139 já descreve o risco (ABERTO, +1,3% medido) e leva agora uma linha da J50 a dizer
que se confirmou e que não se muda.

## Documentação

`docs/zenpy_python_compat.md` (secção «Where it still differs from Python»), três pontos, cada frase provada com
`build_release/bin/zen` (e `--strict` onde interessa; tudo igual nos dois modos exceto o `d[k]`):
- extra arguments: a lista do que passou a `TypeError` e do que fica (`d.clear(1)`, `st.clear(1)`, `strip`, `len`/`size`/
  `sub`, `time.time(1)`, `time.sleep(0, 1)`, `json.loads(s, 1, 2)`). Provada com `p10.py`/`p11.py`/`tests/227`.
- `zip()`/`enumerate()`: como valor (`z = zip(a, b)`, `enumerate(zip(a, b))`, `list(zip(a, b))`) criam os pares logo; no
  `for`, nas compreensões de lista/set/dict e no gerador passado a uma chamada são ao vivo. Provado com `tests/225` e o
  micro-teste do `z` (`[[1, 10], [2, 20]]` contra `[(1, 10), (2, 99)]` no CPython).
- a linha «A `for` variable is not visible after the loop» era falsa (`for i in range(3): pass; print(i)` dá `2`, também
  numa função e com `for a, b`); agora diz que a variável fica, que depois de um ciclo que não correu não existe
  (NameError, provado), e o limite do `global` (topo do ficheiro com a `def` antes: visto; dentro de uma função que
  declara o nome: o corpo lê o valor do ciclo).
`bugs.md`: entradas 136, 139, 143, 145, 187 com o estado novo. `CHANGELOG.md`: três linhas em `## Unreleased`.

### Animator e coco (só os `.md`, sem build, sem tocar em submódulos nem em C++)

O animator e o coco têm o `third_party/zenpy` / `external/zenpy` no `7c6cfcd` (o `main` de antes da J50). Estas
alterações só saem com o zenpy novo, por isso os textos descrevem o que é igual antes e depois (dados medidos com
`zen_base`, o `7c6cfcd`, em `--strict` e sem):
- `animator/docs/SCRIPTS.md`, secção «zenpy is Python with a few differences». Corrigidas duas linhas que já não eram
  verdade: «A `for` variable is not visible after the loop» (é visível) e «no `with` on your own classes» (`with` com
  `__enter__`/`__exit__` próprios corre; provado em `--strict`). Linhas novas: inteiros de 64 bits que dão a volta sem
  aviso (`9223372036854775807 + 1`, `4611686018427387904 * 4` dá `0`, `2 ** 63` é float), strings em bytes (`len("é")`
  é 2), a ordem de um `set`, `zip`/`enumerate` como valor e o que não mudar durante uma compreensão, o `global` no
  ciclo (escrito como conselho que vale antes e depois: passar por parâmetro) e os métodos que ainda ignoram argumentos
  a mais (só os exemplos que continuam a ignorar depois: `d.clear(1)`, `s.strip(chars, 1)`, `time.sleep(0, 1)`).
  Não escrevi nada que só valha com o zenpy novo (compreensões ao vivo, `s.upper(1)` a dar erro).
  Modo estrito: o animator chama `vm.set_strict(true)` (`src/script/ScriptVm.cpp:243`); as linhas novas dão o mesmo
  em estrito e em não estrito.
- `coco/docs/MCP.md`: cinco linhas de texto por baixo do `run_script` (~108), com as mesmas diferenças. O coco não chama
  `set_strict` (verificado por pesquisa em `src/`), por isso o texto diz também o que é do modo não estrito (`d[k]` em
  falta é `None`, `"a" + None` é `"anil"`, `1 + "a"` é `"1a"`; provado). O ficheiro é em português e a tabela das tools é
  gerada por `tools/mcp_tools_table.py`; as linhas novas são em inglês (como a tarefa pedia, e como as outras linhas da
  tabela) e ficam sob a linha do `run_script`: uma regeneração da tabela apaga-as.
- Quando o zenpy dos dois subir: no animator e no coco, rever as linhas «zip/enumerate» (as compreensões e o gerador
  passam a ser ao vivo: pode dizer-se que só o valor guardado numa variável lê no início), «`global` no ciclo» (o topo do
  ficheiro com a `def` antes passa a funcionar) e «extra arguments» (`s.upper(1)`, `xs.copy(9)` passam a `TypeError`).

### O texto chega ao cliente MCP?

- **animator: chega.** `docs/SCRIPTS.md` e `docs/MCP.md` são embebidos no executável (`animator_scripts_md`, gerado no
  CMake) e a tool `read_doc` (`src/mcp/McpServer.cpp` ~5506) devolve-os por secção: `read_doc name=scripts
  section="zenpy is Python with a few differences"` (ou `grep`). A descrição do `run_script` acaba em «Full guide with
  examples: docs/SCRIPTS.md» e a do `read_doc` diz que `scripts` é a API do `run_script`. Não vi o `read_doc` ser
  mencionado nas `instructions` do `initialize` (`kInstructions`, ~599), por isso um LLM só o encontra pela lista de
  tools e pela descrição do `run_script`, que fala do ficheiro e não da tool.
- **coco: não chega.** `docs/MCP.md` é só para humanos (nenhum código o lê). O cliente recebe a descrição do `run_script`
  (`src/mcp/McpToolsScript.cpp`, acaba em «Details: guide script»), as `instructions` do `initialize` (`kInstructions` em
  `src/mcp/McpServer.cpp`, até 1500 caracteres) e o texto da tool `guide` com `topic=script` (`kScript` em
  `src/mcp/Guide.cpp` ~460). Esse tópico lista a API do `mesh` e não diz nada sobre as diferenças do zenpy. Faltava: uma
  linha ou duas no `kScript` (por exemplo as quatro de cima: inteiros de 64 bits, strings em bytes, `d[k]` em falta é
  `None`, tuplos são listas). Não mexi no C++, como pedido.

## Testes

Novos: `tests/225_comprehension_zip_enumerate_live.py`, `tests/226_loop_global_set_by_function.py`,
`tests/227_method_extra_arguments.py` (cada um corre igual no CPython: `python3 tests/22x_*.py` imprime `ok`; só o 225 e
o 227 usam `list(p)` para os pares, que no zenpy são listas).
- `./run_tests.sh --skip-missing` (a partir do checkout, em `/media/projectos`, com `ulimit -v 4000000`, `systemd-run
  --scope MemoryMax=4G`, `build-release` compilado com `ninja -j2`): **357 de 357**; com `--bytecode`: **357 de 357**
  (cada uma ~85 s).
- `build-asan` (`zen`) com `225`, `226`, `227`, `176`, `224`, `174`, `84`: `ok`, sem relatório.
- `build-stress` com `ZEN_GC_STRESS_EVERY=1`, os mesmos sete: `ok`.
- `tools/speed_gate.sh 013f6fd 0.2` (limite 0,2, não o 1,0 por omissão), vários passos acima; o final: pior +0,05%.
- `sizes.py` igual à base em todas as linhas (dict 261/261/709/2117, set 197/325, lista 165, literal 101, instância 101).

## Dúvidas e o que não fiz

- O limite de +0,2% foi respeitado, mas o `execute` tem um efeito de código gerado que faz saltar +2,8% em programas que
  não tocam no código mexido. Está medido e descrito acima; pode voltar com outras mudanças ao `execute`.
- O número de ficheiros do dump: 252 (`bench/py/*.py`, `tests/[0-9]*.py`, `cross_lang_bench/zen`, `microbench`, `sizes`);
  não incluí os de `tests/errors`.
- Durante duas medições outra sessão tinha um `ctest`/`cc1plus` (gcc) a correr; o speed gate conta instruções do
  utilizador, por isso a carga não conta. As corridas de tempo (0,70 s contra 0,35 s) foram feitas com a máquina
  carregada, mas alternadas.
- O `random.seed(a, version)` aceita 2 argumentos como o CPython; `Random(...)`, `choices`, `gauss` e outros não foram tocados.
- O `animator` e o `coco` não foram compilados nem corridos; as frases foram provadas com o `zen` do zenpy (o `7c6cfcd`
  no caso das que valem antes e depois).

## Revisão (Claude principal, 2026-12-12)

- **Corrigido:** `fn_globals_` não era reposto em `compile_unkept`/`compile_eval`. Um `Compiler` usado mais de uma vez (o REPL,
  um host) comparava nomes de um texto já libertado. Agora é reposto nos dois.
- **Corrigido:** com a tabela cheia (32 nomes) o ciclo voltava em silêncio ao valor errado. Passa a 64 nomes e, se não
  couberem, todos os ciclos do topo do ficheiro usam o próprio global (certo, só mais lento). Caso novo no `tests/226`.
- O `fn_written_globals_` que já existia não serve: só regista atribuições, não o `for` nem o `with` de uma função.
- Repetido com o código final: speed gate, pior +0,05 % (`tables`); `sizes.py` igual; bateria 357 de 357, também com
  `--bytecode`; testes 176 e 224 a 227 sem relatórios em ASAN e em stress com `EVERY=1`.

## Scripts reais, antes do merge (2026-12-12)

- `replay_scripts.py`, J50 contra `6b58714`: 1532 corridas do animator e 51 do coco, ficheiros e saída iguais.
- Ciclos em 24 scripts do animator: +2,1 % no total, com as mesmas instruções. Não é do zenpy (12,63 contra 12,68 G ciclos no
  código `zen::`): é o `stbi_zlib_compress` (compressão dos PNG), com o mesmo tamanho e as mesmas instruções, que mudou de
  endereço no binário e custa +9 %. Para medir o animator, separar sempre o `stbi` do `zen::`.
