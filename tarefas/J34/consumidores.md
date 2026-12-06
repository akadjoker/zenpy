# O que o prisma3d e o Kinetix2D vão encontrar quando subirem o zenpy

Base de comparação: Kinetix2D em `629b7f9` (2026-11-28, 235 commits atrás), prisma3d em `55d85e7` (2026-12-02, 174 atrás).
Cada linha: o que mudou, desde que commit, o exemplo, e a correcção de uma linha que o script precisa.
**P** = vale para os dois (mudou depois de `55d85e7`); **K** = só o Kinetix2D (mudou entre `629b7f9` e `55d85e7`).
Os exemplos marcados com ✔ foram corridos nos dois binários (o antigo é o `55d85e7`, ligado ao `libzen.a` que o
prisma3d já tem compilado) e no CPython.

## 1. Código que corria e agora dá erro ou outro valor

| # | Quem | Antes | Agora | Correcção num script |
|---|---|---|---|---|
| 1 | P | ✔ um nome que não existe valia `None` (`x = nome_que_nao_existe`) (J31, bug 13) | `NameError: name '...' is not defined` | definir o nome; para um nome que o motor pode ou não injectar: `try: X` / `except NameError: X = None` |
| 2 | P | ✔ `"a" - 1` dava `-1.0`, `[1] / 2` dava `0.0`, `"a" \| "b"` dava `0`, `1 < "a"` dava `False` (J28 44/52/53, J23 20, J30 118) | `TypeError` como no CPython | converter o operando (`int(x)`, `str(x)`); um `None` que se somava como 0: inicializar a `0` |
| 3 | P | ✔ `int(None)` dava `0`, `float(None)` `0.0`, `chr(-1)` lixo, `0 ** -1` `inf` (J33 46) | `TypeError` / `ValueError` / `ZeroDivisionError` | validar antes; `int(x or 0)` |
| 4 | P | ✔ `sorted(x, rev=True)`, `max(a, b, foo=1)`: o argumento por nome desconhecido era ignorado (J33 65) | `TypeError: ... got an unexpected keyword argument 'rev'` | escrever o nome certo (`reverse=`) ou tirar o argumento |
| 5 | P | argumentos por nome numa função **nativa do motor** (`engine.f(x, scale=2)`) eram ignorados em silêncio | ligados à posição se o nativo declara os nomes dos parâmetros, senão `TypeError` que nomeia o argumento | passar por posição, ou registar o nativo com os nomes; um nativo que lê `vm->kwargs()` continua a receber o mapa |
| 6 | P | ✔ `xs.index(v)` não existia em `55d85e7` (`AttributeError`); antes de J28 43 dava `-1` | `ValueError` | `xs.index_of(v)` devolve `-1` (existe na VM); ou `if v in xs` antes |
| 7 | P | `del d[chave_que_nao_existe]` não dava erro (J28 42) | `KeyError` | `d.pop(chave, None)` |
| 8 | P | acrescentar chaves a um dict/set enquanto se itera nunca acabava (J23 21) | `RuntimeError` | iterar sobre `list(d)` |
| 9 | P | ✔ `if obj:` com `__len__` a devolver 0 era verdadeiro; `__bool__` ignorado (J33 31) | falso como no CPython | `if obj is not None:` onde se queria "existe" |
| 10 | P | ✔ `Eq(1) in lista`, `lista.index/count` e `lista == lista` com um `__eq__` do utilizador comparavam por identidade; como chave de dict ou set também (J33 32, J34) | usam o `__eq__` (e `__hash__` nas chaves) | nada, é o CPython; só se o script contava com a identidade (`is`) |
| 11 | P | ✔ `repr`/`str` de uma instância ignoravam o `__repr__` (`[<Rep object>]`); uma f-string com `__str__` do utilizador podia mudar as outras (J30 107, 109) | `__repr__` e `__str__` são usados em `print`, `str`, `f"{x}"`, `[x]` | nada |
| 12 | P | ✔ `xs += [y]` fazia uma lista nova: quem partilhava a lista não via a mudança (J28 27) | muda a lista no sítio, como no CPython (`b = a; a += [1]` muda `b`) | `xs = xs + [y]` se se quer uma cópia |
| 13 | P | ✔ funções criadas num ciclo (`lambda: i`) apanhavam o valor de `i` na altura da definição (J33 9) | ligação tardia, como no CPython: todas vêem o último `i` | `lambda i=i: i` |
| 14 | P | a variável de um `for` desaparecia depois do ciclo; `for a, b in ...` também (J31 123, J33) | vive depois do ciclo como no CPython | nada; cuidado com um nome que se reutilizava a seguir |
| 15 | P | `x = lista.append(v)` guardava um valor (J30 111) | `None` | não usar o resultado de `append` |
| 16 | P | um campo criado numa instância (`self.x = 1` fora de `__init__`, `setattr`) aparecia em todas as instâncias da classe (J30 104/105) | só nessa instância | declarar o campo na classe se se queria partilhado |
| 17 | P | `=` onde se pede um valor (`if x = 5:`), duas instruções na mesma linha sem `;`, parâmetros repetidos, byte NUL no ficheiro (J29, J31) | erro de compilação claro (CRLF passa a compilar) | corrigir a fonte; `zen --check` encontra-os |
| 18 | P | `a, b = c = 1, 2` e cadeias com tuplo: ordem e valor (J33 28/101) | `a, b = c = 1, 2` pede parênteses; `x = d[x] = 1` avalia o valor, depois os alvos da esquerda para a direita | `(a, b) = (c) = (1, 2)` ou duas linhas |
| 19 | P | `super().__init__(...)` numa classe com base nativa não corria o construtor nativo (J33 78) | corre-o | tirar a inicialização duplicada que o script fazia à mão |
| 20 | P | um erro dentro de `str.format` ou de `sort(key=)` saltava o `try/except` (J30 114) | apanha-se | nada |
| 21 | P | ✔ `"%s" % (1, 2)` dava `1`; `~None`, `None << 1`, `a[:len(a) / 2]` davam um valor; um erro de `math.f()` aparecia uma chamada nativa depois (J34) | `TypeError` na instrução; o erro de `math` na própria chamada | `a[:len(a) // 2]`, passar a `%` os valores certos |
| 22 | P | `assert x` sem mensagem, `d.pop(k)`, `set.remove(x)` e erros de `json` não eram apanhados por `except AssertionError` / `KeyError` / `ValueError` (J34) | apanham-se com a classe do CPython; `e.args[0]` é a chave | nada |
| 23 | K | um módulo `.py` importado partilhava as globais com quem o importa; agora cada módulo tem as suas (J17, `665369f`) | uma função do módulo não vê as globais do importador | passar por parâmetro, ou `import m; m.x = v` (vale como no Python, J17 3) |
| 24 | K | `open`, `io.*`, `os.*` que falham levantavam `RuntimeError` | `FileNotFoundError` / `OSError` (J17 5) | `except OSError as e:` |
| 25 | K | uma função aninhada que lê uma variável que a de fora só declara **depois** da `def` lia um global (J17 4) | erro de compilação claro | declarar a variável antes da `def` |
| 26 | K | um argumento por nome podia ir para o parâmetro de outra classe com o mesmo nome de método (J17 1, bug 8) | liga ao parâmetro certo | rever chamadas que "funcionavam" por acaso |
| 27 | K | `modulo.nome_que_nao_existe` valia `None` | `AttributeError` com o módulo e o nome (`61d1f3f`) | `getattr(modulo, "nome", None)` não funciona em módulos ainda (bug 48): usar `try/except AttributeError` |
| 28 | K | `a, b = f()` com um número errado de valores | `ValueError: too many values to unpack (expected 2)` / `TypeError` (`17f5567`, `befdac4`) | devolver o número certo |
| 29 | K | mensagens de erro dos `except ... as e` e dos erros não apanhados | com as palavras do CPython 3.12 (`667a642`) | quem comparava o texto de `str(e)` actualiza |
| 30 | K | `(x, y)` como chave de dict/set e `x in lista` comparavam por identidade (`bcefadb`, `662deeb`) | por valor | quem usava chaves de texto `f"{x},{y}"` como contorno continua a funcionar |
| 31 | P K | ✔ chamar uma função com argumentos a mais ou a menos dava `RuntimeError` (J34) | `TypeError` como no CPython | trocar `except RuntimeError` por `except TypeError` onde se apanhava uma chamada mal feita |
| 32 | P K | ✔ `struct.pack("<I", -1)`, `"<B"` com 256, `"<h"` com 40000 guardavam os bits de baixo em silêncio; `Q` perdia o bit mais alto (J34) | `struct.error`-equivalente: `ValueError: struct.pack: value does not fit the format 'I'` | mascarar antes: `x & 0xFFFFFFFF`; no prisma3d-games só `pack` de valores já no intervalo |
| 33 | P K | ✔ `t = x, y`, `a.p = x, y` e `a[i] = x, y` compilavam e davam `too many values to unpack` ao correr (J34, bug 103) | erro de compilação `A tuple needs parentheses here` | `t = (x, y)` |
| 34 | P K | ✔ ler num ficheiro aberto com `"w"` ou escrever num aberto com `"r"` funcionava ou dava lixo (J34, bug 66) | `OSError: File.read: file not open for reading` | abrir com `"r+"` / `"w+"` se se quer ler e escrever |
| 35 | P K | ✔ escrever num campo de uma struct nativa do motor com o tipo errado (`c.r = 127.5`, `p.x = None`, `p.b = "sim"`) guardava lixo ou um `bool` inválido (J34, bug 68) | `TypeError: field 'r' of native struct 'Color' cannot take a float` | `c.r = int(127.5)`; os inteiros fora do intervalo continuam a dar a volta como em C |
| 36 | P K | ✔ `json.dumps([100.0])` dava `[1e+02]` (J34, bug 79); `json.dumps` com chaves bool/None dava erro ou lixo | `[100.0]`; chaves `true`/`null`; outras chaves dão `TypeError` | quem comparava o texto do JSON gerado; ler com `json.loads` não muda |
| 37 | P K | ✔ `range(n / 2)`, `range(2.9)`, `range("3")` e `for i in range(n / 2)` aceitavam o float (ou um texto, que valia 0) em silêncio; `lista.pop(1.5)` tirava o último (J34, bug 75) | `TypeError: 'float' object cannot be interpreted as an integer` | `range(n // 2)`, `range(int(n / 2))`; nos dois corpora nenhum script o faz (as 21 linhas que o `grep` acha são `np.arange` de ferramentas CPython) |
| 38 | P K | ✔ `2.5 \| 1`, `7.9 ^ 1`, `x & None` davam um valor; `int(nan)`, `int(inf)` e `int(1e300)` davam `-9223372036854775808` (J34, bugs 73 e 74) | `TypeError`; `ValueError` (`nan`); `OverflowError` (`inf`, ou fora dos 64 bits) | `int(x) \| 1`; testar `x != x` antes de converter um float que pode ser `nan` |
| 39 | P K | `lista.remove(i)` removia **o índice** `i` e devolvia o elemento (J35, bug 127) | remove o primeiro elemento igual a `x` (com o `__eq__` do utilizador), devolve `None`, `ValueError: list.remove(x): x not in list` | a forma por índice é `del a[i]` ou `a.pop(i)`; os quatro sítios do prisma3d-games (`prisma-final`): `hero.py` 971 `targets.remove(best)` → `del targets[best]`; `arena.py` 57 e 73 `self.enemies.remove(i)` / `self.weapons.remove(i)` → `del self.enemies[i]` / `del self.weapons[i]`; `props.py` 230 `item.windows.remove(len(item.windows) - 1)` → `item.windows.pop()` |
| 40 | P K | o texto de um erro que ninguém apanha era `[zen runtime error] mensagem` sem a classe (J35) | `[zen runtime error] AttributeError: mensagem`, como as exceções levantadas | quem lê esse texto num host (o animator, o runner) e o compara por inteiro; a classe vem agora antes da mensagem |
| 41 | P K | `lista.insert(i, x)` com `i` fora de `[0, len]` dava `IndexError: insert() index out of bounds` (J35, achado da bateria) | corta como o CPython: um índice negativo conta desde o fim e depois fica em `[0, len]`; muito acima de `len` acrescenta, muito abaixo insere à cabeça | quem apanhava esse `IndexError` para saber se o índice era válido (não há nenhum conhecido); `tests/167` |
| 42 | K | `del a.b[k]`, `del a[i][j]`, `del d["k"][0]` não compilavam (`Expected '[' after 'del' target`); só `del nome[k]` funcionava (J35) | compilam: o alvo é tudo até ao último `[` | nenhum; só aceita mais programas |
| 43 | P K | `s \|= t`, `s &= t`, `s -= t`, `s ^= t` com `s` um set criavam um set novo e ligavam o nome a ele; outro nome para o mesmo set não via a mudança (J35) | mudam o set no sítio, como o CPython (`b = a; b \|= {9}` muda `a`); com inteiros nada muda | funções que recebem um set e fazem `dst \|= src` passam a mudar o do chamador; quem queria uma cópia escreve `dst = dst \| src`. Bytecode 2.23 (`OP_SUB_AUG`, `OP_BAND_AUG`, `OP_BOR_AUG`, `OP_BXOR_AUG`): os `.zbc` antigos carregam, os novos não numa VM antiga |
| 44 | P K | `x.f()` com `x` um `None`/`int`/... sem método `f` dava `RuntimeError: cannot invoke method 'f' on this type`; `f(a=1)` com `f` por definir dava `RuntimeError: keyword arguments need a function...`; `sorted()` e outros nativos com a contagem de argumentos errada davam `RuntimeError` (J35) | `AttributeError: 'NoneType' object has no attribute 'f'`; `NameError`; `TypeError` (e `TypeError: 'int' object is not callable` com argumentos por nome) | `except RuntimeError` à volta destas chamadas passa a `except (AttributeError, TypeError, NameError)` |
| 45 | K | o erro de contagem de argumentos de uma função do utilizador mostrava primeiro `File "x.py", line 0, in f` (a função chamada) e a linha 0; um `NameError` de um nome por definir e o `TypeError` de `for i in 5:` davam a linha do comando anterior (J35) | o erro é do chamador: o primeiro quadro é a linha da chamada; o `NameError` e o `for` dão a sua linha | quem lê a linha do erro nos logs |
| 46 | P K | `abs(x, 0)`, `set(a, 0)`, `round(x, 1, 0)`, `reversed(a, 0)`, `dict(a, 0)`, `list(a, 0)`, `sorted(a, 0)` ignoravam os argumentos a mais; `lista.append(a, b)` acrescentava os dois; `math.sin()` dava `RuntimeError` (J35) | `TypeError: abs() takes at most 1 argument (2 given)`; `append` leva exactamente um (`push(a, b)` continua a aceitar vários); `math.sin()` é `TypeError` | quem chamava `append(a, b)` para acrescentar dois: passa a `push(a, b)` ou `extend`. Só as funções da tabela `base` (`ZEN_NATIVE_MAX`); os métodos de `str`/`list`/`dict` e os módulos continuam a ignorar argumentos a mais |
| 47 | K | um erro dentro de `{...}` de uma f-string dava a linha 1 (J35) | a linha da f-string | quem lê a linha do erro nos logs |

