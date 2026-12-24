# J53: quanto custa o zen avisar no overflow de 64 bits   (Opus, 2026-12-20)

**Porquê.** `+ - *` dão a volta sem aviso (`docs/zenpy_python_compat.md`, ~linha 165). Na J52 foi a única causa de
números errados sem erro: 6 dos 18 programas do TheAlgorithms que ainda diferem
(`tests/manual/thealgorithms/FINDINGS.md`). A prioridade do zenpy é a velocidade, por isso **o utilizador só decide
depois de ver números**. Esta tarefa é só medir: **não fica nada mudado no código**.

## O que medir
Em caso de overflow, `OverflowError` (como já fazem `//`, `divmod`, `<<`). Big integers estão fora.

- **V1:** só `*` (todos os caminhos: `OP_MUL`, `OP_MULK`, `OP_MULI`, superinstruções e atalhos com tipo inferido).
- **V2:** `+ - *` (incluindo `ADDI/ADDK/SUBK/RSUBK`, `+=`, contadores; o `FORLOOP` não precisa se não puder transbordar:
  justifica).

Para cada uma, contra o `main` 45e63c1:
1. instruções (`perf stat`) em `tools/speed_gate.sh` (lê o script; confirma que a base é a mesma configuração clang);
2. instruções e tempo em 3 ciclos pequenos pesados em inteiros (multiplicar, somar, um gerador congruente/hash);
3. tamanho do binário;
4. **quem depende hoje do wrap:** correr `run_tests.sh` uma vez e procurar em `tests/`, `bench/` e exemplos os
   programas que passam a dar erro (hashes e geradores aleatórios são os suspeitos).

A carga da máquina é variável: decide pelas instruções; o tempo só serve de confirmação (diz a carga quando mediste).

## Regras
- Só o `build-release` (clang, Ninja): `nice -n 19 ninja -C build-release -j2 bin/zen`. **Nunca criar pastas `build-*`.**
  Binários antigos copiados para dentro de `build-release/bin/`.
- A máquina é partilhada: antes de compilar ou medir, ver `pgrep -af "ninja|cc1plus|cmake --build"`. Se houver outro
  build, esperar (ciclos com limite, no máximo 30 min no total; depois disso segue com `-j1`).
- Programas de teste com teto de memória (`ulimit -v`) e `timeout`.
- `build-release/bin/zen.45e63c1` está a ser usado por outra tarefa (J54): não mexer.
- Sem commits, sem push, sem janelas.
- No fim: guardar as duas alterações em `tarefas/J53_V1.patch` e `tarefas/J53_V2.patch`, repor `libzen/` como estava
  e recompilar o `bin/zen`. Confirmar com `git status`.

## Entrega
Tabela de números no fim deste ficheiro (secção "Resultados"), a lista do que depende do wrap e uma recomendação curta.

## Resultados   (2026-12-20)

**Como foi medido.** `perf` não serve hoje: depois do reinício o kernel tem `perf_event_paranoid = 4` e não há sudo.
As instruções são o `I refs` do valgrind cachegrind (`--cache-sim=no`: instruções de utilizador executadas, exatas e
repetíveis, uma corrida chega); o valgrind veio do `.deb` do Ubuntu extraído no scratchpad, sem instalar nada. Mesmos 30
programas e mesma pasta de trabalho de cada um que o `tools/speed_gate.sh`. O próprio script não foi corrido: usa
`build_release` com `-j4` e o perf, contra as regras desta tarefa; a base e as variantes são do `build-release` (clang
18, Ninja, `-O3 -DNDEBUG`, a mesma configuração clang que o `build_release`). A base recompilada de `45e63c1` saiu
igual byte a byte ao `bin/zen` (e ao `zen.45e63c1`). Binários: `build-release/bin/zen.j53base`, `zen.j53v1`, `zen.j53v2`.
Tempo = mínimo de 5 corridas (user+sys), os três binários alternados. **O tempo não é fiável:** carga de 5 a 13 em
12 núcleos (outros builds da máquina); `alloc.py` +6,5 % e `pack_field.py` +29 % com as mesmas instruções mostram
ruído de ±10 %. Decide-se pelas instruções.

