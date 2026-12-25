# J66: os 99 ficheiros do TheAlgorithms que falham ou diferem

Partida: corrida `algos` 51698998322 (25 diferem, 74 falham, 1 passa do tempo: 100 ficheiros). Repetidos com o zen de `d6e252f`,
`tests/manual/thealgorithms/run.py --stubs`, e os aleatórios outra vez com a mesma semente nos dois lados.

| Estado agora | Ficheiros |
|---|---|
| Iguais (corrigidos nesta tarefa ou pela VM) | 16 |
| Diferem só por números aleatórios, horas ou tempo gasto | 15 |
| Diferem só na ordem em que um `set` se escreve (decisão) | 5 |
| **Dão outro número sem erro** | **4** |
| Param com um erro: fora por decisão | 29 |
| Param com um erro: lacuna | 31 |

## 1. Valores errados, sem erro

| Ficheiro | Caso mínimo | CPython | zen | De quem |
|---|---|---|---|---|
| `project_euler/problem_063` (48 e não 49) | `print(9**20, 10**30 % 7)` | `12157665459056928801 1` | `1.2157665459056929e+19 5.0` | VM/compilador |
| `sorts/bead_sort` (lista mal ordenada) | ver abaixo | `[(5, 4), (4, 1), (4, 1)]` | `[(5, 4), (4, 1), (1, 1)]` | iteradores |
| `project_euler/problem_087` (1022009 e não 1097343) | `s = set(range(3, 9)); s.add(2); print(list(s))` | `[2, 3, 4, ...]` | `[3, ..., 8, 2]` | decisão |
| `genetic_algorithm/basic_string` (outra contagem, mesma semente) | `print(len(list("é")))` | `1` | `2` | decisão (texto em bytes) |

1. **`**` acima de 64 bits dá um float calado.** `+`, `-`, `*`, `//` e `<<` dão `OverflowError`. Proposta: o mesmo erro quando a base e o
   expoente são ints e o expoente não é negativo (e a conta exata quando vem logo `% m`, como já se faz com `*`). É o mesmo defeito por trás de
   `fermat_little_theorem`, `rabin_miller` e `problem_048`, que só param porque o float também rebenta. É o que deve ir primeiro.
2. **`zip`, `enumerate`, `map`, `filter` e `reversed` usados como valor leem tudo quando são chamados.** Diretamente num `for` estão certos;
   dentro de outra chamada, não:
   ```python
   s = [5, 4, 1]; r = []
   for i, (a, b) in enumerate(zip(s, s[1:] + [1])):
       r.append((a, b))
       if i < 2: s[i + 1] = 4
   print(r)
   ```
   Está em `docs/zenpy_python_compat.md` como diferença conhecida, mas dá números errados, gasta memória
   (`problem_024`: `list(map("".join, permutations("0123456789")))` é morto no limite) e tempo (secção 4). Proposta: devolverem um iterador,
   como o `iter()`; os nativos que recebem um iterável já sabem andar por ele. Quando o resultado vai logo para uma função nativa que o gasta
   (`list(map(...))`, `dict(zip(...))`, `", ".join(map(...))`), fazer a lista de uma vez continua certo e é o mais rápido: a diferença é do
   compilador, que vê a chamada de fora. O mínimo para o `bead_sort`: `enumerate(zip(...))` num `for` usar o atalho que `zip(...)` já tem
   (`builtin_zip_call_ahead`).
3. `problem_087` só acerta em CPython porque um `set` de ints pequenos sai por ordem crescente: o programa sai dos ciclos com `break` a contar
   com isso. Fica pela decisão da ordem de inserção.

## 2. Param com um erro: lacunas, da mais frequente para a menos