## 2. Decisões que ficam como estão (o CPython faz outra coisa)

- Tuplos são listas: `(1, 2) == [1, 2]`, `type((1, 2))` é `list`, `hash([1, 2])` dá valor em vez de `TypeError`.
- Inteiros de 64 bits; strings são bytes (`len("é") == 2`).
- Um objecto com `__eq__` e sem `__hash__` é aceite como chave de dict (o CPython dá `TypeError: unhashable`).
- `e` de `except ... as e` continua a valer depois do bloco (bug 22).

## 3. Para quem embebe a VM (o motor, o runner, o editor)

- `ZenCallbacks` ganhou `resolve_path` (zero-inicializar a struct); `VM::set_strict`, `set_sandbox`, `add_module_source`,
  `forget_script_modules`, `release_function` são novos e opcionais.
- `VM::kwargs()` passa a marcar que o nativo leu os argumentos por nome: um nativo que não o chama e recebe
  argumentos por nome devolve `TypeError` (ponto 5 acima).
- Os destrutores nativos recebem a VM verdadeira durante a limpeza do GC (J23 15); `file_dtor` recebia `nullptr`.
- `ClassBuilder::end(bool bind_global = true)`: compatível na fonte. `NativeReg` ganhou o campo `flags`
  (`ZEN_NATIVE_GC_SAFE`): com inicialização por agregado dá `-Wmissing-field-initializers`, nada mais.
