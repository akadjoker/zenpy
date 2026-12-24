# J60: registo dos módulos escritos em zen (2026-12-24)

Entraram: `string`, `operator`, `functools`, `itertools`, `bisect`, `copy`, `textwrap`, `statistics`, em `libzen/stdlib/`,
com uma página `docs/zenpy_<módulo>.md` cada (o que fica de fora está lá, em "Not implemented"). Falta embebê-los no
binário (outra tarefa). Nada de C++, nada compilado.

Binário usado: `build-release/bin/zen.45e63c1`. Os erros da linguagem abaixo foram vistos só nesse binário; convém
repeti-los no atual.

## Verificação

- `tests/manual/modapps/run.sh`: 3 apps e 8 scripts de casos de fronteira, `python3` (biblioteca real) contra zen (estes
  módulos). Todos SAME, também com `zen --strict`. Cerca de 4 s.
- Comparação aleatória sob o `python3` (o meu módulo carregado ao lado do verdadeiro, com os `isInt`, `isArray`...
  simulados), com scripts no scratchpad, não no repositório:
  - `textwrap.wrap/shorten/dedent/indent`, `bisect`, `string.Template/capwords`, `itertools` (combinatória, `islice`,
    `groupby`, `zip_longest`, `batched`, `product`): sem diferenças (fora as listas em vez de tuplos);
  - `statistics`: 100 000 amostras; só diferem resultados inteiros para lá de 2**63 (o Python dá um int grande, aqui
    sai float). Antes disto a comparação apanhou erros de 1 ulp em `mean` e `pstdev` (empates), corrigidos.

## Tempos (melhor de 3, `zen.45e63c1` contra `python3` 3.12.3; máquina com carga ~38, valem como ordem de grandeza)

| Trabalho | zen / python3 |
|---|---|
| `bisect_left`, 100 000 chamadas | 1,8 |
| `insort`, 20 000 | 1,5 |
| `itemgetter`, 300 000 chamadas / como `key` de `sorted` | 1,1 / 1,9 |
| `partial`, 300 000 | 2,6 |
| `lru_cache`: acerto / falha com expulsão / `cache` com 2 argumentos | 3,1 / 2,7 / 2,0 |
| `deepcopy`: lista plana de 100 000 ints / 2000 dicts com listas | 0,15 / 2,6 |

O `python3` tem `bisect`, `itemgetter`, `partial` e `lru_cache` em C. No `lru_cache` o custo está na chamada com
`*args, **kw` e no `del` + inserção de cada acerto.

## Decisões

- `deepcopy` e listas: o zen usa o **valor** de uma lista como chave de dict e não há `id()`. Para ter memo por
  identidade em O(1), cada lista de origem leva uma marca no fim enquanto a cópia corre; é retirada no fim, em erro, e
  à volta de cada `__deepcopy__` do utilizador. Custo: (objetos com hook) x (listas já vistas).
- `copy`/`deepcopy` de instâncias: classe com `__init__` e sem `__copy__`/`__deepcopy__` dá `TypeError` (ver limite 1).
- `chain` é uma classe (para existir `chain.from_iterable`); `__iter__` devolve o gerador, por isso o `for` não paga um
  nível a mais.
- `wraps` e `total_ordering` ficaram de fora: fazer de conta dava um `__name__` errado em silêncio.
- `lru_cache` segue o CPython na chave de um só argumento: `f(1)` e `f(1.0)` são entradas diferentes.

## Erros e limites da linguagem encontrados

### Erros (a corrigir no VM/compilador)

A. **Grave: uma `lambda` com comparação estraga a função seguinte.**

```python
f = lambda v: v < 2
def g():
    n = 0
    while True:
        n += 1          # TypeError: '<' not supported between instances of 'NoneType' and 'int'
        return n
print(g())
```

   Também com `>` e com um gerador. Sem a lambda, ou com `def f(v): return v < 2`, funciona. Também falha com
   `n = n + 1`. Não falha se `g` estiver noutro ficheiro ou for um método. Os módulos daqui não têm lambdas.

B. **Argumentos por nome de uma função decorada são postos por posição** pela assinatura de antes do decorador:

```python
def deco(f):
    def w(*a, **k): print(list(a), k)
    return w
@deco
def f(a, b=7): pass
f(a=1)          # Python: [] {'a': 1}     zen: [1] {}
f(1, b=2)       # Python: [1] {'b': 2}    zen: [1, 2] {}
```

C. **Uma classe do utilizador como `key=` não se chama** (a página de compatibilidade diz que sim):

```python
class K:
    def __init__(self, o): self.o = o
    def __lt__(self, b): return self.o < b.o
print(sorted([2, 1], key=K))        # TypeError: value is not callable
```

   `def w(x): return K(x)` com `key=w` funciona; o `cmp_to_key` faz assim.

D. **`map()` e `filter()` leem a entrada toda** antes do primeiro item (como `zip`/`enumerate` usados como valor, que
   está documentado; `map`/`filter` não está):

```python
def count():
    n = 0
    while n >= 0:
        yield n
        n += 1
for x in map(str, count()):     # MemoryError
    break
```

E. `StopIteration` que sai de dentro de um gerador não vira `RuntimeError` (PEP 479).

### Limites (deixaram coisas de fora)

1. Não há forma de criar uma instância sem correr o `__init__` (`object.__new__`): `copy` de instâncias sem hook.
2. Uma função não guarda atributos (`f.x = 1`: `cannot set field 'x' on this type`) e uma instância não é chamável:
   sem `cache_info`, `cache_clear`, `partial.func`, `wraps`.
3. Não há `id()` nem dict por identidade para listas: a marca no `deepcopy`.
4. Os métodos dos tipos embutidos não se leem como valor (`getattr("a", "upper")`): `methodcaller` só em instâncias e
   módulos.
5. `dict` e `set` são chaves por identidade: o `lru_cache` recusa-os à mão. Uma lista como argumento é aceite (tuplo).
6. `type()` de um typed array é `"buffer"`, sem fatia e sem forma de saber qual é: `copy` não os copia.

## Não verificado

- Nada foi embebido nem corrido com o binário atual.
- `textwrap.indent` com separadores de linha raros (`\x0b`, `\x0c`, `\x1c`, `\u2028`) no zen.
- `statistics` no zen com `1e200`, e com `nan` fora de `stdev` (`mean`/`variance` com `inf` dão `inf`, como o CPython).
- Os módulos importados dentro de outros módulos, e com o animator como anfitrião.
- Memória e GC com entradas muito grandes (`tee` com ramos muito afastados, `permutations` longas).
