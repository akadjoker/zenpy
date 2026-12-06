# zen contra CPython e Lua

Os mesmos programas em `bench/py/` (corridos pelo `zen` e pelo `python3`) e em `bench/lua/`. Cada um escreve um valor
de controlo que tem de ser igual nos três (a coluna `check`).

    bench/run_vs.sh build_release/bin/zen      # melhor de 5; recusa medir com carga 4 ou mais

Correr de novo depois de uma mudança na VM ou no compilador e comparar com esta tabela.

## 2026-12-05, ramo `j24-bateria` (VM e compilador de `3ce15ae`)

`zen` release (clang), Lua 5.4.8, CPython 3.12.3, 12 núcleos. Duas passagens seguidas, carga 1,9 a 2,9 (outra sessão
tinha um benchmark de um só processo a correr na máquina); as duas diferem menos de 2% no `zen` e até 7% no Lua
(`objects`). A tabela é a segunda passagem. Memória: o máximo residente do processo (o `VmHWM`), pelo `/usr/bin/time`.

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.161 | 1.523 | 0.878 | 0.76 | 1.32 | 84.8 | 29.0 | 42.5 | same |
| calls | 0.446 | 1.808 | 0.409 | 0.25 | 1.09 | 4.8 | 9.1 | 2.3 | same |
| closures | 0.379 | 0.867 | 0.343 | 0.44 | 1.10 | 21.7 | 9.3 | 2.3 | same |
| loops | 0.819 | 3.311 | 0.670 | 0.25 | 1.22 | 4.8 | 9.0 | 2.4 | same |
| objects | 0.334 | 1.211 | 0.636 | 0.28 | 0.53 | 5.0 | 9.3 | 2.5 | same |
| pack_field | 0.660 | 1.324 | 0.485 | 0.50 | 1.36 | 14.0 | 10.1 | 2.8 | same |
| pack_tiles | 0.576 | 1.816 | 0.397 | 0.32 | 1.45 | 12.9 | 9.6 | 2.5 | same |
| strings | 1.020 | 0.435 | 0.690 | 2.34 | 1.48 | 37.1 | 22.8 | 10.2 | same |
| tables | 0.469 | 1.254 | 0.999 | 0.37 | 0.47 | 34.0 | 19.3 | 11.5 | same |

Resumo: o `zen` é 2 a 4 vezes mais rápido do que o CPython, menos nas strings (2,3 vezes mais lento). Contra o Lua
ganha nos objectos (0,53) e nas listas e dicts (0,47) e perde nos outros sete (1,09 a 1,48). Em memória gasta mais do
que o Lua em todos (de 2 a 9 vezes).

`loops`, `calls`, `closures`, `objects`, `tables`, `strings` e `alloc` são programas escritos para isto; `pack_field`
vem do `vfx.py` do pack vfx (o campo de luz pintado em níveis) e `pack_tiles` do `dungeon_tiles.py` do pack dungeon
(os mosaicos pixel a pixel, com ruído).

## Os scripts dos packs mais pesados, com o `anim` trocado por um falso

Cópias dos scripts, sem mudar uma linha, importadas por um programa à parte que faz de `a` (imagens que são listas,
ruído em Python); corridas dentro de `bwrap`. Não há versão Lua (são 1164 e 714 linhas). Melhor de 5.

| cópia | o que corre | zen s | python s | zen/python | zen MB | python MB | saída |
|---|---|---:|---:|---:|---:|---:|---|
| `dungeon/scripts/dungeon_tiles.py` | os 160 mosaicos, 4 vezes | 2.316 | 4.023 | 0.58 | 18.8 | 17.0 | igual |
| `vfx/scripts/vfx.py` | disco, anel, cápsulas, estrela, crescente e níveis, 120 imagens | 0.647 | 1.269 | 0.51 | 14.0 | 12.7 | igual |

Estes dois são dos que têm mais ciclos encaixados nos packs; os outros do topo (`title.py` e `ui.py` do toad-toss)
passam o tempo em `a.tool`, que é do animator, e não se medem sem ele.

## `benchmark_vs_python.py`

Não aceita ficheiros: tem sete testes fixos. Corrido a partir de `build_release/` (para o `./bin/zen` ser o release):

| teste | python s | zen s | zen/python |
|---|---:|---:|---:|
| small_strings | 0.0003 | 0.0001 | 0.25 |
| string_concat | 0.0000 | 0.0000 | 0.83 |
| dict_small_keys | 0.0001 | 0.0001 | 0.85 |
| string_methods | 0.0001 | 0.0002 | 1.35 |
| array_strings | erro no CPython (`.push`) | | |
| string_interning | 0.0003 | 0.0001 | 0.39 |
| gc_pressure_strings | 0.0003 | 0.0016 | 4.60 |