| N.º | Causa | Caso mínimo | Nota |
|---|---|---|---|
| 8 | `timeit` com texto | `timeit("f()", globals=globals())` | Precisa de `eval`/`exec`, que não há. `all_combinations` e `bubble_sort` paravam antes em `globals()`, já feito |
| 7 | `__import__` | `__import__("doctest").testmod()` | Com um literal, o compilador pode emitir o `OP_IMPORT` que já existe. Sem isto os 7 são iguais |
| 5 | `__file__` relativo | `os.path.dirname(__file__) + "/x.txt"` dá `/x.txt` | O CPython dá o caminho absoluto no ficheiro principal. Com ele os 5 (`problem_011` x2, `022` x2, `089`) são iguais. `compiler.cpp`, no ramo de `__file__` |
| 2 | `cmath` e `complex` | `import cmath` | `apparent_power`, `quadratic_equations_complex_numbers` |
| 2 | `decimal` | `from decimal import Decimal` | `chudnovsky_algorithm`, `problem_080`; precisa de aritmética longa |
| 1 | `from pacote import submodulo` | `pk/__init__.py` vazio, `pk/sub.py`; `from pk import sub` | `AttributeError: module 'pk' has no attribute 'sub'`; `import pk.sub` está certo. **Só um ficheiro aqui, mas é comum em projetos com pastas** |
| 1 | Módulo importado com fins de linha CR LF | `printf '"""a\r\nb\r\n"""\r\n\r\nfrom __future__ import annotations\r\n' > m.py`; `import m` | `Unexpected character`; como programa principal está certo. O `import` não passa por `normalize_line_ends`. **Afeta qualquer projeto tirado do git no Windows** |
| 1 | `locals()` | `def f(x): return locals()` | `vector3_for_2d_rendering`, igual sem isso |
| 1 | Lento: `problem_072/sol2` | `a.difference_update(b)` com `a` grande | Corrigido (`builtin_methods.cpp`); a confirmar na corrida seguinte |
| 1 | Memória: `problem_024/sol1` | ver 1.2 | |
| 1 | `multiprocessing` | | `odd_even_transposition_parallel` |
| 1 | `unittest.mock` | | `test_send_file` |

## 3. Fora por decisão

| N.º | Causa | Ficheiros |
|---|---|---|
| 20 | Inteiros acima de 64 bits | `deterministic_miller_rabin` `diffie_hellman` `rabin_miller` `endianness` `smallest_range` `fermat_little_theorem` `maclaurin_series` `number_of_digits` `pi_generator` `sylvester_sequence` `nth_fibonacci_using_matrix_exponentiation` `problem_013` `015` `048` `053` `055` `057` `065` `104` `119` |
| 9 | `b"..."` e `bytearray` (proposta em `J65_bytes.md`) | `base58` `base64_cipher` `crc32` `md5` `sha1` `sha256` `odd_sieve` `bpe_tokenizer` `problem_092` |
| 5 | Ordem de um `set` ao escrever | `knapsack` `depth_first_search` `greedy_min_vertex_cover` `karger` `davis_putnam_logemann_loveland` |

Todos os de inteiros param com `OverflowError` ou erro de compilação; o único que dava um número era o `problem_063`. Nenhum dos 100 pede duas
classes base ou `async`.

## 4. Custos encontrados pelo caminho (VM)

O `problem_072` levou a medir as operações pequenas sobre um contentor de 50 000 elementos. Microssegundos por operação:

| Operação | CPython | zen | Porquê |
|---|---|---|---|
| `s \|= {x}`, `s -= {x}` | 0,3 | 2320 | `bitwise_slow` faz um `set` novo e copia-o de volta: num ciclo é quadrático. O `s.update({x})` custa 0,2 |
| `k in d.keys()` | 0,1 | 650 | `keys()` faz uma lista |
| `(k, v) in d.items()` | 0,1 | 1010 | idem, com um par por elemento |
| `for k, v in d.items(): break` | 0,2 | 1200 | os 50 000 pares são feitos antes da primeira volta |
| `next(iter(zip(d, d)))` | 0,4 | 1180 | secção 1.2 |
| `for x in map(f, d): break` | 0,5 | 5800 | secção 1.2 |
| `len(d.keys())` | 0,2 | 250 | |
| `s & {x}` | 0,3 | 220 | percorre o primeiro, não o menor |

`k in d.keys()` e `s |= {x}` são as mais comuns; as duas podem ser resolvidas sem mexer nos tipos (no compilador, `in d.keys()` é `in d`;
em `bitwise_slow`, `|=` é juntar os elementos de `b` a `a`, e `-=` tirá-los).

## 5. Só aleatório ou tempo

Com a mesma semente o `random` da zen dá os números do CPython; os ficheiros foram corridos com as sementes 7 e 8.

- Iguais com semente (11): `onepad_cipher` `avl_tree` `skip_list` `optimal_binary_search_tree` `streaming_moving_average` `q_learning`
  `max_sum_sliding_window` `fischer_yates_shuffle` `word_search` `kirkpatrick_reisch_sort` `matrix_chain_multiplication` (também escreve tempos).
- Só o tempo gasto (3): `bidirectional_a_star` `bidirectional_breadth_first_search` `word_patterns`. A hora do bloco (1): `proof_of_work`.

## 6. O que ficou feito

- `unittest` (três ficheiros iguais), `optparse` e `urllib.parse`, `os.urandom`.
- `run.py` passa a pasta do repositório ao zen (`-I`), como já passava ao CPython em `PYTHONPATH`: 13 falhas eram da ferramenta.
- `difference_update`, `isdisjoint` e `intersection` percorrem o `set` menor.
