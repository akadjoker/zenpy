# J58: tamanho, arranque/memória e portabilidade

Binário medido: `build-release/bin/zen.45e63c1` (clang 18, `-O3`, sem LTO). Fontes: `HEAD`. Nada foi compilado.
Máquina com carga 25-46 durante as medições: os tempos têm muito ruído.

## 1. Tamanho

| medida | bytes |
|---|---|
| ficheiro (não stripped) | 1 158 640 |
| ficheiro depois de `strip` | 1 056 632 |
| `.text` | 764 770 |
| `.rodata` | 76 472 |
| `.eh_frame` + `_hdr` + `.gcc_except_table` | 88 328 |
| `.dynsym` + `.dynstr` + `.gnu.hash` + versões (efeito do `-rdynamic`) | 59 002 |
| `.rela.dyn` + `.rela.plt` | 36 456 |
| `.data.rel.ro` | 14 848 |
| `.tbss` (por thread) | 45 084 |

`.text` por área:

| área | bytes |
|---|---|
| `vm_dispatch.cpp` (dos quais `execute_plain` 110 597 e `execute_metered` 100 307) | 244 236 |
| compilador + lexer + emitter | ~170 000 |
| `builtin_base` | 48 870 |
| `vm.cpp` | 47 136 |
| subprocess (builtin 30 819 + posix 13 526) | 44 345 |
| `memory.cpp` + arena | 37 526 |
| bytecode | 22 071 |
| random / json / math / xml / numpy | 19 497 / 17 781 / 16 492 / 15 081 / 10 508 |
| format_spec / exceptions / debug | 12 486 / 10 103 / 8 300 |
| io, net, struct, http, path, os, heapq, sys, time (cada) | 0,5 a 4,9 K |
| runtime C++ / std | 0 símbolos `std::` |

30 maiores símbolos (bytes): execute_plain 110597; execute_metered 100307; class_declaration 8840; sort_list 8403; gc_collect 7973; disassemble_instruction 7287; dot_expr 6727; named_variable 6280; proc::spawn 5695; jp_parse_value 5672; for_statement 5396; format_impl 4603; zen_format_value 4494; format_template 4209; read_class 3826; fill_launch 3741; argument_list 3187; fstring_body 3095; json_stringify_value 3057; statement 3017; init_builtin_selectors 2982; import_script_module 2720; comprehension_into 2720; rnd_choices 2694; return_statement 2677; read_func 2669; expression_statement 2648; main 2642; comm_run 2591; scan_module_vars (lambda) 2538.

- Templates/inline (símbolos fracos): 22 K em 68 símbolos; `ct::Vector<>` 5,6 K, XML do ct ~7 K. Funções idênticas byte a byte: 4 K. Pouco a ganhar aqui.
- Não há exceções, `try`, RTTI, `dynamic_cast`, iostream nem contentores `std::`. O `libstdc++` só entra por `new`/`delete` (`builtin_random.cpp`, `vm.cpp:150`), `__cxa_guard_*` e `terminate`.
- Flags: `-O3` em tudo; sem LTO, sem `--gc-sections`, sem `-fno-exceptions`/`-fno-rtti`, sem `-static-libstdc++`, sem `visibility=hidden`; `-rdynamic` exporta 700 símbolos (o `zwv.so` importa 8 de `zen::`). `-fno-gcse -fno-crossjumping` só se aplica com GCC.
- `ZEN_MODULE_*`: math random time heapq struct numpy io os path sys json net http subprocess (ON), image (OFF). Não há opção para **xml**. O CI tem um job sem numpy/net/http; não testei o core sem os outros.

| interpretador | ficheiro | bibliotecas |
|---|---|---|
| zen (stripped) | 1,06 MB | libstdc++ (2,6 MB), libm, libgcc_s, libc |
| lua 5.4.8 | 315 KB | libm, libc |
| python 3.12.3 | 8,0 MB (+ ~55 MB stdlib) | libm, libz, libexpat, libc |
| node 22 | 125 MB | libstdc++, libm, libgcc_s, libc, ... |

micropython não está instalado.

## 2. Arranque e memória

50 execuções intercaladas, ambiente limpo, carga ~28:

| | tempo min / mediana (ms) | CPU mediana (ms) | pico RSS (KB) | minor faults | syscalls | ficheiros abertos |
|---|---|---|---|---|---|---|
| zen vazio | 6,2 / 11,7 | 3,2 | 4616 | 236 | ~77 | 6 |
| zen `print("hi")` | 5,4 / 11,3 | 3,3 | 4860 | 243-256 | 77 | 6 |
| python3 hi | 15,6 / 23,4 | 21,3 | 9264 | 894-913 | 392 | 31 |
| lua hi | 0,9 / 1,7 | 1,4 | 2096 | 86-99 | 53 | 4 |
| `/bin/true` | 0,65 / 1,2 | 1,0 | - | 55 | - | - |