São tempos de décimas de milissegundo: não servem para ver regressões (`bugs.md` 92).

## Onde está a diferença para o Lua

Construções soltas, 2 milhões de voltas (as três últimas 300 mil ou menos), melhor de 3, em ms:

| construção | zen | lua |
|---|---:|---:|
| ciclo vazio | 6 | 5 |
| `s = s + 1` | 7 | 7 |
| `(s + i * 7) % 1000003` | 22 | 17 |
| `int(math.floor(x))` (Lua `math.floor`) | 89 | 60 |
| `math.floor(x)` | 70 | 61 |
| `max(0, min(4, i))` | 162 | 134 |
| `math.sqrt(x)` | 64 | 51 |
| chamada com 2 argumentos | 34 | 32 |
| `[x, x, x]` | 116 | 137 |
| árvores pequenas (profundidade 12, 40 vezes) | 43 | 52 |
| dict de 3 chaves com uma lista dentro, 150 mil | 63 | 28 |
| `"n" + str(i)`, 300 mil | 63 | 54 |
| `"item" + "x"` em variáveis, 300 mil | 15 | 9 |
| `str(i % 1000)`, 300 mil | 32 | 46 |

`"item" + str(i % 1000) + ";"` guardado numa lista, 800 mil vezes: zen 0,34 s e 109 MB; Lua 0,21 s e 19 MB.

No `strings`, por partes (16 voltas, ms; zen / Lua / CPython): construir as partes 457 / 137 / 148; `join` 36 / 16 / 7;
`split` 156 / 104 / 25; contar num dict 40 / 44 / 71; `acc += "x"` 24 / 114 / 13; `upper` e `count` 28 / 67 / 4;
f-string 217 / 174 / 103; `join` e `replace` 47 / 55 / 6; fatias 17 / 27 / 36.

No `alloc`, por partes (ms; zen / Lua): árvore que fica (profundidade 16) 25 / 24; árvores que morrem 770 / 650;
300 mil dicts com um nome e uma lista 337 / 220.

## Tamanhos (bytes)

| | binário sem símbolos | bibliotecas partilhadas além do próprio | o resto |
|---|---:|---|---|
| `zen` (release) | 921 344 (1 011 224 com símbolos) | libstdc++ 2 592 224, libgcc_s 183 024, libm 952 616, libc 2 129 424, ld 236 616 | nada |
| `lua` 5.4.8 | 280 800 | libm, libc, ld | nada |
| `python3.12` | 8 025 024 | libm, libc, ld, libz 113 000, libexpat 190 728 | `/usr/lib/python3.12`: 51 868 243 (sem `__pycache__`) |

`zen` com as suas bibliotecas: 7,0 MB; `lua`: 3,6 MB; `python3`: 11,6 MB mais 52 MB de biblioteca padrão.

## J30 (2026-12-05): strings

`bench/run_vs.sh build_release/bin/zen` no commit `709ad1b` (strings, pontos 1 a 5 da J30; operandos constantes e GC
ainda por fazer). Mesma máquina, Lua 5.4.8, Python 3.12.3, melhor de 5.

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.283 | 1.614 | 1.050 | 0.79 | 1.22 | 84.1 | 29.1 | 42.4 | same |
| calls | 0.463 | 1.838 | 0.424 | 0.25 | 1.09 | 4.8 | 9.2 | 2.3 | same |
| closures | 0.405 | 0.932 | 0.354 | 0.43 | 1.14 | 21.7 | 9.3 | 2.3 | same |
| loops | 0.833 | 3.505 | 0.685 | 0.24 | 1.22 | 4.8 | 9.0 | 2.4 | same |
| objects | 0.334 | 1.236 | 0.634 | 0.27 | 0.53 | 5.0 | 9.3 | 2.4 | same |
| pack_field | 0.667 | 1.345 | 0.496 | 0.50 | 1.34 | 14.0 | 10.1 | 2.7 | same |
| pack_tiles | 0.580 | 1.870 | 0.413 | 0.31 | 1.40 | 12.9 | 9.6 | 2.5 | same |
| strings | 0.396 | 0.454 | 0.712 | 0.87 | 0.56 | 29.0 | 22.8 | 10.2 | same |
| tables | 0.502 | 1.467 | 1.022 | 0.34 | 0.49 | 34.9 | 19.3 | 11.5 | same |

## J30 (2026-12-05): operandos constantes

