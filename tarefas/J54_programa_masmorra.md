# J54: caça a bugs com mais um programa real: masmorra por turnos   (Sonnet, 2026-12-20)

**Porquê.** Os bugs do zenpy aparecem em programas a sério comparados com o CPython, não em testes repetidos.
Já há engine, física, interpretador, servidor, GUI, base de dados, textkit, folha de cálculo, etc. em `tests/manual/`
(vê-os para não repetir).

## O programa
`tests/manual/dungeon/`: jogo por turnos sem janela, determinístico, que escreve um relatório no stdout.
Geração de mapa (salas e corredores) com um RNG próprio que não passe de 64 bits, A* com `heapq`, entidades com
herança, combate, inventário, efeitos temporários, guardar/carregar com `json`, registo de eventos com f-strings.
Escrever **Python natural**, como quem não conhece o zen; só textos em inglês. Cada execução abaixo de 1 minuto.

## Método
Correr no CPython e no zen e comparar o stdout. O zen a usar é `build-release/bin/zen.45e63c1`
(com `timeout` e `ulimit -v`).

As diferenças já documentadas em `docs/zenpy_python_compat.md` não são bugs (ex.: tuplo devolvido aparece como lista,
módulos que não existem, `yield from`, `@property`): contorna e anota.

Para cada bug: reduzir a 2-10 linhas, confirmar, contornar no programa e continuar.

## Regras
- **Não compilar nada e não mudar `libzen/`** (há medições a decorrer na árvore, J53). Só criar ficheiros em
  `tests/manual/dungeon/` e escrever neste ficheiro.
- Sem commits, sem push, sem janelas.

## Entrega
Secção "Resultados" no fim deste ficheiro: cada bug com o caso mínimo, a saída CPython e a saída zen, ordenados por
gravidade (valor errado sem aviso primeiro), e marcado **simples** (correção local, Sonnet) ou **complexo**
(compilador/VM/GC, Opus).

## Resultados   (2026-12-20, `build-release/bin/zen.45e63c1`, CPython 3.12.3)

Programa em `tests/manual/dungeon/` (11 ficheiros, ~2100 linhas; `python3 main.py` e `zen main.py`). Com os contornos,
as 729 linhas de saída são iguais nos dois, também com `zen --strict`; corre em menos de 1 s. Nada compilado, `libzen/`
não foi mexida, sem commits.

Cada caso abaixo foi confirmado num ficheiro mínimo. «complexo» = compilador/VM/GC (Opus); «simples» = local (Sonnet).

Os n.º 1 a 3 (valor errado sem aviso) e o n.º 4 são bugs. Do n.º 6 em diante são sobretudo coisas do Python que
faltam: pela regra do projeto (uma correção não acrescenta funcionalidades; no mínimo erro claro e documentação),
implementá-las é decisão do utilizador.

### Valor errado sem aviso

**1. `+` com uma instância sem `__add__` devolve uma string. (simples)** Modo normal; em `--strict` é `TypeError`.

```python
class P:
    pass
total = 0
total += P()
print(total)        # CPython TypeError; zen 0<object>
print(None + P())   # CPython TypeError; zen None<object>
print([1, 2] + P()) # CPython TypeError; zen <object><object>

class Deck:
    def __iter__(self):
        yield "ace"
hand = ["joker"]
hand += Deck()
print(hand)         # CPython ['joker', 'ace']; zen <object><object>  (a lista perde-se)
```

A documentação só fala de «string + outra coisa»; aqui nenhum lado é string. Sítio: `libzen/src/vm_execute.inl`, ramo
`is_instance` do `OP_ADD` (~linha 826) e o caminho gémeo do `OP_ADDI`/`ADDK` (~linha 1388): converter só quando um
dos lados é string. O `hand += Deck()` ficaria `TypeError` (`+=` só aceita lista ou string, já documentado).

**2. O corpo da classe não vê os nomes anteriores da própria classe: lê o global. (complexo)**

```python
SIZE = 100
class Board:
    SIZE = 8
    CELLS = SIZE * SIZE
print(Board().CELLS)   # CPython 64; zen 10000
```

Sem o global dá `NameError: name 'SIZE' is not defined`. O mesmo num default de método (`def f(self, k=v)` com `v`
atributo de classe).

**3. Um ficheiro do utilizador com o nome de um módulo nativo é ignorado. (simples, mas é uma decisão)**

```python
# path.py
def join(a, b):
    return a + ":" + b
# main.py
from path import join
print(join("a", "b"))   # CPython a:b; zen a/b
```