- Loader dinâmico (`LD_DEBUG`): zen 1,1 M ciclos e 1800 relocações; lua 0,34 M; python 0,15 M.
- Outra corrida (CPU mediana): `zen -h` 2,7 ms e 148 faults; `zen hi` 3,4 ms e 240. Ou seja, a maior parte é carregar o processo; criar a VM, compilar e sair custa ~0,7 ms (estimativa).

Ansioso na criação da VM (`vm.cpp`, `VM::VM`): selectors, globais (1024 × 16 B + nomes), tabela de strings (64), main fiber com 32000 `Value` (512 KB) + 2000 `CallFrame` (112 KB), e `base` + classes de exceção. Os outros módulos **já são preguiçosos** (`register_lib` só guarda o ponteiro). Registo preguiçoso não dá ganho relevante.

- `mem_used()` no início: **713 784 bytes**, acima do limiar do GC (512 KB). Qualquer script que faça `gc_poll` corre logo uma coleção (confirmado com gdb num ciclo de 100 `append`). As páginas não tocadas não pesam no RSS.
- Cada gerador suspenso: **~8 KB de RSS** (1000 geradores: 12 936 KB contra 4812 KB; no CPython a diferença não se vê). Nominal ~18 KB (256 `Value` + 256 frames).
- Fibers (`vm_execute.inl:2879`), `run_nested` (`vm.cpp:321`) e import (`vm.cpp:3546`) pedem `new_fiber(cl, 256)` com os 2000 frames por omissão: **112 KB cada**.

| 100 000 objetos (RSS acima do `hi`, por objeto) | zen | python |
|---|---|---|
| instância com 2 campos | ~115 B | ~117 B |
| lista de 1 elemento | ~80 B | ~119 B |
| dict de 2 chaves | ~270 B | ~229 B |

| estrutura (calculado dos headers, x86-64; estimativa) | bytes |
|---|---|
| Value | 16 |
| Obj (cabeçalho) | 8 |
| ObjString | 16 + n + 1 |
| ObjArray | 32 |
| MapNode (entrada de dict) | 40 + 4 por bucket |
| ObjInstance | ~48 + 16 por campo |
| CallFrame | 56 |
| ObjFiber | ~112 + stack + frames |

## 3. Portabilidade

### O CI da v2.0.0 (31 commits atrás do HEAD) falhou em quase tudo

Runs 48815204567 (CI) e 48815204583 (Release). Passaram: Android (só compila, não testa) e os fuzzers. Falharam: Linux (5 jobs), trimmed, macOS, MSVC, MinGW, web. Os últimos verdes são de 11-23.

### (a) Certos (confirmados no HEAD)

| onde | porquê | plataforma |
|---|---|---|
| `run_tests.sh:60` + `ci.yml`/`release.yml` | o CI compila para `bin/`, o script procura `build-release/bin`: nada é testado | todos os jobs com testes |
| `object.h:784`, `builtin_base.cpp:2418,2753,2755`, `builtin_math.cpp:847`, `invoke_string.inl:316`, `vm_execute.inl:1010,1033,1264,1267` | `__builtin_mul_overflow` sem substituto (`common.h` só cobre expect/unreachable/prefetch); erro C3861 | MSVC |
| `stack_bounds.cpp:66` | `__builtin_frame_address` sem guarda (MSVC: `_AddressOfReturnAddress`) | MSVC |
| `process_posix.cpp:162` | `sigtimedwait` não existe | macOS (não compila) |
| `tests/cpp/test_embedding.cpp:3478,3563` | `mkdtemp` | MinGW (visto), MSVC (mesmo código) |
| `ci.yml` job trimmed | procura `module 'numpy' not found`; a mensagem é `No module named 'numpy'` (`vm_execute.inl:6329`) | CI |
| `tests/116_kwarg_error_in_try.py` | importa `subprocess`, que não existe em wasm | web |
| `stack_bounds.cpp:25-57` | não há ramo `__EMSCRIPTEN__`: `floor = 0`, sem guarda da stack C em recursão reentrante | wasm |
| `vm.h:39-45`, `vm.cpp:40-44`, `builtin_io.cpp:168-184` | offsets em `long` e `fseek`/`ftell`: `seek`/`tell` truncam acima de 2 GB | Windows, wasm32, Android 32 |
| `vm.cpp:27,54`, `builtin_os.cpp:84,171,246`, `bytecode.cpp:1518,1568` | `fopen`/`*A` recebem UTF-8 como code page ANSI: caminhos com acentos falham | Windows |
| `cli/CMakeLists.txt` (`if(MSVC)`) | `/STACK:8M` não se aplica ao MinGW | MinGW |
| `lexer.cpp:746`, `builtin_base.cpp:405,2437`, `builtin_json.cpp:763`, `memory.cpp:2947-2963` | `strtod`/`printf` seguem o locale; num host que faça `setlocale(LC_ALL,"")` em pt_PT, `3.14` lê-se mal. O CLI não é afetado | todos, embebido |

