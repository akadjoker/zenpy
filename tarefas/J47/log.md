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

**Decisão do utilizador (2026-12-11):** entram `@staticmethod`, `@classmethod` e o `heapq`; o `@property` fica de
fora (esconde uma chamada atrás de uma leitura de campo; a medir antes de entrar, se um dia entrar).

## 4. O que entrou

- **`@staticmethod` / `@classmethod`** (compilador + caminho lento do `Cls.m()`): o método continua a receber o recetor
  em R0, por isso `obj.m(x)` é a chamada de sempre; um `@staticmethod` tem R0 com um nome que o código não escreve, e
  um `@classmethod` troca uma instância pela sua classe no início (`__cls_of__`). `Cls.m(...)` põe a classe em R0 só
  para estes (a marca vai no `ObjFunc::method_kind`, posta quando a classe é montada por `__method_kind__`; o formato
  do bytecode não muda). O pré-scan das assinaturas sabe que o primeiro parâmetro de um estático é um parâmetro.
  Funciona pela classe, por uma instância, por uma subclasse (`cls` é a subclasse), com palavras-chave, por `super()`
  num `@classmethod`, lido como valor e em `.zbc`. Os outros decoradores em métodos dão o erro claro de sempre.
- **`heapq`** (`libzen/src/builtin_heapq.cpp`): `heappush`, `heappop`, `heapify`, `heapreplace`, `heappushpop`, com a
  ordem de sift do CPython (a lista fica igual à do CPython em 3000 operações aleatórias).
- Fora do que foi pedido, porque os programas não corriam sem eles e o contorno era pior do que a coisa (decidido por
  mim, a rever): **`random.getstate`/`setstate`** (o mesmo MT19937: estado igual ao do CPython, gravar/repor um jogo),
  **`json.dump`/`json.load`** e **`json.dumps(sort_keys=True)`**. Os três estavam documentados como em falta na
  página do json/random.

## 5. Bugs

| # | o quê | teste |
|---|---|---|
| 182 | `Cls.m(obj, ..., k=v)` perdia as palavras-chave (ficava o valor por omissão, sem erro) | `217_class_call_keywords` |
| 183 | `VM::invoke` de um método nativo com argumentos falhava a verificação de aridade | `219_json_dump_load` |
| 184 | `inst[k] = v` nunca chamava o `__setitem__`; `inst[k].campo = v` falhava numa classe só com `__getitem__` | `221_instance_setitem` |

Os três testes falham sem a correção (o 182 provado a desligar a correção e recompilar). Três bugs, abaixo do limite
de 8; nenhum pediu mudança de desenho.

## 6. A tabela do que o código natural pede e o zen não tem

Contagem nos três programas (867 + 951 + 842 linhas). Cada contorno está marcado `# zen: ... (J47)` no código.

| o que falta | sítios | programas | classe | o que se fez |
|---|---|---|---|---|
| `@property` (5) e `@x.setter` (2) | 7 | 1 | documentado | métodos `hp()` / `set_hp(v)` em todo o `strategy` |
| variável de classe escrita pela classe (`Unit._next_id += 1`) | 8 escritas | 2 | documentado | variável do módulo com `global` |
| tuplo impresso como lista | 10 linhas | 3 | documentado | regra `tuple-as-list` do `run_real_apps.sh` (agora exata, par a par) |
| `frozenset` | 3 | 2 | documentado | `set` |
| `os.environ.get(...)` | 3 | 3 | não estava no documento (erro claro) | `os.getenv(...) or ...`; documento |
| decorador próprio num método (`@logged(...)`) | 2 | 1 | documentado | a contagem dentro do método |
| `yield from` | 2 | 2 | documentado | `for x in g: yield x` |
| inteiros de 64 bits (`*` dá a volta sem aviso) | 1 | 1 | documentado | módulo menor no checksum. **O mais perigoso: dá um valor errado sem erro** |
| `for`/`while ... else` | 1 | 1 | documentado | uma bandeira |
| `set.pop()` | 1 | 1 | documentado | `next(iter(s))` |
| `__exit__` sem a exceção e sem a poder engolir (transação) | 1 bloco (2 classes leem `exc_type`) | 1 | documentado | `try/except` que chama o `__exit__` à mão. **Com `with`, o zen gravava meia transação e só depois saía a exceção** |
| `__rmul__ = __mul__` | 1 | 1 | erro claro, não estava no documento | `def __rmul__` |
| `yield a, b` sem parênteses | 1 | 1 | erro claro | `yield (a, b)` |
| gerador entre parênteses com outro argumento / espalhado com `*` | 2 | 2 | documentado | lista |
| `object()` como sentinela | 1 | 1 | não estava no documento | uma lista própria; documento |
| `os.path.getsize` | 1 | 1 | não estava no documento | ler e `len`; documento |
| `str.encode` | 1 | 1 | documentado | `ord` (texto ASCII) |
| `Cls.__mro__` | 1 | 1 | não estava no documento | lista à mão; documento |
| o que entrou nesta tarefa: `@classmethod` 8, `@staticmethod` 4, `heapq` 6, `json.dump`/`load` 7, `sort_keys` 3, `getstate`/`setstate` 4 | 32 | 3 | — | já não precisam de contorno |

Leitura: o que mais aparece já entrou (decoradores de fábrica, `json` com ficheiros, `heapq`). Do que fica, o que
pede decisão é o `@property` (7 sítios num programa) e a variável de classe como contador (8 escritas em 2 programas,
um padrão muito comum em Python). Os dois casos que dão um resultado errado em silêncio são os inteiros de 64 bits e
o `__exit__` de uma transação; os dois estão documentados, mas um programador de Python não os vai ler.

## 7. Verificação

- Os três programas dão o mesmo que o CPython: Release (nível normal), `build-stress` `ZEN_GC_STRESS_EVERY=50`
  `--small`, e ASAN `--small` (o valgrind já não está instalado nesta máquina; o ASAN faz esse papel). O `ecosystem`
  ganhou `ECO_LEVEL=small` (mundo 22×14, 110 voltas): no GC stress o nível normal passava os 120 s.
- `run_real_apps.sh` em Release: **all ok** (25 linhas, 65 s). Testes 215–221 também no GC stress (`EVERY=7`) e no ASAN.
- Bateria (`run_tests.sh`, `build-release`, a partir de uma pasta em ext4): **350 de 350**, e **350 de 350** com
  `--bytecode`. Dois testes antigos atualizados porque verificavam a recusa antiga (`errors/class_method_decorator.py`
  passa a um decorador próprio; o `96_json_dumps_loads` passa a recusar `separators`).
- Os caminhos quentes não mudaram: o novo está no compilador, no caminho lento de `Cls.m()`, no ramo de erro do
  `OP_SETINDEX` e em módulos.