- Bytecode 2.22 (era 2.12 em `629b7f9`): os `.zbc` antigos continuam a carregar (a leitura depende do menor); os
  novos não carregam numa VM antiga. Reexportar os `.zbc` com o `zen` novo ao mesmo tempo que a biblioteca.
- GC: o limiar mínimo passou a 4 MB (J30, decisão do utilizador); o pico de memória de um jogo muda.
- Nomes novos no espaço global: `hash`, `next`, `iter`, `dir`, `delattr`. ✔ Um `def hash(...)` do script ganha ao
  builtin.

## 4. Coisas que passam a funcionar (não partem nada)

`hash()`, vírgula final em chamadas e `def`, `a[x, y]`, `%(nome)s`, fórmulas compridas, `super().__init__` com base
nativa, campos de classe com qualquer expressão, `os.path`, `json.loads/dumps`, `with`, `try/except/else/finally`,
`:=`, `a, *resto = seq`, `**kw`, f-strings com formato, strings adjacentes `"a" "b"`, módulos em memória.

## 5. Os 201 scripts do prisma3d-games com o `zen` novo e com o de `55d85e7`

Os scripts correm sem o motor, só no nível do módulo (definições, constantes, importações). O binário antigo é o `cli/main.cpp`
de `55d85e7` ligado ao `libzen.a` que o prisma3d já tem compilado (`build/external/zenpy`), no estado em que os jogos
o usam hoje. Cada script correu da sua pasta (cópia só dos `.py`, em `$CLAUDE_JOB_DIR/tmp/corpus`), com 1 GB e 10 s.