### (b) Suspeitos

| onde | o quê | como confirmar |
|---|---|---|
| web `test_embedding` | `Aborted()` sem causa no log | correr sob node com `-sASSERTIONS=2` |
| Linux, Debug e switch | os testes nunca correram no CI | corrigir o caminho e correr o CI |
| `lexer.cpp:221,225,451-639` | `isalpha`/`isdigit` com `char` negativo é UB (o `invoke_string.inl` já usa `unsigned char`) | build MSVC Debug com identificador não ASCII |
| consola Windows | sem `SetConsoleOutputCP(CP_UTF8)`, acentos saem trocados | `print("ção")` em cmd |
| `memory.cpp:1732-1775`, `vm_execute.inl:3465-3468,3714-3717` | acesso tipado por ponteiro: desalinhado se houver structs nativas packed | UBSan `-fsanitize=alignment` |

Verificado e sem problema: o `.zbc` é escrito byte a byte em little-endian; não há `__int128`; `%zu` é o único formato de tamanho; recursão em comparações, `__eq__`, geradores, JSON, parênteses e indentação dá erro limpo com `ulimit -s 1024`.

Extra (compatibilidade Python, não é portabilidade): no topo do ficheiro, uma cadeia de `elif` falha no 249.º ramo com "Too many registers needed at the top level" (400 ramos dentro de uma função funcionam). Parece gastar um registo por ramo.

## (c) Ações propostas, por ganho / risco

Ganhos marcados "est." não foram medidos.

0. **Arranjar o CI** (pré-requisito de "portável"): `ZEN_BIN=bin` nos workflows; wrapper `zen_mul_overflow` (usar `_mul128` no MSVC); `_AddressOfReturnAddress`; alternativa ao `sigtimedwait` no macOS (`sigpending` + `sigwait`); `mkdtemp`; grep do job trimmed; saltar o teste 116 em wasm. Risco de velocidade: nenhum em GCC/Clang.

| # | ação | ganho | risco p/ velocidade | ficheiros |
|---|---|---|---|---|
| 1 | strip no release local e no Windows/MinGW (Linux, mac e Android já fazem) | -102 KB (medido) | nenhum | CMakeLists, release.yml |
| 2 | tirar o `libstdc++`: `new`/`delete` para `ct`/malloc, `-fno-threadsafe-statics` ou supc++, `-nostdlib++` (ou só `-static-libstdc++`) | menos 2,6 MB de dependência; loader ~1,1 M para ~0,4 M ciclos (est.) | nenhum no loop; plugins carregam o seu | builtin_random.cpp, vm.cpp, CMake |
| 3 | `-fno-exceptions -fno-rtti -fno-asynchronous-unwind-tables` | -60 a -85 KB (est.) | nenhum; natives do host deixam de poder lançar através da VM | CMake |
| 4 | trocar `-rdynamic` por lista de exportação (ou `visibility=hidden` + `ZEN_API`) | -60 KB e menos ~1600 relocações (est.) | nenhum; risco de partir plugins | cli/CMakeLists, headers |
| 5 | frames de fiber a crescer a pedido (começar em 4-8), depois stack = `num_regs` | gerador de ~8 KB para ~1 KB (est.); fiber -112 KB virtuais | médio: ponteiros para frames no loop; medir | vm.cpp, vm_execute.inl, vm.h |
| 6 | não contar a main fiber em `bytes_allocated` (ou começar menor) | menos 1 coleção no arranque | muda o ritmo do GC; medir bench | vm.cpp, memory.cpp |
| 7 | `ZEN_METERING=OFF` no perfil pequeno | -100 KB de `.text` (medido) + unwind | nenhum esperado; perde o limite de instruções; o layout do loop pode mudar | vm_dispatch.cpp, vm_execute.inl, CMake |
| 8 | perfil mínimo: opção `ZEN_MODULE_XML`; desligar xml, subprocess | -15+ KB e -44 KB (medido em `.text`) | nenhum | CMake, cli/main.cpp |
| 9 | `-ffunction-sections -fdata-sections --gc-sections` (só depois do 4) | -10 a -30 KB (est.) | baixo | CMake |
| 10 | `-Os` no compilador e builtins; `-O3` só em vm/memory | -80 a -130 KB (est.) | médio: builtins e compilação mais lentos; medir | libzen/CMakeLists |

LTO: não recomendo sem medir (pode mexer no loop quente).

## Não medido

Instruções (`perf_event_paranoid=4`, sem valgrind); tempos com máquina livre; efeito real de qualquer flag (sem builds); tamanhos com pahole; comportamento atual em Windows, macOS, wasm e ARM (só há logs da v2.0.0); gerador e fiber em 32 bits.