`bench/run_vs.sh build_release/bin/zen` no commit `ac579b7` (secção 1 da J30; GC e builtins ainda por fazer). Mesma
máquina, Lua 5.4.8, Python 3.12.3, melhor de 5, load 2,4.

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.162 | 1.550 | 0.932 | 0.75 | 1.25 | 95.6 | 29.0 | 42.3 | same |
| calls | 0.445 | 1.807 | 0.415 | 0.25 | 1.07 | 4.8 | 9.0 | 2.2 | same |
| closures | 0.360 | 0.896 | 0.347 | 0.40 | 1.04 | 21.7 | 9.2 | 2.2 | same |
| loops | 0.673 | 3.360 | 0.687 | 0.20 | 0.98 | 4.8 | 8.9 | 2.3 | same |
| objects | 0.341 | 1.235 | 0.660 | 0.28 | 0.52 | 5.0 | 9.2 | 2.5 | same |
| pack_field | 0.644 | 1.347 | 0.487 | 0.48 | 1.32 | 14.0 | 10.0 | 2.8 | same |
| pack_tiles | 0.532 | 1.845 | 0.406 | 0.29 | 1.31 | 12.9 | 9.5 | 2.5 | same |
| strings | 0.373 | 0.444 | 0.705 | 0.84 | 0.53 | 29.0 | 22.7 | 10.1 | same |
| tables | 0.362 | 1.310 | 1.005 | 0.28 | 0.36 | 25.6 | 19.2 | 11.6 | same |

## J30 (2026-12-06): fim da tarefa

`bench/run_vs.sh build_release/bin/zen` no commit `f0ef035` (constantes, GC, strings; mínimo do GC a 4 MB). Mesma
máquina, Lua 5.4.8, Python 3.12.3, melhor de 5, load 3 no fim (alta: o `alloc` de todos sai mais lento).

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.336 | 1.839 | 1.097 | 0.73 | 1.22 | 95.0 | 28.9 | 42.5 | same |
| calls | 0.452 | 1.859 | 0.411 | 0.24 | 1.10 | 4.7 | 9.0 | 2.2 | same |
| closures | 0.331 | 0.897 | 0.353 | 0.37 | 0.94 | 12.3 | 9.1 | 2.2 | same |
| loops | 0.681 | 3.345 | 0.684 | 0.20 | 1.00 | 4.7 | 8.9 | 2.3 | same |
| objects | 0.326 | 1.258 | 0.689 | 0.26 | 0.47 | 5.0 | 9.1 | 2.4 | same |
| pack_field | 0.608 | 1.337 | 0.487 | 0.45 | 1.25 | 8.9 | 9.8 | 2.6 | same |
| pack_tiles | 0.526 | 1.882 | 0.416 | 0.28 | 1.26 | 8.3 | 9.4 | 2.4 | same |
| strings | 0.390 | 0.457 | 0.743 | 0.85 | 0.52 | 29.4 | 22.5 | 10.2 | same |
| tables | 0.369 | 1.661 | 1.057 | 0.22 | 0.35 | 26.1 | 19.2 | 11.5 | same |

Início da J30 (`1a680b2`): `alloc` 1,262 s e 84,8 MB, `strings` 1,086 s, `loops` 0,834 s. Forma com `switch`
(MSVC, WebAssembly): +7% a +50% de ciclos, no `report.md` da J30.

## J31 (2026-12-06): fim da tarefa (so correcoes)

`bench/run_vs.sh` no commit `0f79586`, mesma máquina, Lua 5.4.8, Python 3.12.3, melhor de 5, load 1,3 no fim. A J31 só corrigiu
bugs (a velocidade passou para a J32); a diferença para a J30 são os testes novos na leitura de globais e a
variação de layout do interpretador.

| program | zen s | python s | lua s | zen/python | zen/lua | zen MB | python MB | lua MB | check |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| alloc | 1.071 | 1.533 | 0.889 | 0.70 | 1.20 | 80.9 | 29.0 | 42.4 | same |
| calls | 0.475 | 1.808 | 0.410 | 0.26 | 1.16 | 4.7 | 9.0 | 2.2 | same |
| closures | 0.327 | 0.874 | 0.344 | 0.37 | 0.95 | 12.3 | 9.1 | 2.2 | same |
| loops | 0.668 | 3.319 | 0.673 | 0.20 | 0.99 | 4.7 | 8.9 | 2.3 | same |
| objects | 0.293 | 1.209 | 0.667 | 0.24 | 0.44 | 5.0 | 9.1 | 2.5 | same |
| pack_field | 0.613 | 1.329 | 0.477 | 0.46 | 1.29 | 9.0 | 9.8 | 2.7 | same |
| pack_tiles | 0.541 | 1.819 | 0.404 | 0.30 | 1.34 | 8.4 | 9.4 | 2.4 | same |
| strings | 0.353 | 0.437 | 0.688 | 0.81 | 0.51 | 29.4 | 22.5 | 10.1 | same |
| tables | 0.374 | 1.269 | 1.020 | 0.29 | 0.37 | 26.1 | 19.2 | 11.5 | same |