- **Passagem 1 (sem nada do motor):** 26 de 201 correm até ao fim nos dois. Os outros 175 param na primeira classe que herda de
  uma classe do motor (`class X(Node3D)`): o antigo com `superclass must be a class` (o nome valia `None`), o novo com
  `NameError: name 'Node3D' is not defined`. Nenhum script que corria passou a falhar.
- **Passagem 2 (com um stub por cada nome do motor que o novo reporta, até 8 por script):** 123 dos 175 correm o módulo inteiro
  nos dois binários **com a mesma saída** (0 diferenças); 50 param nos dois por faltar um módulo irmão (`dados`, `track_data`,
  `bike_data`, `surface`, `luz`... não estão na pasta `assets/scripts`); 2 por uma constante do motor
  (`RAGDOLL_BONE_RIGHT_FORE_ARM`). **Scripts que falham no novo e não falhavam em `55d85e7`: nenhum.**
- O que este teste não vê: o que acontece dentro dos métodos que o motor chama por frame. Para isso a lista da secção 1 é a
  referência: os pontos 1 (nome por definir), 2/3 (tipos), 5 (argumentos por nome em nativos do motor), 9 (`__len__`) e 13
  (fechos em ciclos) são os que um jogo pode atingir sem que nenhum teste fora do motor os apanhe. Um `grep` útil antes de
  subir: `zen --check` em todos os scripts, e procurar `lambda:` dentro de ciclos `for`, chamadas de funções do motor com
  `nome=valor`, e leituras de nomes que só o motor define dentro de `try`.