Programas e script: `tarefas/J53_bench/` (`mul.py`, `add.py`, `lcg.py`, `measure.py`, `wrap_users.py`); números
completos em `tarefas/J53_bench/gate_result.txt`. Patches: `tarefas/J53_V1.patch`, `tarefas/J53_V2.patch` (os dois
aplicam-se sobre `45e63c1`).

**Implementação medida.** `__builtin_{mul,add,sub}_overflow` (no x86 é a flag OF: `imul`/`add` + `jo`), o erro fora
de linha (`RT_ERROR("OverflowError: %lld * %lld does not fit in a 64-bit integer")`). V1: `MUL` (int e bool),
`MULI`, `MULK`, `GETFIELD_MUL`, produto do `FIELD_MULADD`. V2: V1 + `ADD`/`SUB` (também `+=`/`-=`, que são o mesmo
handler), `ADDI`, `SUBI`, `ADDK`, `SUBK`, `RSUBK`, `GETFIELD_SUB`, soma do `FIELD_MULADD` e o `STRADD` morto (que
tinha um `+` com sinal, UB). Sem dobragem de constantes no compilador (`3 * 4` é `MULI` em tempo de execução), por isso
não há nada a mudar no `compiler.cpp`.
**`FORLOOP` não precisa:** o `FORPREP` calcula o número exato de voltas em `uint64_t`; o `FORLOOP` só soma o passo
quando ainda falta uma volta, e o valor seguinte é então um elemento do `range`, que está entre `start` e `stop`, os
dois inteiros de 64 bits. Não pode sair de 64 bits.
Custo por operação: **2 instruções** (o `jo` e uma cópia de um operando, que o erro mostra). Medido: 160 M a mais
para 80 M multiplicações no `mul.py`, 440 M para 220 M somas/subtrações no `add.py`.

