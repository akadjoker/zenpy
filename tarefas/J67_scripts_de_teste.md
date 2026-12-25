# J67: programas inventados para testar a VM (25/12, 07:30 às 08:00)

Em `tests/manual/vm_stress/`: nove programas escritos à mão (`run.sh` compara-os com o python3) e `random_programs.py`, que escreve programas ao acaso
(ciclos, `try` com tudo, `with`, `match`, geradores, closures, operadores) e corre cada um no python3 e no zen.

    tests/manual/vm_stress/run.sh
    python3 tests/manual/vm_stress/random_programs.py --zen build-release/bin/zen --count 200 --seed 1

## Falhas encontradas e corrigidas
| O quê | Causa | Teste |
|---|---|---|
| **Memória corrompida** (`double free`): `return b, a` num gerador | a troca usava os registos 240 e seguintes sem os reservar, fora da pilha do gerador | 416 |
| `return a, b` num gerador dava só o `a`, sem erro | o fim do gerador lia um registo só | 416 |
| `case {'k': a, **b}` dava `KeyError` | apagava todos os registos entre as chaves, também o de uma variável que lá estivesse | 418 |
| Queda com pilhas pequenas (256 KB; geradores com 512 KB; classes dentro de classes com 1 MB) | só se media a pilha a partir de 64 níveis, ou de 8 funções | manual |
| `f(**{"a": 1}, a=2)` aceitava o nome repetido | o nome entrava no mapa sem verificar | 416 |
| `hasattr([], "__len__")` dava `False` | os nomes especiais dos tipos de base não eram conhecidos | 417 |
| `from x import *` dentro de um módulo trocava nomes de outros módulos, do programa ou internos (`max`, `pow`); relatado pelo Animator | os nomes iam para uma global partilhada; agora são do módulo (`"<ficheiro>:<nome>"`) e o código dele, já compilado, passa a lê-los aí (`repoint_globals`), sem custo por leitura | 419 |
| `eval("x")` num módulo não via as variáveis desse módulo | o `eval` só procurava nas globais partilhadas | 419 |

## Fica como está (erro claro, ou só muda o tipo do erro)
- Limite de registos em funções muito densas ("Too many registers"): cerca de 3 % dos programas ao acaso.
- Uma função definida num ramo que não correu, e chamada: `TypeError` em vez de `UnboundLocalError`. Uma função que não existe: os argumentos correm antes do `NameError`.
- `a, (b, *c) = x`; `if` ou `for` no corpo de uma classe; `__setattr__`; `__ne__`; mudar um método de uma classe já feita; `int.real`.
- `x == y` e `x < y` de uma classe dão sempre `bool`, mesmo que `__eq__` devolva outra coisa. `() == []` é verdade.
- `L.sort()` com um `__lt__` que muda a lista dá `RuntimeError` em mais casos do que no CPython.
- `def max(...)` ou `import *` no próprio programa (não num módulo) continua a trocar o `max` também para os módulos: os nomes do programa são as globais partilhadas.

## Relatado por outras sessões depois (25/12)
| Falha | Causa | Teste |
|---|---|---|
| `NameError` de um nome que o módulo tem, quando outro módulo só o menciona (Animator) | a lista de nomes de um módulo aceitava uma global sem valor | 419 |
| `for i in range(3) if c else ():` recusado (cocoshape) | o caminho rápido do `for` não olhava para o que vem depois do `range(...)` | 420 |
| `def f(p, i=i)` num ciclo: todas as funções ficavam com o último valor, se o corpo do ciclo criasse outro nome a seguir (Animator); também métodos e parâmetros só por nome | a variável escondida do valor só se fechava no fim do ciclo | 421 |
| Uma variável do programa com o nome de um módulo passava a ser o módulo (Animator) | o módulo importado guardava-se numa global com o nome dele; agora é `\x01@<nome>` (`find_module`) | 422 |
| `a, b = t or f()` (também `t if c else f()` e `and`) dava valores errados sem erro quando o valor não vinha da chamada (Animator) | os vários resultados pediam-se à última chamada da linha, mesmo havendo um salto que passa por cima dela | 423 |
