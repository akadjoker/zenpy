# J66: os 99 ficheiros do TheAlgorithms que falham ou diferem

Partida: corrida `algos` 51698998322 (25 diferem, 74 falham, 1 passa do tempo: 100 ficheiros). Estado com o zen de `3ac9b96`,
`tests/manual/thealgorithms/run.py --stubs`, e os aleatórios outra vez com a mesma semente nos dois lados.

| Estado agora | Ficheiros |
|---|---|
| Iguais (corrigidos nesta tarefa ou pela VM) | 30 |
| Diferem só por números aleatórios, horas ou tempo gasto | 22 |
| Diferem só na ordem em que um `set` se escreve (decisão) | 5 |
| **Dão outro número sem erro** | **3** |
| Param com um erro: fora por decisão | 31 |
| Param com um erro: lacuna | 9 |

## 1. Valores errados, sem erro

| Ficheiro | Caso mínimo | CPython | zen | De quem |
|---|---|---|---|---|
| `sorts/bead_sort` (lista mal ordenada) | ver abaixo | `[(5, 4), (4, 1), (4, 1)]` | `[(5, 4), (4, 1), (1, 1)]` | iteradores |
| `project_euler/problem_087` (1022009 e não 1097343) | `s = set(range(3, 9)); s.add(2); print(list(s))` | `[2, 3, 4, ...]` | `[3, ..., 8, 2]` | decisão |
| `genetic_algorithm/basic_string` (outra contagem, mesma semente) | `print(len(list("é")))` | `1` | `2` | decisão (texto em bytes) |

1. **`zip`, `enumerate`, `map`, `filter` e `reversed` usados como valor leem tudo quando são chamados.** Diretamente num `for` estão certos;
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
2. `problem_087` só acerta em CPython porque um `set` de ints pequenos sai por ordem crescente: o programa sai dos ciclos com `break` a contar
   com isso. Fica pela decisão da ordem de inserção.

## 2. Param com um erro: lacunas, da mais frequente para a menos

| N.º | Causa | Caso mínimo | Nota |
|---|---|---|---|
| 2 | `cmath` e `complex` | `import cmath` | `apparent_power`, `quadratic_equations_complex_numbers` |
| 2 | `decimal` | `from decimal import Decimal` | `chudnovsky_algorithm`, `problem_080`; precisa de aritmética longa |
| 1 | Função decorada dentro de outra, que se chama a si própria | `def d(f, typed=False):` que devolve um `w` interior; `def g(): @d def rec(n): ... rec(n - 1)` | `test_knapsack` (`@lru_cache` sem parênteses): `'bool' object is not callable`. O registo do nome `rec` fica na janela da chamada do decorador. A correção estava em curso na VM às 03:50 |
| 1 | `locals()` | `def f(x): return locals()` | `vector3_for_2d_rendering`, igual sem isso |
| 1 | Memória: `problem_024/sol1` | ver 1.1 | |
| 1 | `multiprocessing` | | `odd_even_transposition_parallel` |
| 1 | `unittest.mock` | | `test_send_file` |

## 3. Fora por decisão

| N.º | Causa | Ficheiros |
|---|---|---|
| 22 | Inteiros acima de 64 bits | `deterministic_miller_rabin` `diffie_hellman` `rabin_miller` `endianness` `smallest_range` `fermat_little_theorem` `maclaurin_series` `number_of_digits` `pi_generator` `sylvester_sequence` `nth_fibonacci_using_matrix_exponentiation` `matrix_exponentiation` `problem_013` `015` `048` `053` `055` `057` `063` `065` `104` `119` |
| 9 | `b"..."` e `bytearray`: **à espera de decisão**, proposta em `J65_bytes.md` | `base58` `base64_cipher` `crc32` `md5` `sha1` `sha256` `odd_sieve` `bpe_tokenizer` `problem_092` |
| 5 | Ordem de um `set` ao escrever | `knapsack` `depth_first_search` `greedy_min_vertex_cover` `karger` `davis_putnam_logemann_loveland` |

Todos os de inteiros param com `OverflowError` ou erro de compilação. O `problem_063` dava 48 em vez de 49 sem erro (`9**20` era um float);
a VM corrigiu-o e agora também para. Nenhum dos 100 pede duas classes base ou `async`.

## 4. Custos encontrados pelo caminho (VM)

O `problem_072` levou a medir as operações pequenas sobre um contentor de 50 000 elementos. Microssegundos por operação:

| Operação | CPython | zen | Porquê |
|---|---|---|---|
| `(k, v) in d.items()` | 0,1 | 1010 | `items()` faz uma lista, com um par por elemento |
| `for k, v in d.items(): break` | 0,2 | 1200 | os 50 000 pares são feitos antes da primeira volta |
| `next(iter(zip(d, d)))` | 0,4 | 1180 | secção 1.1 |
| `for x in map(f, d): break` | 0,5 | 5800 | secção 1.1 |
| `len(d.keys())` | 0,2 | 250 | |

`s |= {x}`, `s -= {x}` (2320), `k in d.keys()` (650) e `s & {x}` (220) estavam também aqui; a VM corrigiu-os (`6323e2b`).

## 5. Só aleatório ou tempo

Com a mesma semente o `random` da zen dá os números do CPython; os ficheiros foram corridos com as sementes 7 e 8.

- Iguais com semente (11): `onepad_cipher` `avl_tree` `skip_list` `optimal_binary_search_tree` `streaming_moving_average` `q_learning`
  `max_sum_sliding_window` `fischer_yates_shuffle` `word_search` `kirkpatrick_reisch_sort` `matrix_chain_multiplication` (também escreve tempos).
- Só o tempo gasto (10): `bidirectional_a_star` `bidirectional_breadth_first_search` `word_patterns`, e os que medem com `timeit`:
  `all_combinations` `product_sum` `next_greater_element` `breadth_first_search_2` `triplet_sum` `bubble_sort` `is_pangram`. A hora do bloco (1): `proof_of_work`.

## 6. O que ficou feito

- `unittest` (três ficheiros iguais), `optparse` e `urllib.parse`, `os.urandom`.
- `timeit` aceita texto, com `setup` e `globals` (8 ficheiros), por cima do `eval` da VM; tem `Timer`.
- `run.py` passa a pasta do repositório ao zen (`-I`), como já passava ao CPython em `PYTHONPATH`: 13 falhas eram da ferramenta.
- `difference_update`, `isdisjoint` e `intersection` percorrem o `set` menor: o `problem_072` passava de 10 segundos.
- Pela VM: `__import__("nome")` (7 ficheiros), `__file__` absoluto (5), `from pacote import submodulo`, `**` com erro acima de 64 bits,
  `globals()`, `sys.modules`, e os módulos importados com fins de linha CR LF (`mobius_function`).
