# T24: o zenpy aceita o Python normal dos plugins

Ramo `python-normal`, a partir do `origin/main` (629b7f9). Sem PR. Nada de testes novos; mexi em testes que já existiam (ver "Testes existentes").

## As 67 construções

Repetidas com o `bin/zen` do `origin/main` (clang): **passavam 54, falhavam 13**. Com o ramo: **65 de 67**.
Falhavam: `import a, b`, `random.Random`, `random` módulo, `math.random`, `copysign`, `**kw`, chamar com `**dict`, `a, *b`, `f"{x:.2f}"`, `try/except`, `raise`, `@dataclass`, `:=`.

Duas continuam a falhar, de propósito:
- `math.random`: é uma extensão do Zen que os scripts antigos usam (docs/zenpy_math.md). No Python dá erro e o teste exige o mesmo `stdout` e código 0, por isso nunca pode passar. Mantida.
- `@dataclass`: o enunciado diz que não é preciso. Dá `ModuleNotFoundError: No module named 'dataclasses'`.

Saída lado a lado (zen do `origin/main`, zen do ramo, `python3`):

| construção | origin/main | ramo | python3 |
|---|---|---|---|
| import a, b | FALHA: `[zen runtime error] module 'random' not found   File "t_.py"` | ok | `1` |
| random.Random | FALHA: `[zen runtime error] module 'random' not found   File "t_.py"` | ok | `True` |
| random modulo | FALHA: `[zen runtime error] module 'random' not found   File "t_.py"` | ok | `True` |
| math.random | FALHA: `True` | FALHA: `True` | `` |
| copysign | FALHA: `{'sin': <object>, 'cos': <object>, 'tan': <object>, 'asin': ` | ok | `-1.0` |
| hypot | ok | ok | `5.0` |
| radians/atan2/pi | ok | ok | `1.5707963267948966 0.7853981633974483 3.` |
| *args | ok | ok | `3` |
| **kw | FALHA: `[line 1] Error at '**': Expected parameter name.   File "t_.` | ok | `3` |
| chamar com *lista | ok | ok | `3` |
| chamar com **dict | FALHA: `[line 3] Error at '**': Expected expression.   File "t_.py",` | ok | `3` |
| nome=valor | ok | ok | `6` |
| lambda | ok | ok | `6` |
| lambda com omissao | ok | ok | `6` |
| closure | ok | ok | `3` |
| nonlocal | ok | ok | `1` |
| list comp | ok | ok | `[0, 2, 6, 8]` |
| comp aninhada | ok | ok | `[0, 1, 1, 2]` |
| dict comp | ok | ok | `{0: 0, 1: 2}` |
| gerador em sum | ok | ok | `14` |
| sum de lista | ok | ok | `6` |
| for a, b | ok | ok | `3` |
| for a, (b, c) | ok | ok | `3` |
| enumerate | ok | ok | `5` |
| zip | ok | ok | `3` |
| ternario | ok | ok | `2` |
| a, b = b, a | ok | ok | `2` |
| x0, y0 = l[:2] | ok | ok | `3` |
| a, *b | FALHA: `[line 1] Error at '*': Expected expression.   File "t_.py", ` | ok | `2` |
| listas = [], [], [] | ok | ok | `1` |
| self.p, self.n = [], [] | ok | ok | `1` |
| l += lista | ok | ok | `3` |
| % formato | ok | ok | `3` |
| f-string .2f | FALHA: `1.234` | ok | `1.23` |
| sorted key | ok | ok | `[3, 1]` |
| min key | ok | ok | `3` |
| max de lista | ok | ok | `3` |
| any/all | ok | ok | `True True` |
| lista * n | ok | ok | `[0, 0, 0]` |
| negativo ** frac | ok | ok | `1.4142135623730951` |
| //, % | ok | ok | `3 7` |
| encadeada | ok | ok | `True` |
| global | ok | ok | `2` |
| try/except | FALHA: `[line 2] Error at '': Expected expression.   File "t_.py", l` | ok | `ok` |
| raise | FALHA: `[line 2] Error at '': Expected expression.   File "t_.py", l` | ok | `ok` |
| __name__ | ok | ok | `__main__` |
| instrucoes com ; | ok | ok | `3` |
| if numa linha | ok | ok | `1` |
| for numa linha | ok | ok | `0 1` |
| comentario e docstring | ok | ok | `1` |
| import as | ok | ok | `2.0` |
| from import | ok | ok | `2.0` |
| @dataclass | FALHA: `[zen runtime error] module 'dataclasses' not found   File "t` | FALHA: `[zen runtime error] ModuleNotFoundError: No module named 'da` | `1` |
| round 2 | ok | ok | `1.23` |
| isinstance | ok | ok | `True` |
| tuplo indice | ok | ok | `1 2` |
| set | ok | ok | `2` |
| while/else | ok | ok | `2` |
| in | ok | ok | `True True` |
| anotacoes | ok | ok | `1.0` |
| str.join | ok | ok | `a, b` |
| reversed | ok | ok | `[2, 1]` |
| range passo | ok | ok | `[4, 2]` |
| map/list | ok | ok | `[2]` |
| walrus | FALHA: `[line 1] Error at ':': Expected ')' after expression.   File` | ok | `3` |
| match | ok | ok | `1` |
| 8 linhas fundo | ok | ok | `900` |

