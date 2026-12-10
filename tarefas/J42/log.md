# J42: try/except e sorted(key=)

Ramo `j42-try-sorted` (de `j41-gc-paginas` a6dd129). Base para os números: a6dd129 compilado com clang.

## 2026-12-10

Medido primeiro (release, `--strict`, 2 M voltas / 200 k raises / 100 k itens):

| caso | CPython | zen base |
|---|---|---|
| ciclo simples | 92 ms | 11 ms |
| mesmo ciclo com `try` | 99 | 16 |
| `raise ValueError` + `except` | 41 | 115 |
| `del d[k]`/`d[k]` → `KeyError` apanhado | 42 | 113 |
| `xs[10]` → `IndexError` apanhado | 41 | 239 |
| `1 // 0` apanhado | 48 | 157 |
| `int("x")` apanhado | 166 | 166 |
| `p.b` → `AttributeError` apanhado | 82 | 134 |
| `sorted(key=f)` | 20 | 17 |
| `sorted(tuplos)` já ordenados | 4,9 | 13 |

O `sorted(key=)` não tem problema de GC: os nativos correm com o GC em pausa (só os `ZEN_NATIVE_GC_SAFE` não).

Feito:
- Trace de um raise: em vez de formatar o texto (`snprintf` por frame + `make_string`) em cada raise, guarda-se uma
  lista plana `[ficheiro, linha, função, ...]` (uma alocação, `new_array_inline`) em `__traceback__`; o texto só se faz
  em `report_uncaught` (`trace_render`). Ninguém lia `__traceback__` (testes, docs, animator).
- `args` das exceções e `make_exception`: lista com os valores dentro do objeto.
- `runtime_error`: o tipo (`classify`, a cadeia de `strstr`) fica guardado por formato numa cache thread_local de 64
  entradas, só para formatos sem `%s`/`%c`, validados por endereço + comprimento + hash (o formato pode ser um buffer
  reutilizado). `classify` salta os nomes cuja primeira letra não bate.
- `sorted()` usa `VM::sort_list` (o de `list.sort`, agora público): caminhos rápidos para números/strings, chaves
  guardadas em `sort_hold_`. Saiu o `KeyedValue`.
- `zen_order` em listas/tuplos: ints e strings decidem numa comparação (antes `values_deep_equal` e depois `<`).
- `ct::stable_sort` (cópia do zenpy, já diferente do repositório containers): salta a fusão quando as duas metades já
  estão por ordem; uma entrada ordenada ou quase ordenada fica O(n).
- `array_push_n` com n = 0 sai logo (UB: `memcpy` de um ponteiro nulo; `[].sort(key=f)` e agora `sorted([], key=f)`).

Ficou: o `MOVE R=R` antes do corpo do `try` e o `JMP` por cima dos handlers (~2,5 ns por volta). O `MOVE` é preciso: o
ip guardado aponta às vezes para a instrução que falhou e às vezes para a seguinte a uma chamada; sem ele uma exceção
de uma chamada mesmo antes do `try` seria apanhada. O `except X` continua a chamar `__exc_match__` (um opcode próprio
pedia subir o bytecode para pouco ganho).

Depois:

| caso | CPython | base | novo |
|---|---|---|---|
| `raise` + `except` | 41 ms | 115 | 52 |
| `KeyError` apanhado | 42 | 113 | 54 |
| `IndexError` apanhado | 40 | 239 | 39 |
| `ZeroDivisionError` apanhado | 47 | 157 | 45 |
| `int("x")` apanhado | 160 | 166 | 75 |
| `AttributeError` apanhado | 79 | 134 | 64 |
| `sorted(tuplos)` já ordenados | 5,7 | 14,4 | 5,3 |
| `sorted(tuplos)` 10× baralhados (s) | 0,51 | 0,64 | 0,46 |

raise.py (1 M raises): 2,07e9 → 0,44e9 ciclos. Demos (`cycles:u`, melhor de 3): chess −22 %, interp −8,4 %,
cas −3,8 %, game −0,8 %, textkit −0,4 %, logpipe +1,5 % (ruído, 0,2 s).

Verificação: as 13 demos em release iguais ao zen base; teste 208 e `errors/raise_trace_inner_frame` (zen normal,
estrito e CPython); tipos e mensagens de 15 erros apanhados iguais à base e ao CPython; estabilidade em 300 listas
aleatórias; ASAN e GC stress `EVERY=1` nos testes novos, `EVERY=100` em cas, logpipe, codec, sheet, textkit (iguais ao
release, sem relatórios). Testes C++ todos no release e test_bind/test_node_engine no ASAN.