Confirmado com `path`, `net`, `http`, `xml`, `struct`, `numpy`, `subprocess`, `random` (quando os nomes não coincidem
o erro é `module 'path' has no attribute 'X'`, que não diz que o ficheiro foi ignorado). Não está documentado.

### Erro onde o CPython corre

**4. `int` passado como valor a uma nativa. (simples)**

```python
print(list(map(int, ["1", "2"])))   # CPython [1, 2]; zen TypeError: 'int' expected 2 args but got 1
```

Igual em `sorted(x, key=int)`, `max(x, key=int)`, `min`, `xs.sort(key=int)`, `x, y = map(int, "3,4".split(","))`.
`f = int; f("7")` funciona. Causa: `builtin_base.cpp` ~3162 regista `{"int", nat_int, 2}`; devia ser `-1` com
`ZEN_NATIVE_MAX(2)` (o `nat_int` já trata 0 e 1 argumentos). `round`, `str`, `float`, `len`, etc. passam.

**5. Uma classe passada a uma nativa não é chamável. (complexo)**

```python
class P:
    def __init__(self, a):
        self.v = a
print([p.v for p in map(P, [1, 2])])   # CPython [1, 2]; zen TypeError: value is not callable
```

Igual em `sorted(x, key=P)` e `map(ValueError, msgs)`. `VM::call_fn_bound` (`vm.cpp` ~660-735) só trata nativas e
closures. Uma classe guardada numa variável e chamada pelo script funciona.

**6. Parâmetro só-por-nome com default depois de `*args`. (complexo: compilador e ligação de argumentos)**

```python
def f(*words, sep="-"):
    return sep.join(words)
print(f("a", "b"))   # CPython a-b; zen: Error: Only **kw may follow *args.
```

A documentação diz que só falta o parâmetro *obrigatório* depois de um com default.

**7. `dict | dict` e `dict |= dict`. (não mexer: já decidido)** Em 2026-12-05 ficou que é `TypeError`; só falta
documentar.

```python
a = {"x": 1}
print(a | {"y": 2})   # CPython {'x': 1, 'y': 2}; zen TypeError: unsupported operand type(s) for |: 'dict' and 'dict'
```

**8. `yield a, b` sem parênteses. (simples)**

```python
def g():
    yield 1, 2       # zen: Error: A tuple needs parentheses here: write 'yield (a, b)'.
```

A documentação só o diz para `t = 1, 2`.

**9. `File.readline` e `File.writelines` não existem. (simples)**

```python
with open("t.txt") as f:
    print(f.readline())   # zen: AttributeError: 'File' has no method 'readline'
```

**10. `json.JSONDecodeError` não existe. (simples)** Só rebenta quando há mesmo um erro de JSON.

```python
import json
try:
    json.loads("{bad")
except json.JSONDecodeError:   # zen: AttributeError: module 'json' has no attribute 'JSONDecodeError'
    print("decode error")
```

`except ValueError` funciona.

**11. `vars()` e `id()` não existem. (simples)** `NameError: name 'vars' is not defined`, só quando a linha corre.

**12. `map` com dois iteráveis. (simples)**

```python
print(list(map(lambda a, b: a + b, [1, 2], [3, 4])))   # zen: TypeError: map() takes at most 2 arguments (3 given)
```

`zenpy_base.md` diz aridade 2; `zenpy_python_compat.md` não fala disto.

**13. Vírgula final nas bases de uma classe. (simples)**

```python
class C(Base,):   # zen: "there is no multiple inheritance", com uma só base
    pass
```

### Menores

- `next(x for x in xs if x > 1)` não compila: `Expected ')' after argument to next()`. Com parênteses próprios é o
  erro documentado do gerador. (simples)
- `None.x = 1` é `AttributeError`, como no CPython, mas a mensagem é `cannot set field 'x' on this type`. (simples)
- `print(1) if c else None` como instrução não compila (`print` é palavra-chave). (simples, pouco provável)
- `zenpy_json.md` (Limitations) diz que `NaN`/`Infinity` saem como `null`; `json.dumps(float("inf"))` dá
  `ValueError` (o CPython escreve `Infinity`). (simples, documentação)

### Diferenças já documentadas em que o programa tropeçou (contornadas, anotadas com `# zen:` no código)

Tuplos impressos como listas (`rpartition`, posições), `next((gen), default)`, `[a, *b]`, decorador próprio num
método, `record` é palavra-chave, `json.dumps(separators=)`, `removeprefix`, `list.extend` de outro iterável, chave em
falta em `d[k]` dá `None`, funções aninhadas que se chamam uma à outra.

Documentado, mas sem aviso em tempo de execução e fácil de apanhar: `type(1) == int` e `type("a") is str` são
`False` (`type()` de um valor que não é instância devolve o nome como string).
