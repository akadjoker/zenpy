# J37 — Estabilidade: relatório

Ramo `j37-estabilidade` (de `origin/main`), sem merge. O registo passo a passo está em `tarefas/J37/log.md`.

## Secção 0
Fechada no commit 5ebdee8 (145, 151, hypot, `None.sort(key=)`, 150, 147 e o que apareceu pelo caminho; ver o log).

## Secção 1 — partir a VM de propósito

`tests/crazy/`: cada caso é um programa com o resultado do CPython (`NAME.out`) ou uma expectativa (`# expect:`).
`tests/crazy/run.py` corre-os em release, `.zbc` (`--zbc`), ASAN+UBSan (`--zen build-asan/bin/zen`), GC stress
(`--zen bin/zen --stress 4`) e com 1 MB de stack (`--stack 1024`, o main thread do Windows). As famílias geradas
(tamanhos à volta de 2^8, 2^15, 2^16 e 2^31, operadores nos limites de int64) saem de
`tests/crazy/gen/gen_cases.py` para `tests/crazy/generated/` (fora do git) e correm com `run.py --dir generated`.
O lixo em `.zbc` corre com `tests/crazy/zbc/flip.py`.

### Crashes, hangs e valores errados encontrados (todos corrigidos, cada um com o seu teste)

| Família | Tipo | O que acontecia | Teste |
|---|---|---|---|
| recursão / compilador | crash | 180 lambdas aninhadas: CompilerState de 41.5 KB por nível no stack C | comp_lambda_1000 |
| recursão / compilador | crash | `def`/`class` aninhados com stack de 1 MB (64 níveis = 2.6 MB) | comp_def_nest_300 (`--stack 1024`) |
| limites do bytecode | crash/errado | corpo de ciclo com ~16000 instruções: salto de volta não cabia em 16 bits (use-after-free; 70000 instruções davam soma errada) | comp_long_loop_body, comp_long_jump |
| limites do bytecode | crash | 17 ciclos aninhados escreviam fora de `loops[16]` | comp_for_nest_300 |
| limites do bytecode | errado | `match` com mais de 128 casos / 32 alternativas / 64 saltos: o caso seguinte também corria | generated/match_* |
| recursão | crash | `json.loads("[" * 100000)` | rec_json_loads_deep, rec_json_loads_deep_obj |
| recursão | errado | `repr` de lista aninhada >256 imprimia `[...]`; `==` >512 dava False; chave tuplo >32 não era encontrada | rec_deep_list_repr, rec_deep_list_eq, rec_deep_tuple_hash |
| int64 | errado | `1e400` era 1e+126; `9223372036854775808` era 2**63-1; `0xffffffffffffffff` era -1 | float_literal_long, int_literal_too_big* |
| geradores | crash | geradores retomados dentro de geradores (~3000 níveis; ~300 com ASAN): stack C | rec_generator_nested_next |
| reentrância | errado | `__hash__`/`__eq__` que levanta dentro de `in`, `d[k]`, `set.add`... não era apanhado pelo `try` (ip antigo); programa acabava com código 0 sem mensagem | reent_key_error_catch, reent_key_error_stale_flag |
| int64 | errado | `int("9"*40)`, `int("--5")`, `int("12\0")`, `float("1.5abc")`, json com 70 dígitos | int_str_conv, json_numbers |
| int64 | errado/hang | `(-3) ** 40` negativo errado; `1 ** 10**10` não acabava; `pow(2, 0, 1)` dava 1 | int_pow_edges, int_pow_mod_big |
| int64 | errado | `(-2**63) // -1`, `divmod` e `abs(-2**63)` davam a volta | int_floordiv_min, int_divmod_min, int_abs_min |
| int64 | errado | `1 // 0.1` era 10.0, `inf // 2` inf, `-2 // inf` -0.0 | float_mod_edges |
| int64 | errado | `round(1e300, 2)` era 1e+62, `round(nan)` -2**63 | round_edges |
| range | errado/hang | `len(range(0, 2**63-1, 2))` negativo; `range(10)[100]` dava 100; iterar perto de 2**63 pedia toda a memória | range_len_overflow, range_index_edges, range_iter_edges |
| strings | errado/crash | `"abcd" * 2**62` era ""; `"ab".repeat(2**32+1)` escrevia fora do buffer | mul_repeat_huge, str_huge_ops |
| struct | crash (UB) | `999999999999i` estourava um int | struct_huge_count |
| strings | crash/hang | `"%300d" % 5` (stack-buffer-overflow); `"%2000000000d"` não acabava | str_format_width_mid, str_format_huge_width |
| reentrância | crash | `list.remove(x)` com `__eq__` que esvazia a lista: memmove com tamanho negativo | reent_eq_mutates_during_remove |
| memória | crash | 20000 geradores vivos com limite de endereços; qualquer alocação falhada escrevia em nullptr | gen_many_alive, rec_deep_free |
| reentrância | errado | `2 in [A(2)]` era False (o `__eq__` da instância nunca era chamado) | reent_eq_mutates_during_in, reent_eq_mutates_during_count |
| geradores | errado | um gerador que levantou levantava outra vez no `next()` seguinte | gen_raise_inside |
| strings | errado | `"%s %" % (1,)` era `'1 '`, `"%z" % 1` copiava `%z` | str_percent_mismatch, str_format_bad_spec |
| ficheiros | errado | ficheiro fechado / `write(5)` / directório davam RuntimeError | file_write_wrong_type, file_open_dir |
| reentrância (ASAN) | crash | 15 casos: código de script chamado de um nativo (`__eq__`, `__repr__`, `__hash__`, operadores, chave de sort) esgotava o stack C | rec_* |
| reentrância (ASAN) | crash | `__eq__` de uma chave que faz crescer o set/dict a procurar: heap-use-after-free | reent_eq_mutates_set, reent_eq_mutates_dict_lookup |
| tamanhos 2^31 (gerado) | crash | `'ab'.center(2**31 - 1)` (e ljust, rjust, zfill): malloc de 2 GB sem verificação | generated/rt_center_2147483647 ... |
| int64 (gerado) | errado | `1 << 63`, `3 << 62`, `INT64_MAX << 1` davam a volta em silêncio | generated/int_op_shl |
| int64 (gerado) | errado | `float(2**63 - 2) == 2**63 - 2` era True (o int passava por double); também `<`, `<=`, sort | int_float_compare_exact, generated/int_unary_builtins |
| lixo em `.zbc` | crash | 612 de 45114 ficheiros (bytes trocados, cortes, campos de 4 bytes a 0/-1/2^31): um comprimento lido do ficheiro alocava antes de ser comparado com o tamanho | tests/crazy/zbc/flip.py |

