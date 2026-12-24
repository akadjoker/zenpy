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

## Segundo lote: `csv`, `datetime`, `logging`, `collections` (2026-12-24)

Só ficheiros novos: os quatro módulos em `libzen/stdlib/`, as páginas `docs/zenpy_<módulo>.md` e, em
`tests/manual/modapps/`, `app_sales.py`, `app_logs.py` e `edge_{csv,datetime,logging,collections}.py`. Sem builds.
Tudo visto só no `build-release/bin/zen.45e63c1`.

### Verificação

- `run.sh`: 17/17 SAME, também com `zen --strict`; 5 a 14 s conforme a carga.
- Comparação aleatória contra o `python3` 3.12.3 (entradas num JSON lido pelos dois; scripts no scratchpad):
  - `csv`: ~160 000 leituras e escritas com todos os dialetos; sem diferenças.
  - `datetime`: ~250 000 resultados (anos 1 a 9999, `timedelta` com floats, `strptime`/`fromisoformat` com texto
    estragado); só as duas diferenças do ano 0 descritas na página.
  - `collections`: 8 × 3000 operações em `Counter`, `OrderedDict`, `defaultdict`, `ChainMap`; sem diferenças.

### Tempos (melhor de 3; carga da máquina 12 a 30, valem como ordem de grandeza; zen / python3)

| Trabalho | zen / python3 |
|---|---|
| `csv.reader`: 20 000 linhas simples / com aspas | 1,7 / 3,8 (era 13 antes do atalho para aspas) |
| `csv.DictReader` 20 000 | 1,0 |
| `csv.writer`: simples / com aspas | 3,3 / 5,0 |
| `datetime`: construir / `+` e `-` / formatar / ler / chave de dict | 3,5 / 16 / 2,2 / 2,1 / 3,0 |
| `logging`: emitir 20 000 / chamadas desligadas | 0,4 / 2,0 |
| `Counter` (construir / `c[k] += 1`), `defaultdict`, `namedtuple`, `OrderedDict` como LRU | 1,6 / 2,0, 3,1, 3,0, 1,9 |

### Sondagem para o `collections`

| Pergunta | Resultado |
|---|---|
| `__getitem__`, `__setitem__`, `c[k] += 1` | funciona |
| `__contains__`, `__iter__` (também gerador), `__len__`, `__bool__` | funciona; `__len__` decide a verdade |
| `a, b = obj`, `f(*obj)`, `list`/`sorted`/`sum`/`max` sobre a instância | funciona com `__iter__` |
| `dict == instância` (chama o `__eq__` refletido) | funciona |
| `del obj[k]` | **não chama `__delitem__`** |
| `obj[1:2]` | **não chama `__getitem__`** (`not subscriptable`) |
| `class D(dict)` | `TypeError: superclass must be a class` |
| `\|`, `&`, `^`, `__iadd__` | sem `__or__`/`__and__`; `__iadd__` é erro de compilação |

Ficou tudo sobre uma classe com um dict dentro. Não entrou nada que precise do VM: `del c[k]`, `c |= d`, `c & d`,
`isinstance(c, dict)`, `dict(c)`, `json.dumps(c)`, chave de `namedtuple` igual à de um tuplo.

### Sem hora local

Não há forma de obter o fuso: `time` só tem `time/monotonic/perf_counter/sleep` e `os.getenv("TZ")` dá, quando muito,
um nome. `today()`, `now()` sem fuso, `fromtimestamp` sem fuso, `timestamp()` ingénuo e `%(asctime)s` lançam
`NotImplementedError`. A correção é um `time.localtime`/`utcoffset` em C++ (ler o `/etc/localtime` em zen só servia em
Unix; não foi feito).

### Erros do VM/compilador encontrados (casos mínimos)

F. **Grave: um `return` dentro de `__init__` faz o construtor devolver `None`** (também `return None`):

```python
class A:
    def __init__(self, v):
        if v:
            self.x = 1
            return
        self.x = 2
print(A(1), A(0))        # Python: dois objetos     zen: None <A object>
```

G. **Grave: uma instância com `__hash__`/`__eq__` não encontra chaves `str` nem lista**, só `int` (a página de
   compatibilidade diz que `hash(obj)` igual chega):

```python
class N:
    def __init__(self, v): self.v = v
    def __eq__(self, o): return self.v == (o.v if isinstance(o, N) else o)
    def __hash__(self): return hash(self.v)
print({2: "x"}.get(N(2)), {"s": 1}.get(N("s")), {N("s"): 1}.get("s"))   # Python: x 1 1   zen: x None None
```

H. **`dict(obj)` de um objeto iterável que não é dict lê as chaves como pares**: com `__iter__` a dar `"ab"`,
   `dict(obj)` é `{'a': 'b'}`, sem erro. `dict.update(obj)` e `**obj` recusam.

I. `del obj[k]` é `RuntimeError: del: cannot delete from this type` mesmo com `__delitem__`; `obj[1:2]` não chega ao
   `__getitem__`.

J. `class P(csv.excel):` é erro de compilação (`Expected ')' after parent class`): só um nome simples como base.

### Limites

- O `File` não tem `flush()` (nem no binário nem em `builtin_io.cpp`): o `FileHandler` abre e fecha por registo.
- Este binário não tem `File.readline` (o código atual tem); o `csv` usa só `read()`.
- Sem `reversed` por `__reversed__` (usa o `__iter__`), sem `__getattr__`, sem `NotImplemented`.
- `float("1_000")` é `ValueError`; a mensagem do `float()` escreve o valor sem as fugas do `repr`.
- Variáveis de classe com instâncias da própria classe (`date.min = date(1, 1, 1)`) só depois do `__init__` no corpo.

### Não verificado

- Nada corrido com o binário atual nem embebido; o erro A (lambda com comparação) e os F a J convém repeti-los lá.
- Memória com ficheiros CSV muito grandes (o `reader` lê o ficheiro inteiro) e GC sob pressão.
- `logging` e `datetime` com o animator como anfitrião (sem `sys`).
- A comparação aleatória não cobre o `logging` (só a app e o `edge_logging.py`) nem o `namedtuple`.