| programa | instruções base | V1 só `*` | V2 `+ - *` | tempo base (s) | V1 | V2 |
|---|---:|---:|---:|---:|---:|---:|
| J53 mul.py (MUL, MULI, MULK) | 4 562 630 979 | +3,51 % | +4,38 % | 0,320 | +1,2 % | +0,4 % |
| J53 add.py (ADD, SUB, ADDI, SUBI, ADDK, `+=`, `-=`) | 7 362 715 305 | +0,00 % | +5,98 % | 0,510 | +0,3 % | +2,9 % |
| J53 lcg.py (LCG, FNV, hash polinomial) | 5 338 150 521 | +0,91 % | +1,82 % | 0,433 | +2,1 % | +1,3 % |
| bench/py/alloc.py | 4 150 778 367 | -0,00 % | +0,41 % | 0,640 | +6,5 % | +9,9 % |
| bench/py/calls.py | 6 307 744 298 | -0,00 % | +1,04 % | 0,518 | +1,7 % | -2,2 % |
| bench/py/closures.py | 3 718 861 439 | +0,05 % | +0,65 % | 0,334 | +3,8 % | +3,3 % |
| bench/py/game_frame.py | 7 256 106 038 | +0,00 % | +0,01 % | 0,907 | -3,0 % | -1,3 % |
| bench/py/loops.py | 6 462 519 500 | +0,62 % | +1,86 % | 0,933 | -2,2 % | -6,3 % |
| bench/py/objects.py | 4 099 684 737 | +0,00 % | +0,59 % | 0,458 | +3,2 % | +5,0 % |
| bench/py/pack_field.py | 6 017 092 725 | +0,17 % | +0,61 % | 0,693 | +11,6 % | +29,0 % |
| bench/py/pack_tiles.py | 4 943 685 610 | +0,41 % | +0,60 % | 0,723 | -4,8 % | -6,6 % |
| bench/py/strings.py | 2 913 873 191 | -0,08 % | -0,00 % | 0,539 | +11,1 % | +4,5 % |
| bench/py/tables.py | 3 146 122 145 | +0,18 % | +0,49 % | 0,674 | -5,3 % | -2,7 % |
| cross_lang_bench fib.py | 1 393 549 512 | +0,00 % | +1,11 % | 0,161 | -3,6 % | +3,5 % |
| cross_lang_bench for_loop.py | 997 527 031 | +0,00 % | +2,00 % | 0,098 | -3,5 % | +0,1 % |
| cross_lang_bench for_loop_local.py | 497 555 127 | -0,00 % | **+4,02 %** | 0,049 | +4,9 % | -3,6 % |
| cross_lang_bench method_call.py | 1 174 304 835 | -0,00 % | +0,20 % | 0,139 | +3,5 % | +9,7 % |
| cross_lang_bench binary_trees.py | 1 453 167 945 | -0,00 % | +0,45 % | 0,336 | +6,9 % | -7,1 % |
| microbench call_base.py | 287 521 775 | +0,00 % | +3,48 % | 0,039 | -3,2 % | +2,5 % |
| microbench call_f0.py | 1 332 549 492 | -0,00 % | +0,75 % | 0,156 | -2,5 % | -1,4 % |
| microbench call_f3.py | 1 532 579 327 | -0,00 % | +0,65 % | 0,167 | +9,7 % | +12,6 % |
| microbench call_fbig.py | 1 677 736 582 | +0,00 % | +0,60 % | 0,192 | -1,0 % | -0,5 % |
| microbench call_m_typed.py | 1 242 616 200 | +0,00 % | +0,80 % | 0,150 | -1,2 % | +4,4 % |
| microbench call_m_dyn.py | 1 657 637 780 | +0,00 % | +0,60 % | 0,169 | -0,5 % | -3,7 % |
| microbench call_m_void.py | 1 502 632 987 | -0,00 % | +1,33 % | 0,170 | +10,0 % | -1,9 % |
| microbench typedparam.py | 627 738 733 | -0,00 % | +1,91 % | 0,065 | +11,9 % | +6,7 % |
| microbench selffield.py | 937 669 954 | +0,00 % | +3,20 % | 0,087 | -4,4 % | +3,8 % |
| microbench foreach.py | 711 775 224 | +0,00 % | +0,56 % | 0,070 | -4,1 % | -3,8 % |
| microbench foreach_dict.py | 1 907 728 916 | +0,00 % | +2,10 % | 0,180 | -4,1 % | -6,7 % |
| microbench forrange.py | 312 543 852 | -0,00 % | +3,20 % | 0,040 | -0,2 % | +3,2 % |
| microbench forrange_empty.py | 602 512 761 | +0,00 % | -0,00 % | 0,102 | -0,2 % | -1,3 % |
| microbench vec_math.py | 1 702 668 206 | +0,00 % | +0,00 % | 0,218 | -9,1 % | -8,6 % |
| microbench vec_math_class.py | 14 475 827 477 | -0,00 % | +0,03 % | 1,397 | +6,6 % | +5,2 % |
| **30 programas do speed gate** | | **média geom. +0,04 %, pior +0,62 %** | **média geom. +1,10 %, pior +4,02 %** | | ruído | ruído |
| **binário (`.text`)** | 1 027 940 B | +704 B (+0,07 %) | +1 912 B (+0,19 %) | | | |

O ficheiro `zen` tem 1 158 640 B nos três (o `.text` cresce dentro do alinhamento de página).

### O que depende hoje do wrap
`run_tests.sh` uma vez com o V2 (360/361) e `wrap_users.py` (base contra V2, sem display) sobre `bench/`, `gui/`,
`tests/crazy`, `tests/diff`, `tests/fuzz`, `tests/modules`, `tests/errors` e `tests/manual/*` (894 programas); mais o
TheAlgorithms (`run.py --stubs`) nos 560 ficheiros SAME/DIFF_OUT de `results-2026-12-19-stubs.tsv`. As outras
diferenças do `wrap_users` eram só tempos impressos (bench) e dois testes perto do timeout de 20 s com a carga (o
`globals_65536.py` e o `str_format_precision_huge.py` correm com os dois binários, 15 a 26 s).