| lixo em `.zbc` | crash | com o carregador já limitado, 730 ficheiros estragados ainda carregavam e as instruções lixo davam crash ao correr: CRC-32 no fim do ficheiro (bytecode 2.25), erro antes de ler | tests/crazy/zbc/flip.py (45162 variantes, 0 falhas) |
| embedding | crash | um destrutor nativo que chama a VM durante a coleta: use-after-free (a VM corria com o heap meio varrido); agora a chamada é recusada (stderr, nil) | test_embedding: test_host_misuse |
| fuzz_zen (UBSan) | UB / errado | `hash()` de um float convertia para int64 antes de ver o intervalo (`hash(inf)`, `{1e300: 1}`); floats entre 9.2e18 e 2**63 iguais a um int tinham outro hash (a chave não era encontrada) | nan_inf_hash |
| gate 20000/10000 (mutantes) | errado | `type()`, `repr()`, `all()`, `any()`, `callable()`, `hash()` sem argumento devolviam um valor (liam o registo onde estaria o argumento); `bin/hex/oct/enumerate()` davam RuntimeError e `min()/max()` ValueError | gerador: arity_* (todas as funções nativas com 0 e 5 argumentos) |
| gate 20000/10000 (mutantes) | classe errada | `5[1:2]` dava "RuntimeError: slice not supported"; agora TypeError como `5[0]` | gerador: subscript_int |

### gate.sh 20000 10000 (início 20261207)
20000 programas: 1 achado, um defeito do gerador (o programa base falha no CPython). 10000 mutantes (6215 em que o
CPython levanta): 12 achados, todos corrigidos acima.

