# J33 — relatório

Ramo `j33-bugs` (a partir de `origin/main`). Cada correcção tem um teste com a forma de código de jogo; os que o CPython
aceita foram comparados com ele (`tools/diff_cpython.py` e as saídas à mão).

## Passo 1 — corpus dos scripts do animator
`tools/game_corpus.sh` compila agora também `packs/*/scripts/*.py` do kinetix2d-games (os que importam PIL, numpy ou
struct são saltados e contados). Resultado: prisma3d 201/201, kinetix2d 710/710 (18 saltados).

## Bugs
| # | Estado | Teste |
|---|---|---|
| 78 `super().__init__` com base nativa | corrigido (`ObjFunc::calls_super_init`, bytecode 2.20) | `tests/147_super_native_base.py`, `test_embedding` teste 10 |
| 65 argumentos por nome em nativos | corrigido: ligados às posições (`native_keywords.cpp`) ou `TypeError` que nomeia o argumento; `dict.update(a=1)`, `splitlines(keepends)`, `zip(strict)` | `148_native_keywords.py`, `errors/native_kw_*` |
| `a[x, y]` | corrigido em leitura, escrita, `+=` e `del` | `149_subscript_tuple.py` |
| 12 / 23 "Too many registers needed" | corrigido: operadores, comparações e ternários reutilizam o registo de um operando; `return` e `if/elif` libertam o seu | `150_long_formulas.py`, `errors/too_many_registers.py` |
| 9 / 123 fechos em ciclos e alvos de `for a, b` | corrigido: ligação tardia como no CPython, alvos vivem depois do ciclo | `151_loop_targets_closures.py` |
| 31 `__bool__`/`__len__` | corrigido só no caminho lento (instância); `bool` tem caminho curto | `152_dunder_bool_hash.py` |
| 32 `__hash__`/`__eq__` em chaves de dict e set | corrigido (slots 20/21, bytecode 2.21); um erro no hook sai no opcode | `152_dunder_bool_hash.py` |
| 97 `*args` com valores por omissão e argumentos por nome | corrigido (`bind_keyword_args`) | `153_defaults_with_varargs_conversions.py` |
| 45 comparar tipos que não se comparam | já estava certo antes da J33 (título actualizado) | `153_...` |
| 46 `float(None)`, `int(None)`, `chr(-1)`, `ord("ab")`, `0 ** -1` | corrigido com os erros do CPython | `153_...` |
| 28 `a, b = c = 1, 2` | erro de compilação claro (pede parêntesis); com parêntesis dá o do CPython | `errors/chain_assign_list_targets.py` |
| 101 cadeias `x = d[x] = 1` | corrigido: o valor, depois os alvos da esquerda para a direita (só quando há um alvo `x[i]` ou `o.f`) | `154_chained_assignment.py` |
| 34 `%(nome)s` | corrigido (o resto do 34 fica por corrigir) | `155_percent_mapping.py` |
| 22 `e` de `except as e` | **não tocado**: só difere onde o CPython dá erro, código que corre no CPython não o atinge | — |
| 102 decoradores em corpo de classe (`@staticmethod`) | **não tocado**: é uma funcionalidade nova, o erro de compilação é claro | — |

Do resto dos ABERTO verifiquei os que o código normal atinge (ternário, argumentos por nome, repr, conjuntos,
`str.format`, `round`, `divmod`, `sorted(key=)`...): já davam o resultado do CPython. As diferenças que sobram dão
erro no CPython (`~"a"`, `1.5 << 1`, `[1][1.5:2]`, `range(1.5)`, `"%d" % (1, 2)`), ou vêm de limites da linguagem
(inteiros de 64 bits, tuplos que são listas) e ficam como estavam.

## Gates
- `run_tests.sh`: 227/227 em release, ASAN e GC stress; `--bytecode` e `test_embedding` incluídos.
- Corpora: 201/201 e 710/710.
- Diferencial CPython: same 1272 (antes 1250), diff 89 (94), zen-compile 38 (48), zen-runtime 62 (61), cascade 10 (18).
  A linha de zen-runtime a mais é o `ord` de um byte solto de uma string UTF-8 percorrida byte a byte; ficou como estava.
- Velocidade, em instruções por programa (`perf stat -e instructions:u`, binário base de 7a8f9b9 compilado com clang):
  de -4,4% a +1,8%. As subidas de ~1% (`call_m_dyn`, `call_base`, `for_loop_local`) vêm da alocação de registos do
  `execute()` (uma instrução a mais por iteração no handler de `ADDI`), não de código novo no caminho quente: o
  teste de verdade dos `bool` ficou com caminho curto e `while True` gasta menos. O `tools/speed_gate.sh` (tempo de
  parede) está demasiado ruidoso para ser decisivo (marcou programas que não tocámos).