Os cinco enganos silenciosos: `math.copysign` já não devolve o módulo (um atributo que falta dá `module 'math' has no attribute 'x'`, ao ler e ao chamar; em tempo de compilação não, só ao correr); `f"{x:.2f}"` usa o formato; `__name__` já era `"__main__"` no `origin/main`; `import math as m` já funcionava no `origin/main`; o erro de `import` aponta a linha certa (`ModuleNotFoundError: No module named 'x'`, antes `line 0`).

## `geo.py`

`prisma3d-games/props-militares/assets/torre/tools/geo.py` corre **sem mudar uma linha**, com `from geo import *` e com `import geo`. O programa exato das "50 vigas, 20 sacos e 1 cilindro: 8676 triângulos, 6252 vértices" não está no repositório nem na tarefa, por isso **não o reproduzi**. Usei um programa meu (50 vigas, 20 sacos, 1 cilindro, com e sem `plank`/`seg`/`taper`): zen e `python3` dão os mesmos 3476 triângulos, 3327 vértices e as mesmas somas de índices, posições, uv e cores (a 3 casas). Se me deres o programa dos 8676, corre-se igual.

## O que foi feito

- **Enganos**: atributo de módulo em falta, formatos de f-string, `import` com a linha certa.
- **`random`** (`builtin_random.cpp`): Mersenne Twister. Para a mesma semente dá os mesmos números que o `python3` em `random`, `getrandbits`, `randrange`, `randint`, `uniform`, `choice`, `shuffle`, `sample`, `choices`, `gauss`, `normalvariate`, `triangular`, `expovariate`, com sementes `int`, `float`, `str` (SHA-512 como no Python), negativas e grandes. `Random(seed)` tem estado próprio; as funções do módulo usam um gerador por VM. Origem em `docs/zenpy_random.md`, não no código.
- **`math`**: `copysign`, `fabs`, `fmod`, `remainder`, `trunc`, `isfinite`, `isclose`, `sinh`…`atanh`, `exp2`, `expm1`, `log1p`, `log(x, base)`, `erf`, `erfc`, `gamma`, `lgamma`, `ldexp`, `frexp`, `modf`, `nextafter`, `ulp`, `gcd`, `lcm`, `isqrt`, `factorial`, `comb`, `perm`, `fsum`, `prod`, `dist`. `hypot`, `radians` e `degrees` arredondam como o Python.
- **Chamadas**: `**kw` ao definir e ao chamar, `f(*a, **k)`, `lambda *a, **k`. Argumentos por nome resolvidos ao correr quando o compilador não vê a função (outro ficheiro, variável, `cls(...)`, `super().__init__(...)`), com as mensagens do Python. Defaults que não são literais (`up=(0,1,0)`, `c=[]`, `n=LIMIT*2`) avaliados uma vez quando o `def` corre; `lambda x, i=i` em ciclo guarda cada `i`. Defaults antes de `*args`. `*args` em `__init__` não era empacotado (bug do `origin/main`, corrigido).
- **Atribuições e expressões**: `a, *b = ...` (também `*a, b`, `a, *m, z` e alvos que são atributos), `:=`, literais `1_000`, `.5`, `5.`, `0o17`, `0b101`, `from <ficheiro .py> import *`.
- **Formatos**: um só motor da mini-linguagem (`f"{x:>8,.2f}"`, `!r`, `{x=}`, `{w:{p}}`, `format(x, spec)`, `"{:>8}".format(x)`); o `format("%5.2f", x)` à printf continua.
- **Exceções** (`try`/`except [as]`/`else`/`finally`/`raise`/`raise` sozinho; `return`, `break` e `continue` dentro de `try` com `finally`): sem exceções de C++. Um `try` é uma linha numa tabela da função (`ObjFunc::handlers`), não instruções: custo zero até haver erro. Classes: `BaseException`, `Exception`, `ZeroDivisionError`, `IndexError`, `KeyError`, `ValueError`, `TypeError`, `AttributeError`, `NameError`, `ImportError`, `ModuleNotFoundError`, `RuntimeError`, `StopIteration`, `OSError`, … (lista em docs/zenpy_python_compat.md); herdáveis. Os erros do VM viram a exceção que o Python daria. Sem handler, o erro imprime-se logo, como antes.
- **Mensagens** como as do Python 3.12 nos erros comuns (`list index out of range`, `'NoneType' object has no attribute 'x'`, `integer division or modulo by zero`, `unsupported operand type(s) for +: 'int' and 'str'`, `invalid literal for int() with base 10: 'abc'`, …). Erros de compilação mostram ficheiro, linha, função, a linha de código e um `^`. `int('12abc')` passou a ser erro.
- **Herança de operadores**: uma subclasse não herdava `__str__`, `__add__`, … (bug do `origin/main`); agora herda.
- **Para embutir** (`docs/zenpy_sandbox.md`):
  - `set_instruction_budget(n)`, `enable_stop_requests()` + `request_stop()` (qualquer thread). O erro não é apanhável pelo script (nem com `except:`/`finally:`).
  - `set_memory_limit(bytes)`: `MemoryError`, não `abort`. Verificado no coletor e antes de `"x"*n` e `[0]*n`; **não** conta o que as natives alocam com `malloc` nem cada alocação isolada entre dois coletores.
  - `set_import_sandbox(true)`: só as pastas de `add_search_path`, sem `..`, caminho absoluto, unidade ou `\`. Links simbólicos dentro dessas pastas não são tratados.
  - `set_plugins_enabled(false)` desliga `try_load_plugin`.
  - Duas VMs em duas threads: ver abaixo.
  - Erros com ficheiro, linha, função e o esperado (`f() missing 1 required positional argument: 'b'`).
- Bytecode 2.12 (nomes de parâmetros, `**kw`, tabela de handlers) e dois opcodes novos **no fim**: `OP_KWTAKE`, `OP_RAISE`.

### Como o orçamento custa zero quando não se usa
O ciclo do interpretador (`vm_execute.inl`) é incluído duas vezes: `execute_plain` (o de sempre, sem contador nem teste) e `execute_metered` (uma subtração por instrução, e a olhar para o orçamento e o pedido de paragem de 4096 em 4096). A escolha faz-se à entrada do ciclo; um VM que nunca pediu nada corre o primeiro. O binário cresce (660 KB → 876 KB no clang, com a segunda cópia, `random`, exceções e formatos).

### Duas VMs em threads
Auditei o estado global (`nm` na biblioteca). Havia: a tabela de tamanhos do `Arena` (construída preguiçosamente sem trava: agora uma vez, com trava), a tabela de sockets do `net` (agora por thread) e o `rand()` da libc no `math.random` (agora um gerador por thread). O resto é por VM. Corri 4 threads, cada uma com o seu VM a usar `random`, `math`, exceções, dicionários e listas, e outro teste com orçamento e pedido de paragem de outra thread, ambos com **ThreadSanitizer: sem avisos**. Não corri o `io`, `os`, `net` nem `http` em threads.

## Velocidade

clang 18, `-O3`, só o alvo `zen`, `-j2`, uma compilação de cada vez. Banco de ensaio do repositório (`scripts/bench`, `tests/manual/cross_lang_bench`, `microbench`, `algo_bench/zen_typed`). Intercalado base/ramo, 9 voltas, **cada medição só depois de o load ficar abaixo de 2** (a máquina esteve ocupada com renders do prisma3d; esperei). `startup` é 40 arranques de um script vazio. Tempos em segundos.

| teste | base mín | base med | ramo mín | ramo med | Δ mín | Δ med |
|---|---|---|---|---|---|---|
| startup x40 | 0.100 | 0.105 | 0.100 | 0.106 | +0.3% | +1.1% |
| scripts/bench/bench_float_parse.py | 0.110 | 0.111 | 0.110 | 0.114 | +0.8% | +2.5% |
| scripts/bench/bench_int_arith.py | 0.052 | 0.054 | 0.052 | 0.053 | -0.3% | -1.4% |
| scripts/bench/bench_list_ops.py | 0.020 | 0.021 | 0.021 | 0.021 | +1.3% | -0.1% |
| scripts/bench/bench_map_heavy.py | 0.022 | 0.023 | 0.022 | 0.023 | -0.6% | -1.6% |
| scripts/bench/bench_map_insert.py | 0.015 | 0.015 | 0.014 | 0.015 | -4.7% | +1.0% |
| scripts/bench/bench_recursion.py | 0.150 | 0.151 | 0.151 | 0.152 | +0.7% | +0.6% |
| scripts/bench/bench_split.py | 0.212 | 0.434 | 0.212 | 0.445 | -0.4% | +2.4% |
| scripts/bench/bench_string_concat.py | 0.005 | 0.006 | 0.005 | 0.006 | +8.9% | -3.1% |
| scripts/bench/bench_string_repeat.py | 0.005 | 0.006 | 0.005 | 0.006 | +6.7% | +0.4% |
| cross_lang/fib | 0.110 | 0.112 | 0.110 | 0.111 | -0.5% | -1.0% |
| cross_lang/for_loop | 0.073 | 0.075 | 0.071 | 0.073 | -3.1% | -3.6% |
| cross_lang/for_loop_local | 0.033 | 0.034 | 0.033 | 0.034 | +0.1% | -0.5% |
| cross_lang/method_call | 0.094 | 0.094 | 0.093 | 0.097 | -0.2% | +3.0% |
| cross_lang/binary_trees | 0.206 | 0.212 | 0.209 | 0.211 | +1.5% | -0.3% |
| microbench/call_base | 0.022 | 0.023 | 0.024 | 0.025 | +9.0% | +8.2% |
| microbench/call_f0 | 0.090 | 0.091 | 0.089 | 0.093 | -0.6% | +2.1% |
| microbench/call_f3 | 0.101 | 0.102 | 0.100 | 0.101 | -0.2% | -1.2% |
| microbench/call_fbig | 0.111 | 0.114 | 0.115 | 0.117 | +3.3% | +3.2% |
| microbench/call_m_typed | 0.099 | 0.102 | 0.097 | 0.098 | -1.8% | -3.8% |
| microbench/call_m_dyn | 0.114 | 0.115 | 0.116 | 0.117 | +2.4% | +1.8% |
| microbench/call_m_void | 0.122 | 0.123 | 0.122 | 0.122 | +0.2% | -0.2% |
| microbench/typedparam | 0.047 | 0.048 | 0.046 | 0.047 | -1.8% | -2.4% |
| microbench/selffield | 0.061 | 0.062 | 0.063 | 0.065 | +2.0% | +4.6% |
| microbench/foreach | 0.053 | 0.053 | 0.054 | 0.055 | +2.4% | +3.8% |
| microbench/forrange | 0.026 | 0.027 | 0.025 | 0.026 | -2.7% | -4.2% |
| microbench/forrange_empty | 0.069 | 0.070 | 0.070 | 0.071 | +0.8% | +1.7% |
| algo_zen/gamebench | 0.234 | 0.238 | 0.236 | 0.240 | +0.8% | +0.6% |
| algo_zen/hanoi | 0.051 | 0.052 | 0.049 | 0.051 | -2.5% | -2.5% |
| algo_zen/pathfind | 0.155 | 0.160 | 0.160 | 0.163 | +2.9% | +1.5% |
| algo_zen/spatial | 0.095 | 0.099 | 0.098 | 0.101 | +2.8% | +2.7% |

Leitura honesta: **não é "igual ou melhor" em tudo**. A maioria fica dentro de ±3%; alguns ficam abaixo (`for_loop` −3%, `forrange` −3%, `hanoi` −2,5%). Acima, acima do ruído: `call_base` +9% (0,022 → 0,024 s, 2 ms), `call_fbig` +3%, `foreach` +3%, `pathfind` e `spatial` +3%, `selffield` +2 a +5%. Numa primeira volta o `split` estava +19%; era o jeito como os erros saíam do ciclo (um `return` em cada um dos ~190 sítios). Passei a um só salto para um só rótulo e o `split` voltou a igual. O que sobra não consegui atribuir a uma instrução; é compatível com a disposição do código do ciclo mudar ao acrescentar opcodes e o rótulo de erro, mas **não o provei** (não há `perf` nesta máquina). `startup` ficou igual (+0,3%), apesar de agora se criarem as classes de exceção ao abrir a base. Se quiseres que isto fique estritamente igual, o próximo passo é medir com contadores de hardware noutra máquina.

### Commits que não são meus no ramo

Entre 13:42 e 13:56, enquanto eu esperava pelas medições, apareceram no ramo cinco commits que **não fiz** (`f3291c5`, `1db93bc` `set_sandbox`, `d6ac178`, `05f8915`, `822d0a0`: listas que se contêm, `NameError`/`KeyError`/`ValueError` novos, tamanhos de `replace`/`join` em 64 bits, importar-se a si próprio). Alguém escreveu no mesmo clone. Não os revi nem os desfiz; estão no push. Com eles o ramo compila e dá as mesmas saídas dos 85 testes numerados e dos `tests/errors` (65 de 67 nas construções). Como mexem em `vm_execute.inl` e `opcodes.h`, **medi outra vez** com o `HEAD`, num subconjunto (9 voltas, máquina parada): `startup` −1%, `split` −1,5%, `fib` −1%, `pathfind` −0,4%, `selffield` +0,3%, `forrange_empty` +1,2%, `foreach` +1,9%, `call_fbig` +3,5%, `call_base` +6,6% (0,023 → 0,024 s). A tabela acima é do `de222aa`.

## Testes existentes (os únicos que toquei)

- Removido `tests/errors/kwargs_closure.py`: testava que `g = f; g(1, b=2)` dava erro; agora funciona, como no Python.
- Mudadas as expectativas (primeira linha `# expect:`) de `tests/errors/no_method.py`, `pop_empty.py` e `sorted_not_iterable.py` para as mensagens do Python.
- Os 85 `tests/[0-9]*.py` dão a mesma saída que no `origin/main`; todos os `tests/errors/*.py` passam; `tools/diff_cpython.py`: 390 iguais no `origin/main`, 403 no ramo.
- **Não corri** os binários C++ de `tests/cpp` (`test_embedding`, `test_debug_hook`, …) nem a biblioteca `zen_debug` (o ciclo duplicado também a afeta). Compila-se com o mesmo código, mas não o verifiquei.

## Diferenças que ficam em relação ao Python

Tuplos são listas (`print((1,2))` escreve `[1, 2]`); inteiros de 64 bits; `d[k]` com chave em falta dá `None`; `xs.remove(i)` remove por índice; a variável de um `for` não existe depois do ciclo; `math.sqrt(-1)` dá `nan`; parâmetro só-por-nome obrigatório depois de um com default; `return a, b` dentro de `try` com `finally`; `with`; `raise ... from` não encadeia.

## Documentação e origem

`docs/zenpy_random.md` (com a origem: `Modules/_randommodule.c`, `Lib/random.py`, `Python/pyhash.c`), `docs/zenpy_python_compat.md`, `docs/zenpy_sandbox.md`, `docs/zenpy_math.md`, `CHANGELOG.md`, `TODO.md`.

## Pendente

O `prisma3d` e o Kinetix2D não levam o submódulo antes da tua revisão. O CocoShape tem de fazer `vm.register_lib(&zen::zen_lib_random)` para ter `random`. Quem tinha scripts a depender de uma mensagem de erro antiga (`array index out of bounds`, `cannot access field`, …) vai ver as novas.