### Fuzzers (1 hora cada, ASAN+UBSan, GC stress)
| alvo | entradas | resultado |
|---|---|---|
| fuzz_zbc (novo) | 1 868 112 | nenhum crash |
| fuzz_embedding | 433 813 | nenhum crash |
| fuzz_zen | 1 515 546 (+ a primeira corrida) | UB no hash de floats (corrigido); 4 timeouts que não são bugs: ciclos infinitos criados pela mutação (`i = i + 0`, incremento cortado) |

### O que fica documentado (não são bugs)
- Recursão dentro de um gerador: o gerador tem uma pilha de 256 registos, RecursionError perto de 60 níveis.
- Apagar chaves de um dict durante um `for` é permitido; um `__eq__` de uma chave que muda o dict a meio de uma procura
  dá RuntimeError (o CPython recomeça a procura).
- Um `.zbc` feito à mão com o CRC certo é aceite: a VM não verifica as instruções.
- Falta de memória é fatal: "MemoryError: out of memory" e saída com código 1.
- O bug conhecido "recursive `__eq__` reports line 0": coberto por rec_eq_line e exc_line_number, certo em todos os
  modos.

## Secção 2: o coletor medido em frames

Tabelas com `run.py --session times --jobs 1`, a máquina parada (média de carga de 1 minuto abaixo de 1.0 antes de
cada corrida; o valor está no log ao lado de cada tabela). "GC med" é a mediana dos frames em que houve coleta.

| jogo | T0 (b4beb74) mediana / p99 / pior / >16.7 ms / GC med | T1 vtable | T2 tabela de strings |
|---|---|---|---|
| city | 0.012 / 14.71 / 29.10 / **68** / 8.53 | 0.011 / 13.81 / 28.53 / **31** / 7.77 | 0.011 / 13.16 / 27.45 / **19** / 7.39 |
| fighting | 0.132 / 2.51 / 2.85 / 0 / 2.35 | 0.134 / 2.46 / 2.80 / 0 / 2.26 | 0.134 / 2.40 / 3.17 / 0 / 2.18 |
| roguelike | 0.087 / 1.89 / 4.37 / 0 / 1.67 | 0.086 / 1.78 / 3.26 / 0 / 1.52 | 0.086 / 1.71 / 3.00 / 0 / 1.44 |
| strategy | 1.672 / 11.40 / 15.37 / 0 / 11.34 | 1.700 / 11.20 / 13.63 / 0 / 11.11 | 1.695 / 11.18 / 13.48 / 0 / 11.00 |
| prisma-tank/batalha | 1.519 / 8.11 / 12.02 / 0 / 8.26 | 1.510 / 7.84 / 8.22 / 0 / 7.32 | 1.503 / 7.73 / 8.24 / 0 / 7.29 |
| prisma-shoter/arena | 0.884 / 5.80 / 7.73 / 0 / 5.68 | 0.881 / 5.73 / 6.52 / 0 / 5.60 | 0.883 / 5.67 / 6.51 / 0 / 5.48 |
| prisma-strike/m1 | 0.567 / 0.80 / 20.19 / 4 / 23.24 | 0.563 / 0.79 / 19.63 / 4 / 19.57 | 0.572 / 0.80 / 19.46 / 4 / 19.07 |

- **Passo 1, vtable:** cada classe guarda a lista das entradas da vtable que foram escritas; a marcação só percorre
  essas (antes percorria a vtable inteira, do tamanho de todos os seletores do programa, em cada classe). Sítios de
  escrita: `ClassBuilder::method` (2), `ClassBuilder::end` (herança), `bind_iterator_selector`, `OP_SETFIELD` num
  método de classe, `OP_CLASSFLATTEN`, e o carregador `.zbc` (`read_class`). A build de stress verifica depois de cada
  coleta que todo o objeto numa entrada da vtable está marcado e aborta com o nome da classe. Instruções da cidade
  9.34 G -> 8.70 G.
- **Passo 2, tabela de strings:** era reconstruída do zero em cada coleta; agora o sweep tira cada string morta
  (backward-shift, sem tombstones). Cidade 8.70 G -> 8.54 G.

- **Passo 3, limiar:** medido com `run.py --gc-factor` / `--gc-floor` (tabelas no log). Cada alternativa piora um
  jogo: fator 1.5 leva a cidade de 19 para 39 frames acima de 16.7 ms; fator 3 ou piso de 16 MB levam a estratégia de
  0 para 111 e o strike a 35 ms. Fica `max(2 x vivo, 4 MB)`, sem mudança de código.