| programa | V1 | V2 | o que é |
|---|---|---|---|
| `tests/manual/natural/ecosystem.py` (app real do `run_real_apps.sh`) | **parte** | **parte** | `fingerprint()`: `h = (h * 1000003 + part) % (1 << 61)`. Hoje dá o mesmo valor que o CPython **graças ao wrap**: o módulo é uma potência de 2, que divide 2^64. Com V1/V2: OverflowError na linha 608 |
| `tests/54_addi_subi_peephole.py` | ok | **falha** | testa de propósito `big + 1 == big + one` (o wrap do `ADDI` igual ao do `ADD`) |
| `tests/crazy/generated/int_op_mul.py` | muda | muda | `.out` gravado com o wrap (linha 66); passaria a `OverflowError` |
| `tests/crazy/generated/int_op_add.py`, `int_op_sub.py` | ok | muda | idem (linhas 42/66/84-88 e 22/43-44) |
| `tests/diff/01_numbers.py` | muda | muda | `big * big` com `big = 2**40` (hoje 0, CPython 2^80: já diferia) |
| `tests/diff/10_misc_semantics.py` | muda | muda | `10**18 * 10` (já diferia do CPython) |
| TheAlgorithms `maths/pi_generator`, `maths/sylvester_sequence`, `matrix/nth_fibonacci_using_matrix_exponentiation`, `project_euler/057`, `065` | erro | erro | eram DIFF_OUT (números errados calados); passam a OverflowError. Todos são `*`: o V1 chega |
| TheAlgorithms `project_euler/063` | igual | igual | é `**`, que já passa a float no overflow: não é `+ - *` |
| os 542 SAME do TheAlgorithms | iguais | iguais | nenhum passa a dar erro |

Nenhum programa de `bench/` nem de `gui/` depende do wrap. Hashes e geradores com máscara (`& 0xFFFFFFFF`) ou módulo
pequeno (`% 1000000007`, `% 2147483648`) não transbordam e não mudam (é o caso do `strategy.py`, que já foi escrito
assim na J47).

**Fora destas variantes (ficam a dar a volta mesmo com V2):** `-x` com `x = -2**63` (`OP_NEG`), `sum()`
(`builtin_base.cpp`, `+` com sinal: UB em C++), `abs(-2**63)`. O `math.prod`, `**`, `//`, `divmod` e `<<` já avisam.

**Bug encontrado de passagem (já existia):** a linha do traceback na frame de cima é a da instrução **anterior**
(`trace_text` em `builtin_exceptions.cpp` usa `ip - 1` também para a frame que falhou; só as frames que chamam é que
estão uma à frente). `def f(x, z):\n y = 1\n return x // z` diz "line 2"; com o erro na primeira instrução da função
diz "line 0". Não foi mexido.

### Recomendação
**V1 (só `*`).** Custa zero no speed gate (média +0,04 %, pior +0,62 %, ruído de layout), +3,5 % só num ciclo que é só
multiplicações, e apanha **todos** os 5 casos de números errados calados do TheAlgorithms (o 6.º é `**`). O V2 custa
+1,1 % em média e até +4 % nos ciclos simples (`i = i + 1`, contadores), para apanhar somas que na prática quase só
transbordam depois de um `*` (que o V1 já trava). O preço do V1: o `fingerprint()` do `ecosystem.py` tem de passar a
máscara/módulo pequeno (ou `& ((1 << 61) - 1)` antes de multiplicar), e regravar `int_op_mul.out` e os dois
`tests/diff`. Hashes que querem aritmética módulo 2^64 deixam de se poder escrever com `*`: documentar no
`zenpy_python_compat.md` (usar `& 0xFFFFFFFF` com multiplicadores de 32 bits, como o FNV-1a de 32 bits).

### Adotado (2026-12-24)
**V1**, com `mul_overflow_i64`/`mul_overflow_u64` em `common.h` (builtin no gcc/clang, `_mul128`/`__mulh` no MSVC, C++ simples
no resto; 5 000 841 pares comparados entre a versão simples e o builtin, 0 diferentes). `fingerprint()` do `ecosystem.py` com
módulo `2147483647`, igual no CPython; `int_op_mul.out` regravado (485 linhas: o valor do CPython quando cabe em 64 bits,
`OverflowError` quando não); `tests/233_mul_overflow.py`. `+` e `-` continuam a dar a volta.