- **Passo 4, para onde vão os bytes:** contadores temporários por sítio de alocação na cidade (não gravados): 83% dos
  4.46 GB eram geradores (cada expressão geradora é uma fiber com 256 registos e 256 frames, 18.5 KB, só libertada na
  coleta seguinte); o tuplo de ~190 bytes (40 + 128 do primeiro crescimento para 8 posições) é 17%. Um gerador que
  terminou liberta agora a pilha e os frames logo ali (`VM::execute`, só fibers marcadas como gerador). Coletas da
  cidade 1060 -> 196, instruções 8.54 G -> 7.48 G. O tuplo não mudou.

| jogo | T4 mediana / p99 / pior / >16.7 ms / GC med |
|---|---|
| city | 0.011 / 9.69 / 24.54 / **15** / 7.74 |
| fighting | 0.133 / 2.39 / 2.70 / 0 / 2.17 |
| roguelike | 0.088 / 2.29 / 2.83 / 0 / 2.14 |
| strategy | 1.694 / 11.15 / 12.93 / 0 / 11.09 |
| prisma-tank/batalha | 1.515 / 7.76 / 8.21 / 0 / 7.29 |
| prisma-shoter/arena | 0.893 / 5.68 / 6.54 / 0 / 5.45 |
| prisma-strike/m1 | 0.574 / 0.81 / 19.46 / 4 / 19.52 |

Do início ao fim da secção: cidade 68 -> 15 frames acima de 16.7 ms, p99 14.7 -> 9.7 ms, instruções 9.34 G -> 7.48 G
(-20%); batalha pior frame 12.0 -> 8.2 ms; strike pior coleta 23.2 -> 19.5 ms.

**O que fica acima de 16.7 ms:** os 15 frames da cidade são exatamente os frames de gravação (de 500 em 500 a partir do
4000): to_dict x3, json.dumps x3, json.loads e uma cidade nova inteira enquanto a velha ainda está viva, cerca do dobro
do heap vivo num só frame, 2 a 3 coletas de ~7 ms. Os 4 do strike são uma coleta de um heap de 173 MB (19 ms). Nenhum
dos dois desce abaixo de 16.7 ms sem marcar mais depressa por MB vivo ou sem um coletor que divida o trabalho
(incremental, fora desta tarefa); o limiar não ajuda (passo 3).

**Cidade contra o gémeo Lua** (`run_twins.py --frames 20000`, máquina parada):

| árvore | zen/lua |
|---|---|
| J36 (número dado na altura) | 2.13x |
| main bad91d1, hoje | 1.32x |
| b4beb74, antes da secção 2 | 1.10x |
| a1325e2, passos 1-3 | 1.07-1.10x |

O 2.13x não se reproduz em main hoje. As secções 0/1 tiraram 16% (caminho rápido de inteiros em `node_has_key` e a
comparação de objetos fora de linha nas procuras em dicionários); os passos do coletor ~1% (o gémeo não tem motor e o
heap é pequeno). **Número novo: 1.07-1.10x.**

## Portões finais (em ddaa6d6)

| portão | resultado |
|---|---|
| `gate.sh` seeds por defeito | 0 encontrados (2000 programas + 1000 mutantes) |
| `gate.sh` `GATE_START=700000` | 0 encontrados |
| corpora | prisma3d 201/201; packs 720/720 (18 saltados) |
| `tools/diff_cpython.py` | 1489 iguais, 82 diferentes (J36: 1484 e 84) |
| fakeengine, 50 cenas | 50/50 |
| suites release / bytecode / stress / ASAN | 270/270 cada (em ef8f346) |
| tests/crazy release, .zbc, ASAN, pilha 1 MB, stress | 211/211 cada; gerados 299/299 (release e stress) |
| speed gate contra main | pior +0.65% |
| **por correr** (interrompido por reinício do PC) | fakeengine `--zbc`, `--own`, no binário de stress; speed gate contra ee87e0e; duas sessões de 1 000 000 de frames. Comando: `/home/djoker/.claude/jobs/951ea009/tmp/final.sh` (resultado em `final.txt`) |
