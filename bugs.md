# VM Bugs

## 1. Fiber errors are swallowed by `resume`

- Severity: high
- Location: `libzen/src/vm_dispatch.cpp`, `OP_RESUME`
- Problem: after `execute(target)`, the caller always resumes and consumes `target->transfer_value` without checking `had_error_` or `target->state == FIBER_ERROR`.
- Impact: a failing fiber can leave the caller running with stale or invalid state.
- Status: not reproduced yet with `await error("...")`; needs a narrower repro before changing code.

## 2. Fiber errors are swallowed by fiber iteration

- Severity: high
- Location: `libzen/src/vm_dispatch.cpp`, `OP_FOR_ITER`
- Problem: the fiber iteration path resumes the target fiber and continues execution without checking whether the target transitioned to `FIBER_ERROR`.
- Impact: generator or fiber failures can be silently ignored by the consumer loop.
- Status: fixed in branch `bugs/catch`.

## 3. `fiber->error` is never populated

- Severity: medium
- Location: `libzen/src/vm.cpp`, `runtime_error()`
- Problem: fibers carry an `error` field and GC marks it, but `runtime_error()` only flipped `FIBER_ERROR` and never stored an error object or message there.
- Impact: consumers such as `await` degraded to reporting `unknown` instead of the actual failure cause.
- Status: fixed in branch `bugs/catch`.

## 4. `had_error_` is sticky across VM entry points

- Severity: medium
- Location: `libzen/src/vm.cpp`
- Problem: public execution entry points like `run`, `call_global`, `call_fn`, `invoke`, and `resume_fiber` did not reset `had_error_` before starting a fresh execution.
- Impact: a previous runtime error could leak into later embedding calls and cause misleading control flow.
- Status: fixed in branch `bugs/catch`.

## 5. `runtime_error()` bypasses VM callbacks

- Severity: medium
- Location: `libzen/src/vm.cpp`, `runtime_error()`
- Problem: errors were printed directly to `stderr` instead of using the configured `print_err` callback from `ZenCallbacks`.
- Impact: embedded hosts could not reliably redirect or capture runtime diagnostics.
- Status: fixed in branch `bugs/catch`.

## 6. Division and modulo by zero did not raise runtime errors

- Severity: high
- Location: `libzen/src/vm_dispatch.cpp`, `OP_DIV`, `OP_DIV_OBJ`, `OP_MOD`, `OP_MOD_OBJ`
- Problem: `/` returned IEEE float results and `%` returned `0` or `NaN` instead of raising a runtime error on zero divisors.
- Impact: scripts could continue after invalid arithmetic instead of stopping with a deterministic runtime error.
- Status: fixed in branch `bugs/catch`.

## 7. Array out-of-bounds read returned `None` silently

- Severity: high
- Location: `libzen/src/vm_dispatch.cpp`, `OP_GETINDEX`
- Problem: `array_get()` returns `val_nil()` when the index is out of range, and `OP_GETINDEX` did not check bounds — both positive and negative OOB indices silently produced `None`.
- Impact: scripts could silently use a `None` from a bad index and continue running, hiding data access bugs.
- Note: `OP_SETINDEX` and `OP_ITER_ELEM` already had bounds checks; this was an inconsistency.
- Status: fixed in branch `bugs/catch`.

## 8. Bitshift by out-of-range amount was silently wrong

- Severity: low
- Location: `libzen/src/vm_dispatch.cpp`, `OP_SHL`, `OP_SHR`
- Problem: shift amount was masked with `& 63` before use, so `1 << 64` returned `1` and `1 << -1` returned `INT64_MIN` with no error.
- Impact: silently wrong results on bad shift amounts.
- Status: fixed in branch `bugs/catch` — now raises `shift amount out of range`.

## 9. Tuple unpack mismatch was silent

- Severity: medium
- Location: `libzen/src/compiler_statements.cpp`, multi-assign parsing
- Problem: `a, b = 1, 2, 3` silently discarded the extra value; `a, b, c = 1, 2` silently left `c` as `None`. Python raises `ValueError` in both cases.
- Impact: data bugs masked at compile time.
- Status: fixed in branch `bugs/catch` — now raises a compile error with expected/got counts.

## Open item

- Revisit `OP_RESUME` error propagation only after a minimal failing repro exists.em bugs.md 


# Zen VM Bug Hunting Guide

## Project Structure
- `libzen/src/vm_dispatch.cpp` — Main VM dispatch loop, ALL opcodes (~4100 lines)
- `libzen/src/vm.cpp` — VM setup, fiber management, invoke_operator, close_upvalues
- `libzen/src/memory.cpp` — GC, allocators, string ops, object constructors
- `libzen/include/zen/object.h` — Obj base struct, ObjString, all object types
- `libzen/include/zen/value.h` — Value union (VAL_INT, VAL_FLOAT, VAL_BOOL, VAL_OBJ, VAL_NIL)
- `libzen/include/zen/vm.h` — VM class, kMaxFrames=2000
- `libzen/src/bytecode.cpp` — Compiler output, closure creation
- `libzen/src/compiler.cpp` — Compiler (not audited yet)

## Build Commands
- **Debug (ASAN+UBSan):** `cd build && ninja zen` → `bin/zen`
- **Release (-O3):** `cd build_release && ninja zen` → `bin/zen`
- Both write to same `bin/zen` — last build wins!
- **Run all tests:** `for f in tests/*.py; do result=$(timeout 30 bin/zen "$f" 2>&1 | tail -1); echo "$f: $result"; done`

## VM Architecture (key concepts for finding bugs)

### Register-based VM with overlapping frames
- Each function has `fn->num_regs` registers allocated in a contiguous stack
- Call frames OVERLAP: `new_frame->base = &R[a + 1]` (normal call) or `&R[a]` (__init__)
- This means callee's register 0 = caller's register `a+1`
- Stack is flat: `fiber->stack[0..stack_capacity]`, frames are windows into it
- `fiber->stack_top` points to end of topmost frame's registers

### GC: Mark-sweep, arena allocator
- `zen_alloc()` triggers GC if threshold exceeded
- `zen_alloc_now()` does NOT trigger GC (used for small internal allocs)
- GC roots: fiber stack (all Values from stack to stack_top), globals, open upvalues
- **GC danger pattern:** Getting a raw `Obj*` pointer, then calling something that allocates (triggers GC), then using the pointer → use-after-free if object wasn't rooted

### Fibers (coroutines/generators)
- Main fiber: stack_capacity = kMaxFrames*16 = 32000 Values
- Generator fibers: stack_capacity = max(256, fn->num_regs), max_frames = kMaxFrames
- Fiber states: READY → RUNNING → SUSPENDED (yield) → RUNNING (resume) → DONE
- `fiber->transfer_value` passes values between yield/resume
- `fiber->yield_dest` = register index in suspended frame where resume value goes
- `fiber->caller` = fiber that resumed this one

### String system (already fully audited)
- ObjString: flexible array member `chars[]`, has `length`, `capacity`, `interned` flag
- `OBJ_FLAG_SHARED` on `obj.flags` — set when string escapes to another location
- `string_append_inplace` — O(1) amortized, only used for `s += x` (A==B in OP_ADD)
- `new_string_concat` — always allocates new string
- Interned strings: hash-consed, used for identifiers/constants, never modified

## What Was Already Audited & Fixed

### String safety (COMPLETE — 20 escape points, 60 tests, debug validator)
All paths where a string reference can escape to another location now mark OBJ_FLAG_SHARED.
See `/memories/repo/string-safety.md` for full list.

### Stack overflow protection (DONE)
- `CHECK_STACK_SPACE(fiber, base, num_regs)` macro added at ALL 7 call sites
- `invoke_operator` in vm.cpp also checks frame_count + data bounds
- Generator fibers now get 256 Values minimum (was fn->num_regs = ~16)

### Integer overflows (DONE for known paths)
- OP_MUL string repetition: uses int64 multiply + overflow check
- new_string_concat: int64 length check
- string_append_inplace: overflow check on new_len
- OP_FOR_ITER range: removed int32 truncation casts

## What Has NOT Been Audited Yet (next areas to check)

(Lista histórica de auditoria, de antes das rondas numeradas; não são bugs. Os cabeçalhos passaram a `####` para que
`grep '^### [0-9]'` só apanhe bugs.)

#### 1. Compiler (HIGH PRIORITY)
- `libzen/src/compiler.cpp` — NOT audited at all
- Could emit invalid bytecode (wrong register indices, bad upvalue descriptors)
- Could have buffer overflows in constant tables, local variable tables
- Could have off-by-one in scope management

#### 2. GC safety during allocation sequences
- Pattern to grep for: any code that does `as_string(X)` or `as_instance(X)` to get a raw pointer, then calls a function that may allocate (new_string, new_array, zen_alloc, etc.), then uses that raw pointer
- Especially dangerous in: OP_ADD (string coercion path), OP_FSTRING, OP_STRADD, native functions
- The `invoke_operator` path is somewhat risky: it writes to `fiber->stack_top` (which IS a GC root) before allocating, so it should be safe, but worth double-checking
- Search: `grep -n "as_string\|as_instance\|as_array\|as_map" vm_dispatch.cpp | head -80`

#### 3. Native function safety
- Native functions receive `(VM *vm, Value *args, int nargs)` but many don't validate nargs or types
- Location: `modules/` directory — each module registers native functions
- Pattern: look for `args[N]` without checking `nargs > N` or type checks
- Also check: do native functions that store Values into containers mark them as shared?

#### 4. Map/Set operations
- `libzen/src/memory.cpp` — map_set, map_get, set_add, set_has
- Hash collision handling: linear probing, could have subtle bugs
- Map growth: `realloc()` not checked for NULL return
- Map key deletion: tombstone handling — could leave stale entries
- Iterator invalidation: modifying map while iterating over it

#### 5. Array operations
- `array_push`, `array_pop`, `array_insert`, `array_remove`
- Capacity growth: `grow_capacity()` could overflow int32
- Negative index handling in OP_GETINDEX, OP_SETINDEX
- Slice operations: mostly audited, looks OK after clamping

#### 6. Error handling / error recovery
- When `runtime_error()` is called, does it clean up properly?
- Are open upvalues closed? Are fibers marked as error?
- Can a script catch errors and continue with corrupted state?
- Pattern: look for `had_error_` checks — are they always checked after calls that can error?

#### 7. Import system
- `vm.cpp` — import_script_module, import_native_module
- Module fiber created with stack_capacity=256 — same issue as generators (now fixed)
- Module globals: are they properly shared-marked? (OP_SETGLOBAL marks them, but direct C API `def_global` might not)
- Circular import detection: is it robust?

#### 8. Eval (OP_EVAL)
- Compiles and runs arbitrary code in a new frame
- The compiled function shares the same fiber/stack — could interact badly with caller state
- Closure captures from eval'd code: do upvalue descriptors point to valid locations?

#### 9. Class system edge cases
- Multiple inheritance: NOT supported (single parent only), but what if user tries?
- Operator overloading: slots array bounds — `klass->operator_slots[slot]` with slot from 0..SLOT_OPERATOR_COUNT
- `__init__` with wrong return type: what if __init__ returns a value?
- Field access on nil/non-instance: type checks in OP_GETFIELD, OP_SETFIELD

#### 10. Upvalue edge cases
- `close_upvalues()` — assumes `upval->location` is valid (could dangle if stack corrupted)
- Upvalue chains: `fiber->open_upvalues` is a sorted linked list, if sorting invariant breaks → infinite loop
- Cross-fiber upvalues: a closure captured in one fiber used in another — are upvalue locations still valid?

## Debugging Techniques

### ASAN (Address Sanitizer)
- Debug build has `-fsanitize=address,undefined` 
- Catches heap-buffer-overflow, use-after-free, stack-buffer-overflow, UB
- If ASAN fires, the stack trace shows EXACTLY where the bad access happened

### Debug validator (string safety only)
- `#ifndef NDEBUG` block in OP_ADD: exhaustive scan of ALL frames/globals/upvalues/fibers before in-place string mutation
- If it finds an alias, fires `assert(false)` with description
- Only active in debug build (not release)

### Reproduce-then-fix workflow
1. Write a .py test that triggers the bug
2. Run with debug build (ASAN catches memory issues)
3. Fix the C++ code
4. Run full test suite: `for f in tests/*.py; do ...`
5. Build release and verify benchmarks don't regress

### Useful grep patterns
```bash
# Find all places where raw Obj* pointers are obtained
grep -n "as_string\|as_instance\|as_array\|as_map\|as_closure\|as_fiber" vm_dispatch.cpp

# Find all allocation calls (potential GC triggers)
grep -n "new_string\|new_array\|new_map\|new_set\|zen_alloc\b\|alloc_obj" vm_dispatch.cpp

# Find all frame pushes (need stack bounds check)
grep -n "frame_count++" vm_dispatch.cpp vm.cpp

# Find all register writes without bounds check
grep -n "R\[.*\] =" vm_dispatch.cpp | head -50

# Find all native function registrations
grep -rn "def_native\|register_fn\|add_method" modules/
```

## Test Files (48 total, all pass)
- tests/01-19: Language features (print, functions, classes, generators, etc.)
- tests/20-23: Edge cases, scope, stress tests
- tests/24-30: Modules (buffers, structs, numpy, io, os, path, json)
- tests/31-37: Async/await, signals, net, http, match, records, enums
- tests/38-39: Operators, VM edge cases
- tests/40-42: GC torture (3 levels)
- tests/43-45: String safety (3 levels, 60 tests total)
- tests/basic.py, bench_*.py, fib.py: Benchmarks

## Performance Baselines (release -O3)
- bench_math: ~0.047s
- fib(20): ~0.072s  
- bench_full (list 500K): ~0.033s
- string 100K build: ~0.002-0.004s



Medições atuais, no mesmo core:

| Demo | Zen | Lua | Wren | Python |
|---|---:|---:|---:|---:|
| fib | 0,246s | 0,109s | 0,209s | 0,245s |
| for_loop | 0,199s | 0,042s | 0,143s | 0,489s |
| method_call | 0,207s | 0,185s | 0,095s | 0,191s |
| binary_trees | 0,360s | 0,515s | 0,206s | 0,367s |

`for_loop` é o caso mais claro. Como corre no topo do módulo, `sum` e `i` são globais. Cada volta faz:

```text
GETGLOBAL i, LOADK limite, LT, JMPIFNOT,
GETGLOBAL sum, GETGLOBAL i, ADD, SETGLOBAL sum,
GETGLOBAL i, ADDI, SETGLOBAL i, JMP
```

São 12 instruções por iteração. A mesma lógica dentro de `def loop()` caiu de 0,199s para 0,150s só porque passa a usar registos locais. Isto é um ganho geral, não um opcode de bunnymark.

O próximo trabalho deve ser:

1. Fechar o compilador de loops:
   - `i += 1` hoje gera `LOADI 1 + ADD`; devia emitir `ADDI`, como já faz `i = i + 1`.
   - `while i < limite` ainda gera `LT` e `JMPIFNOT` separados, apesar de já existir `OP_LTJMPIFNOT`.
   - constantes como `5000000` são carregadas em cada volta; num loop local podem ficar num registo antes do loop.
   - terminar a emissão do `for` numérico geral; `OP_FORPREP/OP_FORLOOP` já existe, mas o compilador ainda não o usa.

2. Fechar chamadas normais:
   - `fib()` ainda compila para `GETGLOBAL fib` + `CALL`.
   - `OP_CALLGLOBAL` já existe na VM, mas o compilador nunca o emite.
   - usar isso em toda chamada direta a função global beneficia fib, helpers, callbacks e jogos.

3. Inferência de tipo local para chamadas:
   - `toggle = Toggle(...)` já prova o tipo de `toggle`, mas o compilador esquece isso.
   - `activate()` devolve `self`, mas o compilador não propaga `Self` para `activate().value()`.
   - se propagar esses factos, usa os `INVOKE_VT_FAST` que já criámos, sem inventar outro caminho para o demo.

4. `binary_trees` já está bem melhor:
   - Zen está ao nível de Python e bate Lua neste caso.
   - o que falta é tipo de campos, por exemplo `left: Tree?`, para `self.left.check()` deixar de ser dispatch dinâmico.



### Estado (2026-09-06, branch perf/lua-hot-path-gc)

Feito, cada ponto num commit, suite 60/60 (3 testes novos: 56, 57, 58):

1. Loops: `i += 1` → ADDI e `while a < b` → LTJMPIFNOT já estavam; agora
   também `if`/`elif` fundem a comparação, a constante de `while i < 5000000`
   é carregada uma vez antes do loop, e `for i in range(...)` compila para
   FORPREP/FORLOOP (contagem fixa à entrada, 1 dispatch por volta).
2. Chamadas: `fib()` compila para CALLGLOBAL (a VM lê a global para R[A] e
   segue o caminho do OP_CALL, logo classes/bound methods/erros iguais).
3. Inferência: `toggle = Toggle(...)` regista a classe (local ou global de
   módulo); `activate()` que devolve self (`-> Self` ou todos os `return`
   são `return self`) propaga a classe em `activate().value()`; ambos os
   elos saem INVOKE_VT. INVOKE_VT passou a 2 palavras com fallback para
   OP_INVOKE, portanto nunca muda comportamento.
4. `local = expr` / `return expr` escrevem o resultado direto no registo
   destino (sem MOVE) quando o RHS é linear.

Medições (mesma janela, best of 3): fib 0,271→0,204s; for_loop (globais)
0,162→0,157s; for_loop com locais 0,104→0,061s (Lua 0,042s); method_call
0,238→0,189s; binary_trees 0,371→0,339s. Tabela completa em
tests/manual/cross_lang_bench/RESULTS.md.

Bugs pré-existentes corrigidos pelo caminho: OP_INVOKE não empacotava
`*args` em métodos variádicos com receptor dinâmico; `resolve_upvalue`
marcava `captured` no local com índice==registo, por isso uma variável de
loop capturada por closure nunca recebia OP_CLOSE (as lambdas viam lixo).

Bunnymark raylib (tests/manual/bunnymark_raylib, 4 linguagens, mesmo host,
mesma classe Bunny, 60 fps): Zen 70 400, Lua 63 000, Wren 54 600, Python
30 800 sprites.

Próximo: o que resta no method_call é custo por chamada (push de frame,
dois memsets de registos, LOAD_STATE, limpeza no RETURN) — ~49 ns por
call+return; `Toggle.value` já são só 2 instruções. Ponto 4 (tipo de campos
`left: Tree?`) continua por fazer.


### Ronda 2 (2026-09-06, commits 6c7b950..415a011)

Modelo de custo com microbenchmarks (função vazia, 3 args, 33 registos,
método tipado/dinâmico) + profiler por opcode (`-DZEN_OPCODE_PROFILE`, rdtsc
em cada DISPATCH; comparar opcodes entre si, não com o relógio). Conclusões:
INVOKE vs INVOKE_VT < 1 ns; o custo estava no call/return (~20 ns → ~16 ns
agora; Lua ~9 ns) e, em binary_trees, na construção `Tree(...)` (36% do
tempo: `intern_string("__init__")` + `map_get` em cada construção).

Feito:
- `__init__` resolvido pela vtable (slot do selector; `init_selector_` fica
  definido quando o nome é internado, também via bytecode carregado);
  `new_instance` sem pause/resume do GC.
- Fast path de chamada em OP_CALL/OP_INVOKE (um teste: aridade exacta, sem
  defaults/*args, não genérico, não generator); `clear_new_regs` em stores
  directos para frames pequenos; memset de saída do RETURN removido
  (registos foram vistos vivos pelo GC; ficam conservadoramente vivos até
  serem reutilizados, como em Lua); `call_global`/`call_fn` limpam o frame.
- Saltos fundidos: `x < 2`/`<=`/`>`/`>=` com literal int8
  (LTI/LEI/GTI/GEI JMPIFNOT, 2 palavras) e `x == None`/`!= None`/`is None`
  (JMPIFNIL/JMPIFNOTNIL identidade; JMPIFEQNIL/JMPIFNEQNIL respeitam
  `__eq__`). Bytecode 2.5.
- `for x in iterável` com OP_FOR_NEXT no fim do corpo (1 dispatch/iteração,
  arrays primeiro); local lido como operando esquerdo/objecto de acesso já
  não é copiado para `dest`; LOAD_STATE sem o ramo de closure nulo.

Medições finais do dia (best of 3, mesma janela): fib 0,271→0,161s (Lua
0,109); for_loop locais 0,104→0,061s (Lua 0,042); method_call 0,238→0,167s
(Lua 0,176); binary_trees 0,371→0,243s (Lua 0,547, Python 0,367).

Pré-existente, encontrado agora e NÃO corrigido: `v > 2` / `2 < v` com `v`
instância que define `__gt__` devolve False — o compilador troca operandos
(`LT 2, v`) e a VM despacha pelo slot `__lt__` sem reflectir para `__gt__`.
Igual antes e depois desta ronda (tests/59 não o fixa).

Próximos candidatos: GETFIELD verificado (2 palavras: idx + nome) para
receptores de classe estática que não a actual (parâmetros anotados
`e: Enemy`, locais inferidos de outra classe, elementos `Array[T]`) — hoje
só `self`/classe actual usam GETFIELD_IDX; o resto faz varrimento linear
por nome. E o custo restante por chamada (frame push + LOAD_STATE).

- Acesso a campos verificado (commit 15a3d81): `OP_GETFIELD_IDXC`/`OP_SETFIELD_IDXC`
  (palavra 1 = índice directo aceite só se `klass->field_names[idx]` for o
  nome pedido; palavra 2 = o GETFIELD/SETFIELD por nome original, executado
  caso contrário). Emitidos para qualquer receptor de classe estática que
  não `self`: parâmetros anotados, locais inferidos, elementos `Array[T]`,
  cadeias que devolvem self, globais de módulo. As anotações de parâmetros
  (`p: P`, `xs: Array[T]`) passam a ser registadas como tipo do local, logo
  `p.x` usa o índice verificado e `p.m()` a vtable. Só `self` mantém o
  GETFIELD_IDX sem verificação. Microbench `sum5(p: P)` com 5 campos:
  0,092→0,075s (−19%). Suite 63/63.


### Ronda 3 (2026-09-06, commit d042203)

- FIX `a > b` / `a >= b` em instâncias: o compilador troca para `LT b, a` e a
  VM usava o mesmo slot como reflexo, logo `__gt__`/`__ge__` nunca eram
  chamados (corria `__lt__`/`__le__` com operandos trocados). Slots novos
  `SLOT_GT`/`SLOT_GE` como reflexo de LT/LE (kOperatorSlotCount 16→18).
- FIX `obj.campo += x` em receptor que não `self` era ERRO DE COMPILAÇÃO
  ("Expected expression"). Agora compila (índice verificado se a classe é
  conhecida; ADDI/SUBI para literais pequenos; `self` ganha `//=` e `**=`).
- `if x == 0` / `while n != 0`: OP_EQIJMPIFNOT/OP_NEIJMPIFNOT (literal int8).
- Classe inferida por campo: `self.left = Tree(...)` (só construtores de uma
  classe, ou None) → `self.left.check()` é INVOKE_VT e `self.left.item` é
  GETFIELD_IDXC; formas verificadas, um palpite errado só custa velocidade.
- `ObjFiber::stack_end` para o CHECK_STACK_SPACE; OP_RETURN com fast path
  de um teste (1 valor, caller script, sem stop depth). call_f0 0,130→0,126s.
- Microbenchmarks guardados em tests/manual/microbench (README com números).

Estado final do dia (best of 3): fib 0,160s (Lua 0,109) · for_loop locais
0,061s (Lua 0,042) · method_call 0,166s (Lua 0,176) · binary_trees 0,243s
(Lua 0,547, Wren 0,206) · call+return ~15 ns (Lua ~9) · suite 64/64 + stress-GC.

### Ronda 4 (2026-09-07, commits 5e0cef0..7cf79a8)

Baseline do dia (best of 3) igual à de ontem: fib 0,163 · method_call 0,167 ·
call_f0 0,129 — comparar sempre intercalado.

- **Frames a partir de registos** (5e0cef0): o LOAD_STATE depois de um push
  relia `fiber->frame_count` (acabado de escrever) e depois cada campo do
  frame (acabados de escrever): cadeia store→load forwarding em cada chamada.
  `ENTER_FRAME(nf, fn, cl, base)` põe frame/ip/R/K/UV a partir dos valores
  ainda em registos; `LOAD_STATE_FROM(caller_frame)` no RETURN. `CallFrame`
  ganhou `constants`/`upvalues` (sem loads dependentes `func->`/`closure->`).
  Só guardar constants/upvalues no frame não deu nada mensurável; o ganho
  veio de evitar o round-trip por `frame_count`. call_f0 0,129→0,110,
  fib 0,162→0,134, method_call 0,168→0,128. call+return ~15→~12,6 ns.
- **`OP_INVOKE_R` / `OP_INVOKE_VT_R`** (0b54b22, bytecode 2.6): receptor
  local não capturado (`b.m()`, `self.m()`) vai em C; a VM copia para a
  base. `invoke_nresults` (function scope, como `call_a`) é fixado a 1 pelas
  formas _R e lido de C por INVOKE/INVOKE_VT; todos os `goto op_invoke_entry`
  passam por aí. Multi-assign (`a, b = o.m()`) faz `patch_c_at` no C da
  chamada → `multi_assign_rhs_` suprime a forma _R nesse RHS. Local capturado
  mantém o MOVE (um closure nos argumentos podia reatribuir o receptor).
  Sem ganho mensurável (o MOVE corria em paralelo com a cadeia de
  dependências da chamada), mas menos bytecode e um dispatch a menos.
- FIX `obj.m(a, *xs)`: OP_INVOKE nunca desempacotava a lista (B=0x80|n
  usado como contagem → 129 argumentos de lixo). Mesmo em OP_SUPER_INVOKE.
- FIX `super().m(...)` para método `*args` do pai nunca empacotava os extras.
- FIX `x is not None` era `x is (not None)` → sempre False (5151fd3).
  `comparison()` consome o `not` depois de `is`; funde para JMPIFNIL.
- **Anotações de campo no corpo da classe**: `item: int = 0`, `left: Node?`,
  `right: Node | None = None`, `tag: str` (sem `=`: só declara). Alimentam
  `class_field_class_` com estado 3 (anotado; a inferência nunca o altera;
  `field_class_guess` aceita 1 ou 3). Parâmetros e locais aceitam o mesmo
  sufixo `?` / `| None` (`skip_nullable_suffix()`); `?` é TOK_QMARK novo.
- **Comprehensions** (lista/dict/set) com o loop do for_statement
  (JMP de entrada + OP_FOR_NEXT): 1 dispatch por elemento em vez de 5, e
  iteram ranges/strings/generators (antes só indexáveis). Filtro fundido
  por `emit_cond_jump`.
- **Local lido no sítio antes de `.`/`[`/`(`** (7cf79a8): `n = self.item`
  gerava MOVE R1=R0 + GETFIELD por nome (o receptor deixava de ser reg 0).
  `named_variable()` devolve o registo do local se `chain_continues()`.
  Microbench `selffield` 0,191→0,126s (−34%).
- tests/62 (INVOKE_R e spreads) e tests/63 (is not, anotações, comprehensions).
  Suite 66/66 + stress-GC. Docs: README (tabela dos opcodes do hot path e
  "tipo estático é dica"), RESULTS.md com Wren de volta via `wren_test`.

Estado final do dia (best of 3): fib 0,134 (Lua 0,109, Wren 0,208) ·
for_loop globais 0,158 (Wren 0,159) · for_loop locais 0,064 (Lua 0,044) ·
method_call 0,131 (Lua 0,175, Wren 0,109) · binary_trees 0,266 (Wren 0,245,
Lua 0,560) · call+return ~12,6 ns (Lua ~9,8).

### Ronda 4b (2026-09-07, tarde: benchmarks de algoritmos → codegen)

Mudança de rumo pedida pelo utilizador: pausa nas micro-optimizações da VM,
medir cargas reais e só mexer onde o perfil mostra margem. Benchmarks em
`tests/manual/algo_bench/` (A*, Dijkstra, quadtree, octree, Hanói, flood
fill; Zen/Python/Lua/Wren; mesmo `py/*.py` corre em CPython e Zen; checksums
iguais; `run.sh` faz a tabela). Perfil por opcode do Dijkstra: 18% MOVEs.

- `a[i] = expr`: contentor/índice locais já não são copiados para registos
  auxiliares antes do RHS (2 MOVEs por store).
- Condições `if`/`elif`/`while`: `condition()` compila cadeias `and`/`or`
  como saltos (sem booleano, sem MOVE); `cond_false_jump()` transforma
  `not x` em JMPIF e `a != b` em NEJMPIFNOT; `EQJMPIFNOT`/`NEJMPIFNOT`
  registo-registo (bytecode 2.7); `if` sem `else` deixa de executar um
  `JMP +0` no fim do corpo.
- FIX `not a == b` era `(not a) == b` (operando do `not` agora inclui
  comparações). FIX fusão de branch em comparações encadeadas
  (`a != b != c`): o salto de curto-circuito aterrava no compare fundido;
  `cmp_chain_end_` recusa fusão nesse ponto (o bug do LT existia antes).
- `OP_RETURNNIL` (return vazio / fim de função): fast path próprio; neutro
  no Hanói (o LOADNIL corria em paralelo com a cadeia call/return), mas
  microbench `call_m_void` 0,169→0,158s (−6,5%): o `update()` típico de jogo.
- Resultado: Dijkstra 0,227→0,188s, octree 0,087→0,071, quadtree
  0,062→0,053, astar 0,062→0,056; dispatches −25%. Tabela completa em
  tests/manual/algo_bench/README.md (Zen à frente de Python e Wren em
  tudo; Lua ganha 10-20% só em Dijkstra e flood fill).
- Lições: remover trabalho independente (MOVE do receptor, LOADNIL) não
  mexe no tempo — o loop é latency-bound na chamada; só encurtar cadeias de
  dependência (ENTER_FRAME) ou tirar dispatches do caminho de dados
  (holds, `and`) conta. Subconjunto Python/Zen partilhado documentado no
  README do algo_bench.
- Sobra (medido, não feito): GETGLOBAL de constantes de módulo dentro de
  funções (5% do Dijkstra; Lua usa upvalues), MOVE do resultado de chamada
  para um local (`cur = heap.pop()`, 2,4%), APPEND a ~46 ciclos nas
  comprehensions grandes (crescimento do array), marshalling de argumentos
  (22% do Hanói, inerente).

### Ronda 5 (2026-09-07, noite: cobertura Python pelo método diferencial)

Critério combinado com o utilizador: **não somos uma cópia do Python; sem
crash e com resultado previsível está bom.** Ferramenta: `tools/diff_cpython.py`
corre cada `tests/diff/*.py` chunk a chunk em CPython e Zen e compara a
saída (um chunk que o Zen não compila fica de fora dos seguintes; cascatas
detectadas por nome). Corpus de 10 ficheiros por tema. Evolução: 159 →
258 chunks iguais; compile-errors 58 → 24; runtime-errors 86 → 34.

Corrigido (commits 86aa4e8, fa5a159, b88b02d, bf83647):
- **Resultados errados silenciosos**: `for x in [literal]` saltava o 1.º
  elemento (índice do FOR_NEXT não era iter_reg+1, temporários do literal
  ainda alocados; também nas comprehensions); `lambda x: f(g(x))` esmagava
  o parâmetro (corpo compilado para R0); `print(x, end="")` compilava como
  atribuição a uma global `end`; `True + True` = 0 e `True == 1` False;
  `[1] + [2]`, `[0] * n` davam 0; `[1] < [1, 0]` False; `-5.0 % 2` = -1;
  `strip("x")`, `int(s, base)`, `replace(a, b, n)`, `find(s, start)`
  ignoravam argumentos; `str([1])` = `<array>`; `filter` ignorava 0;
  `xs.sort(reverse=True)` ignorado; `{1,2} == {2,1}` False; `max` de
  instâncias com `__lt__` errado; `"%d %s" % (1, "a")` era "modulo by zero";
  `round(2.675, 2)` = 2.68; `zen /dev/stdin` buffer overflow (ftell).
- **Novo**: builtins abs min max round sum sorted reversed any all list
  tuple set dict bool repr chr hex oct bin divmod pow callable getattr
  hasattr (a tabela tinha `41` hardcoded: tudo o que vinha depois
  desaparecia!); kwargs para nativos (mapa no último slot, flag 0x40,
  `vm->kwargs()`; `sorted(key=, reverse=)`, `min/max(key=, default=)`,
  `dict(a=1)`, `print(sep=, end=)`); genexpr como argumento; comprehensions
  com vários `for`/`if` e alvos em tuplo (`comprehension_into()`); ternário
  encadeado; `_` como variável; `&= |= ^= <<= >>=`; métodos str (title,
  capitalize, swapcase, is*, index, rfind, rindex, center, ljust, rjust,
  zfill, splitlines, rsplit, partition), list (count, extend, copy, pop(i),
  sort(key=, reverse=)), dict (update, setdefault, pop, copy, `for k in d`),
  set (discard, remove, issubset, issuperset, isdisjoint, union,
  intersection, difference, symmetric_difference, `| & - ^`);
  `isinstance(x, (A, B))` e com `int/str/list/...`; `type(x).__name__`,
  `f.__name__`; `%s/%r/%i` no format; floats impressos como repr do Python
  (mais curto que faz round-trip: `1/3` → 0.3333333333333333, `3.0` → 3.0).
- tests/65_python_semantics.py corre igual em CPython e Zen.

Diferenças de desenho (ficam, documentadas): tuplos são listas (`(1, 2)`
imprime `[1, 2]`, `[1,2] == (1,2)`); inteiros de 64 bits (sem bigint, `2**63`
vira float); dicts sem ordem de inserção garantida; strings indexadas por
byte (UTF-8 multi-byte parte); variável do `for` não sobrevive ao loop;
`a += [x]` cria lista nova (não é in-place); `sum` de floats sem
compensação; `"%s" % [lista]` espalha a lista; `for/while ... else` não
existe; try/except não existe (decisão do utilizador).

Ainda não suportado (erro claro, não silencioso): `yield` como expressão /
`yield from`; `a, *b = ...`, `(m, n), o = ...`, `for a, (b, c) in`; `def
f(a, *, b)`, `**kwargs`; defaults em lambda; `f(**d)`; `[*a]`; f-string
`!r`; strings `r"..."` e escapes octais; `x = []` no corpo da classe;
generators em `list()/sum()`; iter/next/hash/id/slice/frozenset;
str.format/encode; atributos novos em instâncias (classes seladas);
`Base.who(obj)` (método sem bind); `counts.get` como valor.

### Ronda 6 (2026-09-07, noite: port std → ct::containers, branch port/containers)

Pedido: retirar todo o `std::` do libzen e usar https://github.com/akadjoker/containers
(header-only, `ct::`). Antes: `tools/speed_report.sh <label>` grava em
`tests/manual/baseline/<label>.md` tempos de build limpo (release e debug),
tamanhos, tempo da suite, cross_lang, microbench, algo_bench e tempo de
compilação de scripts (`zen --check`, novo). Baseline: `baseline-1aaa13b.md`;
binários originais em `zenpy_backups/baseline-1aaa13b/`.

Âmbito real do `std::` no libzen: pequeno e quase todo da ronda 5
(`std::vector`/`std::string`/`std::pair`/`stable_sort` em builtin_base.cpp e
invoke_array.inl), mais `std::string` no bytecode.cpp, um `std::vector` no
vm.cpp (`call_args`), `numeric_limits` em bytecode/math, e prefixos `std::`
em funções C (cctype/cstdio/cmath). Os headers `ct` usados (vector, string,
sort, span, detail/utils) estão vendorizados em `libzen/third_party/ct` com
o commit de origem em VERSION; `third_party` entrou no include path privado
do zen_static. `ct::sort` não é estável: a ordenação Python (sorted, list.sort)
usa uma struct `{key, val, index}` e desempata pelo índice original.
`isnan/isinf/isfinite` viraram `zen_isnan/...` em value.h (os de <cmath> só
existem como `std::`). `grep std:: libzen/src libzen/include` → 0.

Resultado (mesma janela, best of 3): tempos de execução iguais dentro do
ruído (fib 0,131/0,131, dijkstra 0,187/0,188, suite 2,1 s); build limpo
igual (9,5→9,8 s release, 8,7→8,9 s debug: o std nunca esteve no caminho
quente da compilação); tamanho: `zen` 653 128 → 628 792 bytes (−3,7 %),
libzen.a release 978 → 958 KB, libzen.a debug 18,9 → 17,7 MB (−6 %).
Conclusão: o port limpa dependências e encolhe o binário; não muda
velocidade, porque as estruturas quentes da VM (arrays, maps, strings do
GC) já eram próprias.

- (cont. ronda 6) `ct::stable_sort` adicionado ao `containers` (merge sort,
  buffer n/2, runs por insertion sort; 13 testes contra std::stable_sort,
  paridade no bench) e usado nos sorts Python do zenpy sem desempate por
  índice. `builtin_json.cpp`: StrBuf → `ct::String`. Módulo `xml` novo
  (`builtin_xml.cpp`) em cima do `ct::Xml`: `parse` → dicts/listas
  (`tag/attrs/text/children`), `stringify(node[, indent])`; tests/66_xml.py,
  docs/zenpy_xml.md. Decisão: o json continua a converter directo para
  objectos Zen (sem árvore `ct::Json` intermédia), porque é o caminho mais
  rápido e já não tem dependências.

### Ronda 7 (2026-09-07, noite: docs internos + testes de cobertura)

- `docs/internals/` (README, dispatch-and-frames, calling-convention,
  natives-and-embedding, compiler-conditions-and-peepholes, gc-and-roots,
  testing): uma página por subsistema, em PT, com os nomes reais do código.
  Regra: quem muda o código muda a página no mesmo commit.
- `run_tests.sh`: `--bytecode` (cada script via `--dump` + `.zbc`, saída
  igual), `--switch-dispatch` (rebuild com `-DZEN_DISPATCH_MODE=1`, o
  caminho do MSVC), e `tests/errors/*.py` (`# expect: <substring>` na 1.ª
  linha; exit != 0 e a substring no stderr). 10 casos de erro.
- `tools/speed_gate.sh <baseline.md> [%]`: falha se um benchmark regredir
  mais do que o limiar.
- test_embedding: kwargs em nativos via `vm->kwargs()` (incl. `sorted(key=,
  reverse=)`), e `ClassBuilder::method(..., ZEN_NATIVE_GC_SAFE)` com receptor
  tipado sob 200k chamadas com lixo pelo meio, dtor no fim.
- Bugs apanhados pelos modos novos: (1) o carregador de `.zbc` chamava
  `resolve_native_globals()` (re-importa módulos, cujas classes internam
  selectores) ANTES de `read_selectors`, logo qualquer script que usasse um
  método cujo selector caísse num slot já ocupado (`xml.parse`, `d.update`)
  carregava com "selector mismatch"; ordem trocada no loader, formato igual.
  (2) `None + 1` (e qualquer não-número) via `ADDI`/`SUBI` dava float em vez
  de erro; agora erro como no `OP_ADD`. (3) `record` e `enum` não eram
  serializados no `.zbc` (as globais ficavam nil): bytecode 2.8 escreve
  `BC_STRUCT_DEF` (nome + campos) e `BC_ENUM_MAP` (mapa de módulo só com
  escalares; um módulo importado, que tem nativos, continua a ser
  re-importado pelo loader). `--bytecode` 79/79.

### Ronda 8 (2026-09-07, noite: zen_bind.hpp + caça a bugs)

- `libzen/include/zen/zen_bind.hpp`: bindings gerados a partir da assinatura
  C++ (header-only, C++17, sem STL). `bind::def_fn<&f>(vm, "nome")` e
  `bind::def_class<T>(vm, "Cls").ctor<A...>()|.ctor<&factory>().dtor()
  .method<&T::m>("m", flags).end()`. Converte bool/inteiros/float/double/
  `const char *`/`Value`/`T *`/`T &`, injecta um `VM *` inicial, tira a
  aridade da assinatura e produz o erro com o nome e o índice do argumento
  (`twice: argument 1 must be an int`). Uma função livre cujo 1.º parâmetro
  é `T *`/`T &` regista-se como método (o receptor entra nesse slot).
  A API crua (`def_native`, `ClassBuilder`) fica igual e é o que o header usa
  por baixo: varargs, kwargs e retornos múltiplos continuam à mão.
  Cobertura: teste 18 do test_embedding (98 checks); `tex_zen.cpp` e
  `glue_zen.cpp` portados como prova (números iguais: glue native 6,70
  ms/frame contra 3,38 do C++; texmark 55 400 sprites a 60 fps).
- Caça a bugs (ASan/UBSan + libFuzzer + fuzzer de mutação): `fuzz_zen`
  804 k execuções e `fuzz_embedding` 167 k sem uma única falha; a suite
  passa 79/79 nos quatro modos. O fuzzer de mutação encontrou um caso real
  de UB: `memcpy(dst, nullptr, 0)` ao crescer os campos de uma instância sem
  campos nenhuns (dois sítios no `vm_dispatch.cpp`) e a mesma forma em
  `array_copy`. Corrigido com guarda `n > 0 && src`.
- O critério do fuzzer de mutação estava errado: contava `[zen runtime
  error]` (erro de script, que é o comportamento certo) como crash, o que
  enterrava o achado real em 70 falsos positivos. Agora só sinais e relatórios
  do sanitizer contam.

### Plano para a próxima sessão (por ordem)

1. Validar: `cd build_release && ninja`, suite normal + `--stress-gc`, bench
   intercalado (script: best-of-3 dos 5 cross_lang + 11 microbench).
2. **Custo por chamada restante (~12,6 vs Lua ~9,8 ns)**: o que sobra é a
   cadeia `*ip` → tabela → jump indirecto duas vezes (CALL, RETURN) mais
   8 stores no frame. Ideias por medir: (a) `ret_reg`/`ret_count` num só
   `uint32`; (b) não escrever `new_frame->ip` no push (só é lido por
   stack traces/SAVE_IP — verificar se algum caminho lê `frame->ip` sem
   SAVE_IP antes, p.ex. GC/erros dentro do callee usam `ip` local?);
   (c) OP_RETURN fast path testar `nresults==1` já em compile-time (opcode
   `RETURN1`?) — provavelmente marginal.
3. **method_call vs Wren (0,131 vs 0,109)**: perfil por opcode do
   method_call; ver se `self.x` no callee (GETFIELD_IDX) e o `INVOKE_VT_R`
   têm branches evitáveis (p.ex. `is_instance` + `slot < vtable_size` +
   `is_closure` + arity: 4 testes — fundir em 1 comparando `klass` com um
   cache inline por call-site? Requer escrever no bytecode: word2 tem
   sel+name_ki, não há espaço → só com 3ª palavra).
4. **binary_trees vs Wren (0,266 vs 0,245)**: alocação — `new_instance`
   + `fields` array; ver se `ObjInstance` com campos inline (uma alocação)
   já está feito (memória diz que era 2 alocações).
5. **Globais de módulo em loops** (for_loop globais 0,158 vs locais 0,064):
   continua a ser a maior diferença relativa. Ideia segura: no top-level,
   `while`/`for` cujo corpo só chama funções que não escrevem essas globais
   (`fn_written_global_count_` já existe) → copiar para registos e escrever
   de volta à saída. Avaliar risco vs ganho (só afecta scripts sem `def`).
6. **Integração engine (Kinetix2D/Radion)**: modelo mínimo em
   tests/manual/bunnymark_raylib/bunny_zen.cpp (`def_native` +
   `call_global`); padrão recomendado: `typed: Array[Bunny] = lista` +
   loop por índice, parâmetros anotados (`p: P`), campos anotados no corpo
   da classe (`left: Node?`) para métodos/campos O(1).
7. Docs: passar a tabela dos opcodes do README para docs/ se o site for
   regenerado (build_docs.py só lê docs/*.md).

### Plano de 2026-09-06 (feito nesta ronda, mantido para referência)

1. **Validar o dia**: `cd build_release && ninja`, `ZEN=build_release/bin/zen
   ./run_tests.sh`, `./run_tests.sh --stress-gc`; correr os 4 benchmarks
   (`tests/manual/cross_lang_bench/zen/*.py`) e `tests/manual/microbench`
   para ter a baseline da máquina nesse dia (varia 8-40% entre sessões:
   comparar sempre intercalado, nunca com números antigos).

2. **Custo por chamada (~15 ns vs Lua ~9)** — o que sobra em fib/method_call:
   - guardar `constants` e `upvalues` no `CallFrame` ao empurrar o frame
     (`new_frame->constants = fn->constants; new_frame->upvalues =
     cl->upvalues`) e fazer `LOAD_STATE` ler só do frame (hoje: 2 loads
     dependentes `frame->func->constants` e `frame->closure->upvalues`).
     Sítios: todos os `new_frame->closure = cl` em vm_dispatch.cpp
     (OP_CALL fast+slow, class __init__, OP_INVOKE fast+slow, INVOKE_VT,
     INVOKE_VT_FAST, SUPER_INVOKE, CALL_GENERIC, INVOKE_GENERIC), vm.cpp
     (call_global, call_fn, run, fibers). Medir com call_f0/call_m_typed.
   - no fast path de OP_CALL/INVOKE, saltar o loop de "marcar strings
     partilhadas" quando `nargs == 0`.
   - juntar `frame_count >= kMaxFrames` + `CHECK_STACK_SPACE` num só teste
     se `frames` e `stack` forem dimensionados juntos.
   Objectivo realista: 15 → 12 ns.

3. **`INVOKE_VT` com receptor noutro registo** (`b.m()` com `b` local gera
   `MOVE base = b` + INVOKE): opcode `OP_INVOKE_VT_R` A=base, B=receptor,
   C=nargs, word2 = sel/nome — a VM copia o receptor para `base` ela
   própria: um dispatch a menos por chamada de método em locais (foreach,
   `self.left.check()` não, esse já é temp). Ver `dot_expr` ramo
   `obj_is_local` em compiler_expressions.cpp.

4. **Anotações de campos na classe** (`left: Tree = None`, `left: Tree?`):
   alimentar `class_field_class_` explicitamente (hoje só por inferência de
   construtores). Ver `class_field_literal`/CLASSFIELDDEF em
   compiler_statements.cpp (corpo da classe) — decidir sintaxe do `?`.

5. **Comprehensions** ainda usam FOR_ITER+JMP: passar para OP_FOR_NEXT
   (mesma transformação que for_statement; grep `emit_for_iter`).

6. **Globais de módulo em loops** (for_loop globais 0,156 vs Wren 0,143):
   só se sobrar tempo — GETGLOBAL/SETGLOBAL por acesso; hipótese barata:
   `while` no topo do módulo copiar globais lidas-e-escritas para registos
   não é seguro sem análise de chamadas; provavelmente deixar.

7. **Verificar `x is not None`**: confirmar como é analisado (pode estar a
   ler `x is (not None)`); se for bug, corrigir em comparison()/Pratt e
   ligar ao OP_JMPIFNIL.

8. **Docs**: docs/ (build_docs.py) — listar os opcodes novos (2.5): CALLGLOBAL,
   FORPREP/FORLOOP, INVOKE_VT 2 palavras, LTI/LEI/GTI/GEI/EQI/NEI JMPIFNOT,
   JMPIF*NIL, FOR_NEXT, GETFIELD_IDXC/SETFIELD_IDXC; e a semântica de
   "tipo estático é dica, nunca promessa".

9. **Wren**: recompilar `wren_cli` (fontes em
   /media/projectos/projects/languages/wren-0.4.0) para voltar a ter a
   coluna Wren nos microbenchmarks.

10. **Integração engine (Kinetix2D/Radion)**: o host do bunnymark
    (tests/manual/bunnymark_raylib/bunny_zen.cpp) é o modelo mínimo de
    embedding: `def_native` + `call_global`; padrão de script recomendado:
    `typed: Array[Bunny] = lista` + loop por índice, parâmetros anotados
    (`p: P`) para campos/métodos O(1).

## Round 9 — edge cases contra CPython (2026-09-08)

Encontrados a testar limites numéricos e strings contra o CPython. Nenhum
está corrigido.

### 1. Ternário avalia sempre os dois ramos (GRAVE) — CORRIGIDO

```python
def boom():
    print("BOOM")
    return 1
x = boom() if False else 2     # imprime BOOM; CPython não
```

Python garante avaliação preguiçosa, e código real depende disso:
`x[0] if x else default`, `n // d if d else 0` — o segundo rebenta com
divisão por zero no zenpy.

Causa: em `a if c else b` o parser chega ao `if` com `a` **já emitido** —
`ternary_expr()` recebe `left` como registo pronto. Corrigir implica
descartar o código de `a` (`shrink_to`) e re-emitir dentro do ramo
verdadeiro, o que precisa da posição do lexer **antes** de `a`, não a que
está guardada (que é depois do `if`). Tentado e revertido: a posição errada
faz o ramo verdadeiro reavaliar a condição.

O zenvm está correcto aqui (`x != 0 ? 10 / x : "safe"` não rebenta).

### 2. `-9223372036854775808` parseado como `-9223372036854775807` — FORA: só o literal exacto de INT64_MIN; usar `-0x8000000000000000`

O literal do mínimo de int64 perde uma unidade. O lexer lê o valor absoluto
(9223372036854775808, que não cabe em int64 com sinal) antes de aplicar o
menos unário. O zenvm acerta.

### 3. Overflow de int silencioso, e diferente do CPython — FORA: limite documentado (64 bits)

`9223372036854775807 + 1` dá `-9223372036854775808` (wrap). O CPython
promove a inteiro arbitrário. Decisão de desenho legítima — o zen não tem
bignums — mas não está documentada e não há aviso.

### 4. Strings são bytes, não caracteres — FORA: limite documentado (strings são bytes)

`len("héllo")` dá 6 (CPython: 5), e `"héllo"[1]` devolve meio byte UTF-8.
O zenvm tem o mesmo comportamento, portanto é consistente entre os dois,
mas diverge do Python. Há um módulo `utf8`; o que falta é `len`/indexação
serem conscientes de UTF-8, ou a divergência ficar documentada.

Testes usados: tmp/ (não commitado) — reproduzir com
`print(len("héllo"))` e o exemplo do ternário acima.

## Round 10 — o que passou e o que falta (2026-09-08)

Continuação do round 9, a varrer áreas que ainda não tinham sido testadas
contra o CPython lado a lado.

### Passou tudo (nenhuma divergência)

- **Colecções**: índices negativos, fatias fora de limites (`a[5:]`, `a[-10:]`),
  cópia por fatia, igualdade, chaves de tipos diferentes no mesmo dict
  (`d[1]` e `d["1"]` distintos), `get` com default, `sorted`/`reversed`/
  `min`/`max`/`sum`/`any`/`all` incluindo os casos vazios.
- **Closures e funções**: captura por chamada num ciclo, closures aninhadas
  três níveis, defaults, `*args`, recursão a 100 níveis.
- **Classes**: herança a três níveis, `super().__init__`, `super().method()`,
  despacho virtual através de um método da base, `isinstance` em toda a
  cadeia, `__eq__`/`__lt__`/`__add__`/`__str__`, e `sorted` a usar `__lt__`.
- **Aliasing de strings**: o `OBJ_FLAG_SHARED` aguenta os casos que o podiam
  furar — string guardada numa lista antes de ser estendida, usada como
  chave e depois reatribuída, num campo de instância, e alias local dentro
  de uma função. Todos batem certo com o CPython.
- **Stress**: recursão infinita dá "stack overflow" limpo, não crash;
  100k estruturas cíclicas não incomodam o GC; 2M elementos numa lista em
  0.09s/51MB; 500k entradas num dict em 37MB.

### 5. `next()` não existe — CORRIGIDO

```python
g = gen()
print(next(g))     # attempt to call non-function (got nil)
```

Geradores funcionam em `for`, em comprehensions e em generator expressions
(`sum(v for v in gen())`) — só falta o builtin que os consome um a um. É a
forma de usar um gerador como stream, que é metade da razão para os ter.

### 6. `list(generator)` falha — CORRIGIDO

```python
print(list(gen()))    # list: object is not iterable
```

`list()` aceita array, map e set (builtin_base.cpp: a verificação é
`is_array`/`is_map`/`is_set`), e um gerador não é nenhum deles. `[v for v in
gen()]` funciona e produz o mesmo, portanto é só a conversão directa que
falta.

### 7. Tuplos são listas — FORA: limite documentado (tuplos são listas; chaves de dict e set já por valor)

`(1, 2)` produz um array, `type()` diz "list", e `(1,2) == [1,2]` é True
(CPython: False). Decisão de desenho defensável — um tipo a menos — mas
divergente, e código Python que usa tuplos como chaves de dict ou que
distingue os dois tipos vai comportar-se de outra forma.

Resolvido em parte: como chave de dict ou membro de set uma lista tem hash e
igualdade por valor, como um tuplo (`memory.cpp`: `array_key_hash`,
`keys_equal`), e `d[(x, y)]`, `(x, y) in s`, `pop`, `del` acham a entrada com
um tuplo novo igual. Fica: `type()` diz list e `(1,2) == [1,2]`.

## Round 11 — achados a fazer os packs de assets no animator (2026-12-03)

Encontrados pelos agentes que escrevem os scripts dos packs (`kinetix2d-games/packs/*`) e reproduzidos
com o `zen` da linha de comandos (`animator/build/zen`, zenpy `662deeb`). Cada caso é um ficheiro que se corre tal e qual.

### 8. Argumento por nome vai para o parâmetro errado, sem erro (GRAVE) — CORRIGIDO (verificado na J34)

Numa chamada de método, os argumentos por nome são resolvidos ao compilar contra **um método com o mesmo
nome de uma classe do próprio ficheiro**, e não contra o método que de facto se chama. Se esse método tem
os parâmetros noutra ordem, o valor cai no parâmetro errado e nada avisa; se não tem o nome, dá
"Unknown parameter name in keyword argument" numa chamada que está certa.

```python
# moda.py
class Fig:
    def line(self, x0, y0, x1, y1, width=1, z=0):
        print("Fig.line width", width, "z", z)
# main.py
import moda
class Pen:
    def line(self, x0, y0, x1, y1, z=0, width=1):
        return 0
moda.Fig().line(1, 2, 3, 4, z=7)     # zen: "width 7 z 0"   CPython: "width 1 z 7"
```
Sem a classe `Pen` no ficheiro sai certo. No pack do herói desenhou barras pretas de 60 px (o `z` foi para
a largura de `toon.Figure.line`). Os agentes contornam passando tudo por posição.

### 9. Função interior apanha a variável quando é definida, não quando corre — EM CICLOS CORRIGIDO NA J33

```python
def outer():
    def inner():
        return f + 1
    f = 10
    return inner()
print(outer())   # zen: "unsupported operand type(s) for +: 'NoneType' and 'int'"   CPython: 11
```
A célula da closure tem de ser a variável de `outer`, lida no momento da chamada.
J33: os fechos feitos num ciclo (`lambda: i`, `def g(): return i`, `for a, b in ...`) veem a variavel como o CPython (ligacao
tardia, `[2, 2, 2]`); o caso do exemplo (a variavel atribuida depois da funcao interior) continua a ser um erro de
compilacao claro. Teste `tests/151_loop_targets_closures.py`.

### 10. Não se troca um atributo de um módulo — CORRIGIDO nos módulos .py; num módulo nativo (`math.pi = 3`) dá erro claro

```python
import modb            # def flame(): return "orig"
def mine(): return "mine"
modb.flame = mine      # zen: "cannot set field 'flame' on this type"   CPython: troca
print(modb.flame())
```
Também `modb.CONST = 3`. Usado para configurar um módulo de fora (o pack lit-props precisava).

### 11. `json` não é o módulo do Python — CORRIGIDO (loads/dumps; dump/load, sort_keys e separators ficam em «Em falta»)

`import json` dá um dict com `parse` e `stringify`; `json.loads` e `json.dumps` não existem
("module 'json' has no attribute 'dumps'"). Faltam `loads`/`dumps` (com `indent`) como nomes do mesmo,
ou pelo menos a mensagem a dizer `parse`/`stringify`. O SCRIPTS.md do animator dá a entender o contrário.

### 12. "Too many registers needed" numa expressão comprida — CORRIGIDO na J33

Uma soma de 200 parcelas, ou uma lista literal de 150 elementos, não compila:
```python
def big(a, b, c):
    return (a * 0 - b * (c + 0)) + (a * 1 - b * (c + 1)) + ...   # 200 parcelas
# [line 2] Error at '41': Too many registers needed (expression too complex).
```
Uma cadeia de `+` à esquerda só precisa de dois registos de cada vez; os temporários de cada parcela não
são libertados. A mensagem aponta para um token do meio e não diz a função. No pack dungeon apareceu numa
função de desenho grande, com o erro numa linha inocente; partir a função resolveu. Ao lado: mais de ~200
variáveis locais dá "Too many local variables" (o CPython não tem limite).

### 13. Um nome que não existe vale `None` em vez de `NameError` (GRAVE; CORRIGIDO na J31)

```python
def f():
    return nome_que_nao_existe + 1
print(f())   # zen: "unsupported operand type(s) for +: 'NoneType' and 'int'"   CPython: NameError: name 'nome_que_nao_existe' is not defined
```
O erro aparece longe da causa e não diz o nome. Caso real (pack lit-props): um módulo usava `json["parse"]`
sem `import json` e deu "'NoneType' object is not subscriptable".
**Correcção (J31):** a ranhura de uma global que o compilador cria nasce "por definir" (um nil com uma marca, a que o
modo strict já usava) e `OP_GETGLOBAL`, `OP_GETGLOBAL_AUG` e a chamada de uma global (`CALLGLOBAL`) levantam
`NameError: name 'x' is not defined`; o teste está na leitura (um `type == NIL`, só então a marca), sem instrução
nova (o `OP_CHKDEF` do strict deixou de ser emitido). Um .zbc carrega as globais por definir também. Ao ligar isto
apareceram testes que liam `nil`, `true` e `false` sem erro (`30_json.py`, `42_gc_torture3.py`) e um erro real do
compilador (123). Teste: `tests/143_name_error.py`.

### 14. `os` não é o módulo do Python: não há `os.path` — CORRIGIDO (exists, isfile, isdir, join, basename, dirname, splitext; abspath, split, getsize, normpath em «Em falta»)

`import os` dá um dict; `os.path.exists(p)` falha com "module 'os' has no attribute 'path'" (o que existe é
`os.isfile`). Como o `json` (11): faltam os nomes do Python (`os.path.exists`, `isfile`, `isdir`, `join`,
`basename`, `dirname`) como nomes do mesmo, ou a mensagem a dizer o que há.

### Verificado e que NÃO é bug
Os módulos têm cada um as suas globais (`NAME` e `build` de um módulo importado não tapam os do
script, na linha de comandos e no `run_script` do animator). O `API.md` dos packs dizia o contrário.

## Round 12 — o GC passa `nullptr` aos destrutores nativos; falta uma bateria de testes sob pressão do GC (2026-12-04)

Para amanhã (2026-12-05): o foco é o zenpy, com uma bateria de testes extra. Os achados desta semana (J17, J17b,
J19, J20) mostram que o animator faz ao zenpy muito mais força do que os jogos (scripts escritos por modelos, mais de
700 scripts nos packs, centenas de imagens por corrida), e que os testes não cobriam esses caminhos.

### 15. Crash: o destrutor de um ficheiro que ficou aberto recebe uma VM nula (desde o commit inicial `5bcb9ff`) — CORRIGIDO (`5d5ddae`, J23)

`gc_collect` (`libzen/src/memory.cpp` ~2287) tira a VM do GC (`gc->vm = nullptr`) para não começar outra colecta a
meio, e a limpeza passa esse `gc->vm` aos destrutores (`memory.cpp` ~1669 e ~2137; as structs nativas recebem
`nullptr` à força, ~2107). O `file_dtor` (`builtin_io.cpp` ~76) e o `base_file_dtor` (`builtin_base.cpp` ~65) usam
a VM para fechar um ficheiro que o script não fechou: `vm->callbacks()` com `vm == nullptr` dá SIGSEGV.
```python
for i in range(100000):
    t = open("/tmp/x.txt").read()   # sem close: o File fica para o GC
    junk = [0] * 1000               # alocacoes que disparam colectas
```
Caso real: o pack vfx (`kinetix2d-games/packs/vfx/PROGRESS.md` ~231-236): o animator morreu a meio de um
`run_script` longo, sem nada no log. Reproduzido e confirmado com o gdb na J20 do animator (`rax=0` em
`zen::file_dtor`). O prisma3d e o Kinetix não o vêem porque os scripts dos jogos não abrem ficheiros com `open()`.
- **Remendo no animator (tirar quando isto estiver corrigido):** `animator/src/script/ScriptVm.cpp`,
  `giveSweepAVm`: usa o gancho `extra_mark` para devolver a VM ao GC antes da limpeza. Mexe em campos internos
  (`GC::vm`, `extra_mark`).
- **Correcção certa:** os destrutores recebem a VM verdadeira (a limpeza só liberta, nunca aloca, por isso não começa
  outra colecta); e, por defesa, `if (!vm)` nos destrutores que a usam.

### 16. Bateria de testes extra (o trabalho de amanhã) — FEITO (ver as Rondas 13 e 14)
- Correr todo o `run_tests.sh` também com `ZEN_DEBUG_STRESS_GC` (uma colecta a cada alocação): existe em
  `libzen/include/zen/debug.h`, mas nenhum teste corre nesse modo.
- Testes de objectos nativos libertados pelo GC: ficheiros abertos sem `close`, `with` a meio de uma excepção,
  structs nativas, Images do host, módulos com estado; sob pressão do GC e com ASAN.
- Os 714 scripts dos packs e dos exemplos do animator como bateria de compilação (`zen --check`), e os do animator a
  correr de verdade (no animator, `TEST_SCRIPT_RUN`).
- Fuzz do compilador (os registos, os blocos `try`/`with`/`except` aninhados, as funções aninhadas) com ASAN.

### 16b. Decidido com o utilizador (2026-12-04): fica o zenpy, e faz-se funcionar — DECIDIDO e FEITO
Não se muda para C# (Roslyn e .NET pesados, um script não se pára a meio, a web e o Android ficam difíceis, e os modelos
escrevem melhor Python). O esforço vai para a qualidade e o desempenho do zenpy. Se, depois da bateria, os modelos
continuarem a dar com bugs do zenpy ao fazer packs, a alternativa a estudar é meter o CPython no animator, não o C#.

O primeiro ponto da bateria:
- **Testes diferenciais contra o CPython:** um conjunto de scripts (os de `tests/`, os dos packs que só usam Python
  puro, e scripts gerados ou escritos para cada área: argumentos por nome, classes com métodos do mesmo nome, closures,
  `try`/`with`/`except` aninhados, módulos, dicts, fatias, f-strings) corre no `python3` e no `zen`, e a saída compara-se
  linha a linha. Cada diferença é um bug ou um desvio documentado em `docs/zenpy_python_compat.md`. Um script
  (`tools/diff_cpython.py`) que corre tudo e diz as diferenças, para correr sempre antes de um merge.
- **Desempenho:** o `benchmark_vs_python.py` com os scripts reais dos packs (os mais pesados do vfx e do dungeon), com
  os números guardados para se ver se uma mudança piora.

### 17. Ainda por ver (achados na J20, não investigados) — CORRIGIDO (1 e 3); o 2 é por desenho (RuntimeError num ficheiro fechado)
- `with open(p) as f: d = json.parse(f.read())` deixa `d` como `bool` fora do `with`.
- Ler ou escrever num ficheiro já fechado dá `RuntimeError` (Python: `ValueError`).
- Uma função aninhada que captura uma local declarada dentro de um `try`: o handler fecha os upvalues a partir do
  `close_reg`, que fica abaixo dessa local (J19, não verificado).

## Round 13 — a bateria, parte 1 (2026-12-05)

### O `try` não é o problema
Pergunta do utilizador: se o `try` for o problema, tira-se. Não é: o achado mais grave (18) dá-se com um `for` e um
`if`, sem `try`. Dos achados confirmados até aqui só o 24 é mesmo do `try`.

### 18. Uma local declarada a meio de um ciclo era escrita por cima na volta seguinte (GRAVE) — CORRIGIDO (`dff7524`)
```python
def f():
    for i in range(3):
        a = abs(-i - 100)
        if i == 0:
            x = 5
    return x
print(f())   # zen: 102   CPython: 5
```
A local recebia um registo que o código anterior do ciclo usava como temporário. Dava-se também com
`a, b = 1, 2`, `z: int = 9`, e em `try`/`except`/`finally` dentro de um ciclo. Agora o ciclo exterior reserva os
registos dos nomes que o corpo atribui (`Compiler::reserve_loop_locals`).

### 19. `def` ou `const` dentro de um bloco perdia-se depois do bloco (GRAVE) — CORRIGIDO (`dff7524`)
```python
if True:
    def top():
        return 1
print(top())   # zen: 'NoneType' object is not callable   CPython: 1
```
Também dentro de funções (`if`, `try`, `with`, ciclos). Agora é da função, ou do módulo.

### 20. `dict | dict` e `|=` davam `0`, sem erro (GRAVE) — CORRIGIDO (`ea59cd5`)
`print({"a": 1} | {"b": 2})` -> zen `0`. Ver `tests/diff/25_dicts_sets.py`. Agora `|`, `&` e `^` sobre operandos que
não suportam dão `TypeError: unsupported operand type(s) for |: 'dict' and 'dict'`. A junção de dicts não foi
acrescentada (é uma função nova; ver "Em falta"). Teste `tests/114_bit_operands.py`.

### 21. Acrescentar chaves a um dict enquanto se itera nunca acabava (GRAVE) — CORRIGIDO
CPython: `RuntimeError: dictionary changed size during iteration`. zen: o ciclo não acabava **e a memória crescia sem
limite**: em 2026-12-05 09:16 o bloco `mutate()` de `tests/diff/25_dicts_sets.py`, corrido pelo diferencial, chegou a
11,7 GB, o OOM killer matou-o e o VS Code caiu com ele. `tools/diff_cpython.py` passou a limitar cada processo a 1 GB.
A primeira correcção (`7cf9e26`, uma comparação do tamanho por passo) custava 16 a 19% no `foreach_dict` e foi
revertida (`65599e7`).
Agora o ciclo guarda onde a tabela acabava quando começou e nunca passa daí (`iter_steps.h`); só no fim vê se ela
cresceu e dá `RuntimeError`. No `foreach_dict` fica **8,8% mais rápido** do que antes (melhor de 21, 0,1579 -> 0,1440 s,
carga 1,9); `foreach`, `forrange`, `for_loop_local`, `fib` e `method_call` entre -0,1% e +1,9%.
Diferenças do CPython: o erro vem depois de percorrer as entradas que havia no início (não no passo seguinte); sair do
ciclo antes disso não dá erro; num **set** só há erro quando a tabela tem de crescer (até lá os elementos novos podem
ser visitados, e o ciclo acaba sozinho). `d.clear()` e `s.clear()` passaram a guardar a memória da tabela.
Teste `tests/115_dict_grows_while_iterating.py`.

### 22. `e` de `except ... as e` lido depois do bloco vale `None` (menor) — FORA: só difere onde o CPython dá erro (`UnboundLocalError`); deixado por desenho
```python
e = "global"
def s():
    try:
        raise ValueError("v")
    except ValueError as e:
        pass
    return e
print(s())        # zen: global   CPython: UnboundLocalError
```
Sem a global dá `None` (em strict `NameError`); com uma local `e = "antes"` acima do `try` dá `antes`. O nome do
`except` sai do âmbito no fim do bloco e a leitura seguinte vai ao nome de fora. Só difere onde o CPython dá erro.
O mesmo acontece a ler uma local antes de a atribuir quando há uma global com o mesmo nome (strict: dá a global).

### 23. O bug 12 só está corrigido em parte (menor) — CORRIGIDO na J33
J33: o resultado de um operador binario, de uma comparacao ou de um ternario fica no registo de um operando temporario
(`result_reg`), o `return` e o `if`/`elif` libertam o seu registo: 300 termos, 300 `and`/`or`, 300 `elif` compilam.
Teste `tests/150_long_formulas.py`; `tests/errors/too_many_registers.py` usa agora listas aninhadas.
```python
def f(a):
    return (a * 0 - 1) + (a * 1 - 1) + ... + (a * 41 - 1)     # com `- b * (c + i)`, 42 termos já não compilam
```
zen: `Too many registers needed in function 'f' (defined at line 1): split the function or the literal.` CPython: o
valor. Todos os limites abaixo dão um erro de **compilação**, nunca um valor errado. Medidos no release de `9cbe4f1`
(o binário de antes das correcções, `2b68ca5`, tem exactamente os mesmos):

| caso | passa | falha | mensagem |
|---|---|---|---|
| termos `(a * i - b * (c + i))` somados | 41 | 42 | Too many registers |
| `a + a + ... + a` | 250 | 251 | Too many registers |
| `or` ou `and` de comparações | 247 | 248 | Too many registers |
| soma de locais (numa função) | 125 | 126 | Too many registers |
| `str(a) + str(a) + ...` | 125 | 126 | Too many registers |
| dict literal `{"k0": k * 0, ...}` | 123 | 124 | Too many registers |
| lista literal `[k + 0, k + 1, ...]` | 373 | 374 | **Too many arguments** (a mensagem engana) |
| `if a == 0: return 0` / `elif ...` | 123 | 124 | Too many registers (ver 51) |
| locais numa função | 200 | 201 | Too many local variables |
| argumentos numa chamada, ou parâmetros | 63 | 64 | Too many arguments |
| `(a + (a + (a + ...)))` | 99 | 100 | Expression nested too deeply |

Literais só com constantes não têm este limite (5000 numa lista, 2000 num dict). Globais no topo: 5000 passam.
Nas cadeias de operadores cada termo fica com pelo menos um registo; a alocação é a de `parse_precedence` e dos
operadores binários (`compiler_expressions.cpp`), não investigada.

### 24. Fecho sobre uma local declarada num `try` fica com o valor antigo depois de uma excepção (GRAVE) — CORRIGIDO
```python
def f():
    try:
        x = 1
        def g():
            return x
        raise ValueError("a")
    except ValueError:
        x = 2
    return g()
print(f())   # zen: 1   CPython: 2
```
O handler fecha os upvalues a partir de `close_reg` (`try_statement`), que ficava abaixo da local (secção 17).
Dava-se o mesmo com `with`. Agora o `try` e o `with` reservam os registos dos nomes que atribuem abaixo do
`close_reg`, como os ciclos (`Compiler::reserve_region_locals`). Teste `tests/113_try_with_closures.py`.

### 25. `~`, `<<` e `>>` sobre o que não é número dão um valor sem erro (GRAVE) — CORRIGIDO na J34 (`~`, `<<`, `>>` dão TypeError; teste 163)
`print(~"a", "a" << 1, [1] >> 0)` -> zen `-1 0 0`; CPython: `TypeError`. `OP_BNOT`, `OP_SHL`, `OP_SHR`
(`vm_execute.inl`): `to_integer` dá 0.

### Achados do diferencial (26 a 39), reproduzidos sozinhos no `zen` release de `7cf9e26`; nenhum corrigido
"strict" é o `zen` com `set_strict(true)`, como o animator o corre. Os locais no código são prováveis, vistos só por `grep`.

### 26. `<=`, `>=`, `<`, `>` entre sets dão o valor errado (GRAVE) — CORRIGIDO (J30)
```python
a = {1, 2, 3}; b = {1, 2}
print(a <= b, a >= b, b <= a, b < a, a > b, a < a, a <= a)
print({1} < {1, 2})
```
zen: `True True True False False False True` e `False`. CPython: `False True True True True False True` e `True`.
`OP_LT`/`OP_LE` (`vm_execute.inl` ~1659).

### 27. `xs += [x]` faz uma lista nova: quem partilha a lista não vê (GRAVE) — CORRIGIDO (`2222b6a`)
```python
def add(xs):
    xs += [9]
x = [1]; add(x); print(x)
```
zen: `[1]`. CPython: `[1, 9]`. O mesmo com `b = a; a += [4]` e com um atributo (`alias = c.items; c.items += [1]`).
**Correcção:** o `+=` compila para `OP_ADD_AUG`, que usa o mesmo código do `OP_ADD`; só com uma lista à esquerda (e uma
lista ou string à direita) a lista cresce no lugar. Bytecode 2.16. Ver o 58 (tuplos).

### 28. Atribuição em cadeia com um tuplo (GRAVE; CORRIGIDO na J33: erro claro em vez de um valor errado)
```python
a, b = c = 1, 2
print(a, b, c)            # zen: 1 2 1        CPython: 1 2 (1, 2)
```
`u, v = v, u = 1, 2` e `c = a, b = 3, 4` dão `ValueError: too many values to unpack` (o segundo, em strict,
`NameError: name 'a' is not defined`). `x = y = 5` está certo.
J33: `a, b = c = 1, 2` (alvos em lista e um tuplo sem parêntesis) dá um erro de compilação que diz para pôr parêntesis; com parêntesis dá o que o CPython dá. Teste `tests/154_chained_assignment.py`.

### 29. `strip`, `lstrip` e `rstrip` ignoram o argumento (GRAVE) — CORRIGIDO (`2222b6a`)
`print("xxaxx".strip("x"), "--a".strip("-"))` -> zen `xxaxx --a`; CPython `a a`. `str_strip` (métodos de string).
**Correcção:** em `78e5215` o `strip` já usava o argumento; eram o `lstrip` e o `rstrip` que o ignoravam. Agora os três
usam-no, e um argumento que não é string nem `None` é `TypeError`.

### 30. `__repr__` de uma classe não é usado (GRAVE) — CORRIGIDO (J30, bug 109)
```python
class R:
    def __repr__(self): return "R()"
print(R(), str(R()), f"{R()}", [R()])
```
zen: `<R instance> <R object> <R object> [<R instance>]`. CPython: `R() R() R() [R()]`. Com `__str__` e `__repr__`,
`repr(x)` e `f"{x!r}"` dão o `__str__`, e `[x]` dá `[<P instance>]`. `py_append_value` (`builtin_base.cpp` ~1707).

### 31. `__bool__` e `__len__` não contam para a verdade de um objecto (GRAVE) — CORRIGIDO (J33)
```python
class V:
    def __bool__(self): return False
print(bool(V()))          # zen: True     CPython: False
```
`if V():` entra. O mesmo com uma classe só com `__len__` que devolve 0. Corrigir mexe no teste de verdade das
instâncias: o custo tem de ser medido.

### 32. `__hash__` e `__eq__` não contam nas chaves de um dict (GRAVE) — CORRIGIDO (J33; na J34 também `hash()` e `x in lista`)
```python
class V:
    def __init__(self, x): self.x = x
    def __eq__(self, o): return self.x == o.x
    def __hash__(self): return self.x
d = {V(1): "a"}
print(d.get(V(1)))        # zen: None     CPython: a
```
Corrigir mexe na procura em dicts com chaves que são instâncias: o custo tem de ser medido.

### 33. Um índice de fatia que não é um inteiro é ignorado (GRAVE) — CORRIGIDO na J34 (TypeError; teste 163)
```python
a = [0, 1, 2, 3]
print(a[True:3], a[False:True], a["x":3], a[1.5:3])
```
zen: `[0, 1, 2] [0, 1, 2, 3] [0, 1, 2] [0, 1, 2]`. CPython: `[1, 2] [0]` para os dois primeiros e `TypeError` para
os outros. (`a[True]` dá um erro claro.)

### 34. `%` com argumentos a mais, `%%` e `%(nome)s` (GRAVE) — CORRIGIDO (`%(nome)s` na J33; `%` com argumentos a mais dá TypeError na J34; `%%` sem argumentos FORA)
```python
print("%s" % (1, 2))                       # zen: 1            CPython: TypeError (not all arguments converted)
print("%%" % ())                           # zen: %%           CPython: %
print("%(a)s-%(b)d" % {"a": "x", "b": 2})  # zen: %(a)s-%(b)d  CPython: x-2
```
`zen_percent_format` (`builtin_base.cpp` ~2213). (`"%s" % [1, 2]` dar `1` vem de os tuplos serem listas.)
J33: `%(nome)s` com um dict funciona (`tests/155_percent_mapping.py`); o `KeyError` sai quando falta a chave.

### 35. `repr` de uma string não escapa nada (GRAVE) — CORRIGIDO
`print(repr("it's"), repr("a\nb"), repr("back\\s"))` -> zen: `'it's'`, depois uma mudança de linha verdadeira
dentro das plicas, e `'back\s'`. CPython: `"it's" 'a\nb' 'back\\s'`. O mesmo dentro de listas e dicts.
`py_append_value` (`builtin_base.cpp` ~1722).

### 36. O `KeyError` que a VM levanta leva as plicas no texto e em `args` (GRAVE, só em strict) — CORRIGIDO na J34 (o modo strict usa `raise_key_error`: `'b'` e `5`, `args[0]` é a chave; teste em `test_embedding`)
```python
try:
    {}["falta"]
except KeyError as e:
    print(str(e))         # zen: ''falta''    CPython: 'falta'
try:
    {}[5]
except KeyError as e:
    print(e.args)         # zen: ['5'] (string)   CPython: (5,)
```
`raise KeyError("x")` escrito no script está certo.

### 37. `"%s" % obj` com uma instância dá `float modulo by zero` (menor) — CORRIGIDO (`f12b703`)
```python
class V:
    def __str__(self): return "(v)"
print("%s" % V())         # CPython: (v)
```
`f"{V()}"` e `str(V())` dão `(v)` (confirmado numa classe que também tinha `__mul__`).

### 38. Um set vazio escreve-se `{}` (menor) — CORRIGIDO
`print(set())` -> zen `{}`; CPython `set()`.

### 39. `f"{True:5}"` formata a palavra e não o número (menor) — FORA: quirk do CPython
zen `True ` ; CPython `    1`. `f"{True:d}"` está certo.

### 40. Um erro de argumentos numa chamada dentro de um `try` acaba o script em silêncio (GRAVE) — CORRIGIDO
```python
import dmod_a                         # tests/diff/mods
print("s")
try:
    dmod_a.line(1, q=1)
except TypeError as e:
    print("T", e)
print("end")
```
zen: `s` e sai com código 1, **sem nenhuma mensagem**; não passa pelo `except`. CPython: `s`, `T line() got an
unexpected keyword argument 'q'`, `end`. O mesmo com argumento em falta ou repetido, num método (`o.area(w=1)`), num
construtor por variável (`K(q=1)`), numa função por variável, em `f(**d)`, e ao escrever numa propriedade nativa só
de leitura (`p.stdout.closed = 1`). Fora de um `try` a mensagem aparece. Era um `return;` em `vm_execute.inl` depois
de `bind_keyword_args` (três sítios) e de `instance_set_attr`; agora é `ERROR_EXIT()`, com o `ip` guardado antes para
o `try` da própria função ser encontrado. O mesmo `return;` depois de `call_make_struct` e de `property_get` também
foi trocado (visto no código; o teste não passa por esses dois). Só mudam ramos de erro.
Teste `tests/116_kwarg_error_in_try.py` (antes: código 1 sem mensagem; depois passa).

### 41. `lambda i=i:` dentro de uma compreensão não guarda o valor (GRAVE; CORRIGIDO na J31)
```python
def mk():
    return [lambda x, i=i: x + i for i in range(3)]
print([f(10) for f in mk()])     # zen: [12, 12, 12]   CPython: [10, 11, 12]
```
Também `[lambda k=i * 2: k for i in range(3)]` -> `[4, 4, 4]`, e no topo do módulo. Num ciclo `for` normal está
certo (`zenpy_python_compat.md` diz que cada `lambda` guarda o seu `i`).
**Correcção (J31):** o valor por omissão de uma `lambda` vive num local escondido que só se fecha no fim do bloco; o
elemento de uma compreensão não tinha bloco, por isso era um só para todas. Agora cada elemento tem o seu âmbito.
Teste: `tests/146_lambda_default_comprehension.py`.

### 42. `del d["no"]` de uma chave que não existe não dá erro, mesmo em strict (GRAVE) — CORRIGIDO (`2222b6a`)
CPython: `KeyError: 'no'`.

### 43. `lista.index(x)` de um valor que não está dá `-1` (GRAVE) — CORRIGIDO (`2222b6a`)
`xs = ["a", "b", "c"]; print(xs[xs.index("zz")])` -> zen `c`; CPython `ValueError`. Em `str.index` há erro.
O `index_of` (nome do zen) continua a dar `-1`.

### 44. `-` sobre uma string, lista, dict ou função dá um número (GRAVE) — CORRIGIDO (`f12b703`)
`print(-"a", -[1], -None, -{}, -True)` -> zen `-0.0 -0.0 -0.0 -0.0 -1.0` (os dois modos); CPython: `TypeError`, e
`-True` é `-1`. `OP_NEG` (`vm_execute.inl` ~1156).

### 45. Comparar tipos que não se comparam dá `True`, mesmo em strict (GRAVE; CORRIGIDO antes da J33, teste 153)
`print([1] < 2, "a" < 1, None < 1)` -> zen `True True True`; CPython: `TypeError`.

### 46. `float(None)`, `chr(-1)` e `0 ** -1` dão um valor sem erro (GRAVE; CORRIGIDO na J33)
zen: `0.0`, um carácter inválido e `inf` (`0.0 ** -2` também). CPython: `TypeError`, `ValueError`,
`ZeroDivisionError`. (`int(None)` e `chr(0x110000)` dão erro.)
J33: `int(None)`, `float(None)`, `chr` fora de 0..0x10FFFF, `ord` de uma string que nao tem 1 carácter e `0 ** -n` dao o erro do CPython.
Teste `tests/153_defaults_with_varargs_conversions.py`.

### 47. `json.dumps` com chaves `True`, `False`, `None` ou um tuplo escreve `"?"` (GRAVE) — CORRIGIDO na J34 (chaves bool e None; outras chaves dão TypeError; as chaves float seguem em 64)
`print(json.dumps({False: 1}), json.dumps({None: 1}))` -> zen `{"?": 1} {"?": 1}`; CPython `{"false": 1}
{"null": 1}` (um tuplo dá `TypeError`). `builtin_json.cpp` ~984.

### 48. `hasattr` e `getattr` num módulo dizem que o atributo não existe (GRAVE) — CORRIGIDO na J34 (módulos .py e nativos; `setattr` só em módulos .py; teste 164)
```python
import dmod_a
print(hasattr(dmod_a, "SCALE"), getattr(dmod_a, "SCALE", "d"), dmod_a.SCALE)  # zen: False d 2   CPython: True 2 2
```
Também em `math` e `os`. Sem valor por omissão, `getattr` dá `object has no attribute 'SCALE'`, e `setattr` num
módulo dá `setattr() needs an instance of a class`.

### 49. Classe de excepção diferente da do CPython (menor) — CORRIGIDO na J34 (assert sem mensagem, número de argumentos, `d.pop`, `set.remove`, json; `lista.remove(x)` remove o índice, por desenho)
`assert False` sem mensagem é `RuntimeError` e `except AssertionError` **não** o apanha (com mensagem apanha); número
errado de argumentos numa função é `RuntimeError` (num método é `TypeError`), com texto próprio; `set.remove` é
`ValueError` (CPython `KeyError`); `json.loads` e `json.dumps` de um objecto são `RuntimeError` (CPython `ValueError`
e `TypeError`).

### 50. Mensagens diferentes das do CPython (menor) — FORA: só o texto das mensagens, a classe está certa
Atributos (`instance of 'E' has no field 'foo'`, `'E' has no method 'bar'`, `class 'E' has no attribute 'nothing'`),
`divmod(): division by zero`, `for` sobre um int (`'for' requires an iterable ...`), atribuição a um índice fora
(`list index out of range`, falta `assignment`).

### 51. Cada comparação com um literal, e cada `return 1`, gasta um registo que não volta (menor) — CORRIGIDO nas funções; resta o topo do ficheiro com 249 ou mais condições com literal (erro claro), FORA
```python
a = 5; n = 0
if a == 5:
    n = n + 1
# ... o mesmo `if` 250 vezes, um a seguir ao outro, no topo do ficheiro
```
zen: `Too many registers needed at the top level of the file: move the code into functions or split the literal.`
CPython: `250` (ou as que forem). Dentro de uma função falha por volta do mesmo número. É menor pela regra (o erro é
claro), mas apanha código normal, sem nenhuma expressão comprida.
Registos de uma função (`zen --dis-only`) com a mesma linha repetida 20 vezes: `x = a == b` e `x = a + 1` não
crescem; `x = a == 1`, `a != 1`, `a < 1`, `a == None`, `a == "s"`, `a == True`, e os mesmos como condição de `if`,
crescem 20; `(a + b) == 1` cresce 40; `if a: return 1` cresce 20. `x = x + a == 1` repetido falha à linha 125.
Já era assim em `2b68ca5`. Local provável: `comparison` guarda o registo do literal por baixo do resultado
(`last_cmp_`, `compiler_expressions.cpp` ~1029) e `cond_false_jump` -> `emit_cond_jump` (`compiler.cpp`) só liberta o
do resultado; o `free_reg` só liberta o do topo. O `return` do literal não foi seguido no código.

### 52. `/`, `//` e `**` sobre o que não é número dão `0.0`, mesmo em strict (GRAVE) — CORRIGIDO (`f12b703`)
```python
def f(x, y):
    print(x / y)
f(None, 2)          # zen: 0.0     CPython: TypeError
```
Nos dois modos: `x / 2`, `x // 2` e `x ** 2` com `x` `None`, string, lista, dict ou instância dão `0.0`; `x % 2` dá
`0.0` com `None` ou uma instância; `2 ** "3"` dá `1.0`. Com o operando errado à direita, `2 / "ab"` diz
`division by zero` (CPython: `TypeError`). `-`, `*` e `+` entre duas variáveis dão o erro certo.
**Os nomes do Python para os operadores não contam:** uma classe com `__truediv__`, `__floordiv__` ou `__pow__` dá
`0.0 0.0 0.0` em `V(6) / 2, V(7) // 2, V(3) ** 2`, sem erro (CPython chama os métodos). Só `__div__` é reconhecido
(`name_tables.h`, `kOperatorNames`); `//` e `**` não têm nome nenhum. É o que faz falhar `tests/38_operators.py` no
CPython.
Local: os caminhos lentos de `OP_DIV`, `OP_IDIV`, `OP_POW` e o de `OP_MOD` para instâncias (`vm_execute.inl`
~950-1140) passam o operando por `to_number`, que dá 0. Já era assim em `2b68ca5`.
**Correcção:** erro `TypeError` nos ramos lentos; `__truediv__`, `__floordiv__` e `__pow__` são procurados (dois slots
de operador novos, bytecode 2.16). O `None` passa pelo ramo dos números (`is_numeric_type` inclui-o), por isso a
conversão para float desses ramos teve de mudar; custo medido em `tarefas/J28/log.md`. Não há `__rtruediv__`,
`__rfloordiv__` nem `__rpow__` (dão `TypeError`).

### 53. `x - 1` e `x + 1` com um literal dão um número onde `x - y` dá erro (GRAVE) — CORRIGIDO (`f12b703`)
```python
print([1] + 1, {} + 1, "10" - 1)    # zen: 1.0 1.0 -1.0    CPython: TypeError
y = 1
print("10" - y)                     # zen: TypeError (certo)
```
Nos dois modos. `x - 1` e `x -= 1` com `x` string, lista, dict ou instância sem `__sub__`; `x + 1` e `x += 1` com
`x` lista ou dict (a string e a instância seguem o strict, como está documentado). `None` dá o erro certo.
Local: `OP_ADDI` e `OP_SUBI` (`vm_execute.inl` ~1420-1530): o último ramo é `val_float(to_number(vb) ± imm)`, ao
contrário do que o comentário do próprio opcode pede (o mesmo resultado que `OP_ADD`/`OP_SUB`). São ramos lentos.
Já era assim em `2b68ca5`.

### 54. `tools/speed_report.sh` mede um comando que não existe como se fosse rápido (menor, ferramentas) — CORRIGIDO na J34 (`wall` dá 999 se o comando falha ou não existe, e o relatório pára se o `zen` não existe)
O relatório corre `build_release/bin/zen` com a saída deitada fora e `wall()` não olha para o código de saída. Com um
`ZEN` que não existe, `wall` dá `0,002` e `best3` `0,003` (as duas funções do script, corridas sozinhas em `bash`).
No `speed_gate.sh` isso conta como muito mais rápido do que a base e passa; no `algo_bench` as fases ficam vazias e
não são comparadas. Acontece quando o `build_release` foi configurado com outro `ZEN_BIN_DIR` (aconteceu nesta
tarefa). Depois de correr o gate, confirmar que `build_release/bin/zen` existe e é o de agora.

### 55. A função que `Compiler::compile` devolve não estava presa ao GC: o host podia ficar com um ponteiro libertado (GRAVE) — CORRIGIDO
```cpp
VM vm; vm.open_lib_globals(&zen_lib_base);
Compiler c1, c2;
ObjFunc *a = c1.compile(&vm.get_gc(), &vm, "i = 0\nwhile i < 600000:\n    t = [i, i]\n    i += 1\nprint(i)\n", "<a>");
ObjFunc *b = c2.compile(&vm.get_gc(), &vm, "print(\"b\")\n", "<b>");
vm.run(a);   // 600000; uma colecta durante este run liberta o b
vm.run(b);   // SIGSEGV (biblioteca Release, `65599e7`, código de saída 139)
```
`compile` só pára o GC enquanto compila; o `ObjFunc` que devolve não é raiz de nada até `run`, e nada em
`libzen/include/zen/compiler.h` (~296) o diz. Qualquer alocação entre o `compile` e o `run` pode libertá-lo. Confirmado
também com stress GC: depois de um só `zen_alloc` a função já não está em `GC::objects`; com `pause_depth++` continua.
O `zen` da linha de comandos não é apanhado (compila e corre logo), nem o `eval` (guarda a função num registo) nem o
`import` (só faz `malloc` antes de parar o GC); vistos no código. `VM::run(ObjFunc*)` pára o GC pela mesma razão
(`vm.cpp` ~295). Não verificado: `load_bytecode_buffer` e os hosts (animator, motor).
É o que faz falhar o `test_embedding` com stress GC (296 passam, 1 falha, "BC_VEC2 / BC_VEC3 constants round-trip",
`tests/cpp/test_embedding.cpp` ~2164, com mensagem variável): o teste chama `zen_alloc` antes de gravar a função.
**O ASAN não vê isto:** os blocos até 640 bytes vêm das listas livres da arena (`zen_arena.h`, `kArenaMaxBlockSize`) e
nunca passam por `free`, e a arena não os marca com `ASAN_POISON_MEMORY_REGION`. Com stress GC + ASAN o
`test_embedding` passa (300 de 300). Um uso depois de libertado de um objecto pequeno passa em todas as corridas com
ASAN desta tarefa.

**Correcção:** o `compile` e o `load_bytecode_buffer` guardam a função como raiz do GC (`VM::keep_function`) até a VM
morrer ou até o host a largar com `VM::release_function` (`a38460f`), por isso o host pode corrê-la mais tarde e mais do
que uma vez. O `eval` e o `import` usam o `Compiler::compile_unkept` e não guardam nada. O preço: um host que recompile
muitas vezes na mesma VM (recarregar um script) e não largue as versões antigas acumula o corpo de cada uma; o animator
precisa de `vm.release_function(function);` a seguir ao `vm.run(function);` em `ScriptVm::Impl::load`. O `compile_eval`
público continua a devolver a função solta. Testes em `tests/cpp/test_embedding.cpp`, "a compiled function survives
collections" e `test_release_function`. A cegueira do ASAN na arena continua.

### 56. `tests/81_gc_tuning.py` falha às vezes num build com stress GC (menor, testes) — CORRIGIDO (`0f79586`, J31)
O teste descobre o stress GC pelo tempo (`FULL = probe() < 0.05`). No `build-stress/` (Debug sem ASAN) o `probe` dá
0,040 a 0,060 s: quando fica abaixo de 0,05 o teste exige menos colectas com o limiar grande e falha com
`AssertionError: large threshold should collect less often`. Em 5 corridas seguidas: 2 falharam (carga 3,8). Não é um
erro do GC.

### 57. O `switch` de dispatch (o caminho do MSVC) não compila (GRAVE, portabilidade) — CORRIGIDO (J30, bug 121; na J34 `-DZEN_DISPATCH_MODE=1` compila e passa 233/233)
`-DZEN_DISPATCH_MODE=1`: `vm_execute.inl`: `use of undeclared identifier 'ZEN_METER_TICK'`. A macro está definida
dentro do `#ifdef ZEN_COMPUTED_GOTO` e o ramo do `switch` também a usa. Já é assim em `78e5215` (visto compilando esse
`libzen`). Numa cópia com o bloco da macro movido para antes do `#ifdef`, o `vm_dispatch.cpp` compila e os testes 38,
117 e 118 dão a mesma saída.

### 58. `t += u` num tuplo muda o tuplo no lugar (consequência do 27, menor) — literal CORRIGIDO; `t += u` entre variáveis é limite documentado (tuplos são listas), FORA
Os tuplos são listas, por isso o `+=` do 27 também vale para eles; antes (`78e5215`) e no CPython `t` passava a ser um
tuplo novo.
```python
def f(x, acc=()):
    acc += (x,)
    return acc
print(f(1), f(2))            # antes e CPython: [1] [2]      agora: [1, 2] [1, 2]
BASE = ("a",); names = BASE; names += ("b",)
print(BASE)                  # antes e CPython: ['a']        agora: ['a', 'b']
```
Decidido (2026-12-05): o compilador emite `OP_ADD` simples quando o lado direito é um literal de tuplo (com pelo menos
um elemento), nos seis sítios do `+=`; custo zero a correr. Os dois exemplos acima voltam a dar o valor do CPython
(teste `tests/119_tuple_literal_iadd.py`). Fica de fora, por decisão: `t += u` entre duas variáveis e `t += (x,) * n`
continuam a mudar o tuplo no lugar (separá-los pedia uma marca no objecto, mudança na VM); e `xs += (a, b)` numa lista
passa a construir uma lista nova (os outros nomes de `xs` não a vêem).
Aparece no corpus diferencial: `tests/diff/10_misc_semantics.py:16` (`c = (1, 2); dd = c; c += (3,)`) dava o valor certo
(só escrito como lista) e agora o `dd` muda. Um `grep` por `+= (a,` no `scriptlib/` e `examples/` do animator e nos
packs não encontrou nada; um `t += u` entre duas variáveis não se encontra por `grep`.

### Os scripts de `tests/` que são só Python, no diferencial
`tools/diff_cpython.py` sobre uma cópia de `tests/`, com o `zen` release por omissão; de fora ficam `*_net`,
`*_http`, `signal` e `bench*` (os `bench*` só diferem nos tempos).
- Ficheiros inteiros (`--whole`): 119; 65 iguais, 0 diferentes, 54 em que o CPython falha.
- Por bocados, nos 44 desses 54 que o CPython consegue ler: nenhum `DIFF`, nenhum erro do zen. Totais contados só nos
  últimos 9 (de `80_vec_values.py` em diante): 151 bocados iguais, 274 em que o CPython falha; os outros 35 tinham
  corrido na passagem anterior, sem totais guardados.
- Como os testes passam no zen, o que o CPython recusa é o que sobra para ver. A maior parte são nomes só do zen
  (`push`, `json.parse`, `io.read`, `Vec2`, buffers, `await` no topo do ficheiro) e os bocados que dependem deles.
  Os `assert` e erros de tipo que são diferenças de comportamento: `38_operators.py` é o achado 52; `59_fused_branches.py`
  compara `None < 1` (45); `106`, `114`, `115`, `49` (`type(x)` é uma string), `54` (`"n=" + 5` fora do strict),
  `78` (int64), `96`, `97`, `98` (`json`, mensagens de módulo e `dir` próprios), `105` (mensagens de ficheiro) estão
  documentados; ficaram escritos agora em `zenpy_python_compat.md`: `struct` sem alinhamento (`25`), métodos ligados
  comparados por identidade (`80_bound_methods.py`), `split("")` (`40`), chaves que são listas ou dicts (`94`, a das
  listas já estava).
- Os achados 52 e 53 não vieram destes ficheiros por um `DIFF`: apareceram ao confirmar o `38_operators.py`. O corpus
  de `tests/diff/` não tinha operadores sobre tipos errados além dos de bits, `-` unário e comparações.

### Os itens da secção 17
1. **`with open(p) as f: d = json.parse(f.read())` deixava `d` como `bool`: era um bug, já corrigido pela J19
   (`21f5267`).** Só dentro de uma função:
   ```python
   import json
   def g():
       with open("d.json") as f:
           d = json.parse(f.read())
       return d
   print(g())          # zenpy de 99838a5 (antes da J19): True    CPython e zen de agora: o dict
   ```
   O `d` ficava num registo que a chamada do `__exit__` usava. Reproduzido num release de `99838a5`; certo em
   `2b68ca5` e no ramo. O animator da J20 ainda usava o zenpy anterior à J19. Coberto por
   `tests/109_block_locals_registers.py` (que falha em `99838a5`).
2. **Ler ou escrever num ficheiro fechado dá `RuntimeError` (CPython: `ValueError`): By design**, já escrito em
   `docs/zenpy_python_compat.md`. `f.read()` -> `File.read: file is closed`; `f.write("a")` -> `File.write: closed`.
3. **Fecho sobre uma local declarada num `try`: era um bug GRAVE, é o achado 24, corrigido (`a06ab6e`).**

### Os scripts dos jogos que não compilam (`zen --check`, depois dos bugs 20 e 21)
1460 ficheiros `.py` em `kinetix2d-games`: 1409 compilam, 51 não. São os 49 de antes mais 2 que apareceram entretanto
em `vendas/_ferramentas` (escritos por outra sessão). O binário de antes das correcções (`2b68ca5`) falha nos mesmos 51
com as mesmas mensagens: as correcções não partiram nada na compilação. Os 51 são ferramentas escritas para o CPython
(importam numpy, PIL, scipy, `re`, `subprocess`, `wave`, `pathlib` ou módulos que os importam). A classificação é pelo
**primeiro** erro de cada ficheiro; cada construção foi reproduzida num script mínimo e todas dão um erro de compilação.
**Nenhum é Bug.**

| tipo | construção | scripts |
|---|---|---|
| Missing | `a[i, j]` e `a[y0:y1, x0:x1]` (índices e fatias com vírgula, quase tudo numpy/PIL) | 30 |
| Missing | atribuição a uma fatia: `a[:] = x`, `a[:n] += x` | 4 |
| By design | `match` é palavra do Zen (`zenpy_python_compat.md`): `re.match(...)`, `match = ...` | 4 |
| Missing | posicionais depois de `*a`: `f(*a, 0, 1)` | 3 |
| Missing | anotação de retorno que não é um nome ou uma string: `-> None`, `-> Path \| None` (nos parâmetros e nas locais já passa) | 3 |
| Missing | `print(..., flush=True)` | 2 |
| Missing | expressão geradora entre parênteses ou como argumento de `next`: `a, b = (f(g) for g in x)`, `next(c for c in x if c)` (em `sum` e `join` já passa) | 2 |
| Missing | decorador dentro de uma classe (`@property`, `@staticmethod`); em funções soltas já passa | 1 |
| Missing | `from m import (a, b,` em várias linhas `)` | 1 |
| Missing | `b"..."` (não há `bytes`) | 1 |

- Missing, índices e fatias com vírgula (30): `dungeon-run/tools/make_assets.py`, `packs/_base/topdown-hero/check.py`, `packs/lumen-drift/check.py`, `packs/neo-gravity-2/check.py`, `packs/neo-gravity-2/neo-gravity/check.py`, `packs/sand-vulture/arte/base.py`, `packs/sand-vulture/arte/div_explosao.py`, `packs/sand-vulture/arte/mundo.py`, `packs/sand-vulture/arte/tiles.py`, `packs/sand-vulture/arte/veic.py`, `packs/sand-vulture/arte/vox.py`, `packs/toad-toss-2/check.py`, `packs/toad-toss/check.py`, `packs/topdown-hero/check.py`, `the-last-spark/tools/build_json.py`, `the-last-spark/tools/depthlib.py`, `the-last-spark/tools/explosion_sheet.py`, `the-last-spark/tools/import_assets.py`, `the-last-spark/tools/level1.py`, `vendas/01-topdown-hero/assets/check.py`, `vendas/07-toad-toss/assets/check.py`, `vendas/08-toad-toss-2/assets/check.py`, `vendas/09-neo-gravity/assets/check.py`, `vendas/09-neo-gravity/assets/neo-gravity/check.py`, `vendas/15-sand-vulture/assets/arte/base.py`, `vendas/15-sand-vulture/assets/arte/div_explosao.py`, `vendas/15-sand-vulture/assets/arte/mundo.py`, `vendas/15-sand-vulture/assets/arte/tiles.py`, `vendas/15-sand-vulture/assets/arte/veic.py`, `vendas/15-sand-vulture/assets/arte/vox.py`
  Custo no caminho quente: nenhum para os ints e as listas: só o compilador; as fatias de várias dimensões pedem um objecto fatia.
- Missing, atribuição a uma fatia (4): `packs/sand-vulture/arte/s2.py`, `the-last-spark/tools/cv_sounds.py`, `the-last-spark/tools/t03_sounds.py`, `vendas/15-sand-vulture/assets/arte/s2.py`
  Custo no caminho quente: nenhum: um caminho novo do compilador e da VM.
- By design, `match` é palavra do Zen (`zenpy_python_compat.md`) (4): `dungeon-run/tools/bot.py`, `dungeon-run/tools/con.py`, `dungeon-run/tools/loud.py`, `the-last-spark/tools/loud.py`
- Missing, posicionais depois de `*a` (3): `packs/sand-vulture/arte/casas.py`, `the-last-spark/tools/gen_depths.py`, `vendas/15-sand-vulture/assets/arte/casas.py`
  Custo no caminho quente: nenhum nas chamadas sem `*`.
- Missing, anotação de retorno que não é um nome ou uma string (3): `vendas/_ferramentas/conferir.py`, `vendas/_ferramentas/empacotar.py`, `vendas/_ferramentas/gerar_capas.py`
  Custo no caminho quente: nenhum (compilador).
- Missing, `print(..., flush=True)` (2): `packs/sand-vulture/arte/s4.py`, `vendas/15-sand-vulture/assets/arte/s4.py`
  Custo no caminho quente: nenhum (compilador).
- Missing, expressão geradora entre parênteses ou como argumento de `next` (2): `the-last-spark/tools/apk.py`, `the-last-spark/tools/build_map.py`
  Custo no caminho quente: nenhum (compilador).
- Missing, decorador dentro de uma classe (`@property`, `@staticmethod`); em funções soltas já passa (1): `the-last-spark/tools/gen_worlds.py`
  Custo no caminho quente: `@staticmethod`: nenhum; `@property`: no acesso a atributos, a medir.
- Missing, `from m import (a, b,` em várias linhas `)` (1): `the-last-spark/tools/build_level.py`
  Custo no caminho quente: nenhum (compilador).
- Missing, `b"..."` (não há `bytes`) (1): `the-last-spark/tools/sfx.py`
  Custo no caminho quente: um tipo novo; nenhum no caminho quente.

### Em falta, não proposto
Tudo aqui dá um erro claro. **Uso nos scripts dos packs: 0 em todas as linhas** da tabela, salvo onde diz "não
contável". Contado com o `ast` do CPython sobre os `.py` de `kinetix2d-games/packs`: 696 ficheiros, dos quais 38
são ferramentas para o CPython (importam PIL, numpy, scipy, `sys`, `base64`, etc.) e ficam de fora; sobram 658
scripts de zen. Não se conta sem tipos: fatias de classes do utilizador, `set.update`/`pop`, `union(str)`, `join`
de uma string ou dict, `in` sobre um gerador; `dict | dict` só se conta quando um dos lados é um literal. (Os usos
das construções nas ferramentas estão na tabela de cima, "scripts dos jogos que não compilam".)

| o que falta | custo no caminho quente se for feito |
|---|---|
| `x in range(n)`, `not in range(n)` (erro `argument of type 'object' is not iterable`, não diz `range`) | nenhum: o ramo lento do `in` |
| `__call__` numa classe (`'V' object is not callable`) | nenhum: só o ramo que hoje dá erro |
| `dict \| dict`, `\|=`, `__or__`, `__and__`, `__xor__` (erro claro desde o bug 20) | nenhum para ints: o ramo lento |
| atribuição a uma fatia, `del a[1:3]` | nenhum: caminho novo no compilador e na VM |
| fatias de `range` e de classes do utilizador, `d[1, 3]` | nenhum para listas e strings: ramo lento; pede um objecto fatia |
| `[*a]`, `{**a}`, `h(*a, 2, **b)`, `print(*a, sep=)` | nenhum nas chamadas e literais sem `*` |
| `for`/`while ... else`, `+` unário, escape octal `"\101"`, `int("1_000")` | nenhum: compilador ou biblioteca |
| campos de classe que são expressões, `class C(mod.Base)` | nenhum: só na definição da classe |
| `module.__name__`, `__class__`, `isinstance(x, object)` | nenhum se ficarem no ramo do atributo não encontrado |
| `id`, `hash`, `slice`, `bytes`, `frozenset` | nenhum: funções e tipos novos (`__hash__` em chaves é o 32) |
| `UnboundLocalError` | **sim**: uma verificação nas leituras de locais; não é de fazer |
| `d.update(k=v)`, `set.update`/`pop`, `union(str)`, `dict.fromkeys`/`popitem`, `casefold`, `expandtabs`, `removeprefix`, `split(sep, maxsplit)`, `startswith(tuplo)`, `join` de uma string ou dict, `filter(None, ...)` | nenhum: biblioteca |
| `d.get` e `str.upper` como valores | nenhum nas chamadas `x.metodo()`; ramo lento do acesso a atributos |
| `__format__` | nenhum: só ao formatar uma instância |
| `yield from`, `gen.send`, `in` sobre um gerador, `StopIteration.value` | pequeno ou nenhum, a medir: mexem na retoma dos geradores |
| algumas formas de expressão geradora (entre parênteses, `next(genexp)`, `max(genexp, default=)`) | nenhum: compilador |
| `json.dump`/`load`, `json.dumps(sort_keys, ensure_ascii, separators)`, `os.makedirs`/`rmdir`/`environ`, `os.path.abspath`/`normpath`/`getsize`/`split`, `File.readline`, iterar um `File` | nenhum: biblioteca |

## Round 14 — the battery, part 2 (2026-12-05)

Tarefa `tarefas/J24_bateria_parte2.md`. Nada foi corrigido. Reproduzido no `zen` release do ramo `j24-bateria`
(código de `3ce15ae`), salvo onde diz outra coisa.

### Objectos nativos libertados pelo GC (secção 1)

Testes novos: `tests/120_native_files_gc.py` (ficheiros fechados, `with` em todas as saídas, ficheiros abertos em
listas, dicts, fechos e atributos de classe), `tests/121_native_state_gc.py` (`struct`, `random.Random`, `json`,
`os.listdir`, `Signal`), `test_native_types_left_to_gc` em `tests/cpp/test_gc_native.cpp` (classe e struct nativas do
host: um destrutor por construtor) e `tests/modules/image_gc.py` (`image`, num build com `-DZEN_MODULE_IMAGE=ON`, fora
do `run_tests.sh`). Passam no release, no `bin/zen` (ASAN+UBSan), no `build-stress/` e num build à parte com stress GC,
ASAN e a arena trocada por `malloc` (para o ASAN ver os objectos pequenos, ver o achado 55). Nenhum uso depois de
libertado nem fuga apareceu. Os achados 76 e 78 saíram desta secção.

### 59. `struct.unpack_from` e `pack_into` com um offset perto de 2^31 dão SIGSEGV (GRAVE) — CORRIGIDO na J46
```python
import struct
buf = struct.pack("ii", 1, 2)
struct.unpack_from("i", buf, 2147483645)   # zen: SIGSEGV   CPython: struct.error
struct.pack_into("i", buf, 2147483645, 7)  # zen: SIGSEGV (escreve fora)
```
`builtin_struct.cpp` ~377 e ~426: `int base_offset = args[2].as.integer` e `base_offset + total > buf->count` dá a volta.
Ainda dava SIGSEGV no main de 2026-12-11 (v2.0.0). Correção (J46): o offset é `int64_t` e a verificação é
`base_offset > count - total`, sem soma que dê a volta. Isto apanha também os offsets ≥ 2^32, que o 60 tinha deixado por
corrigir. O `pack_into` passa a verificar que o offset é um int, como já fazia o `unpack_from`. Erro como no CPython.
Teste `tests/214_struct_offset_bounds.py` (o zen da v2.0.0 dá SIGSEGV com ele).

### 60. `struct` corta ou dá a volta a valores fora do intervalo, sem erro (GRAVE) — CORRIGIDO na J34 (`Q` de 64 bits e erros de intervalo no `pack`; `calcsize("0i")` e offsets ≥ 2^32 por corrigir; teste 164)
```python
import struct
print(struct.unpack("Q", struct.pack("Q", 1099511627776)))        # zen: [0]       CPython: (1099511627776,)
print(struct.unpack("B", struct.pack("B", 256)))                  # zen: [0]       CPython: struct.error
print(struct.unpack_from("i", struct.pack("ii", 1, 2), 4294967300))  # zen: [2]    CPython: struct.error
print(struct.calcsize("0i"), struct.calcsize("b0ib"))             # zen: 4 6       CPython: 0 5
print(struct.calcsize("4294967297i"))                             # zen: 4         CPython: 17179869188
```
O mesmo com `("b", 200)` -> -56, `("h", 70000)` -> 4464, `("H", -1)` -> 65535, `("i", 2**40)` -> 0, `("I", -5)` ->
4294967291. O `Q` é um erro à parte: `pack_one` (~203) faz `(uint64_t)(unsigned)val.as.integer`. Os outros códigos não
verificam o intervalo; `parse_format` (~69) trata a contagem 0 como 1 e corta-a para `int`.

### 61. `Signal` com o campo dos ouvintes ausente ou trocado dá SIGSEGV (GRAVE) — CORRIGIDO (J31)
```python
class A(Signal):
    def __init__(self):
        pass                   # não chama o __init__ do Signal
A().count()                    # SIGSEGV
s = Signal(); s._listeners = 5
s.count()                      # SIGSEGV
```
Também `s._listeners = "abc"`, `s.connect(f)`, `s.emit()`. `signal_get_listeners` (`builtin_base.cpp` ~2442) faz
`as_array(inst->fields[0])` sem ver o tipo.

### 62. `json.loads` de um texto muito aninhado dá SIGSEGV (GRAVE) — CORRIGIDO na J37 (`c798967`)
`json.loads("[" * 200000 + "]" * 200000)` (e o mesmo com objectos). CPython: `RecursionError`. `jp_parse_value` /
`jp_parse_array` / o dos objectos (`builtin_json.cpp` ~732-860) não têm limite de profundidade (o `dumps` tem 64).
Corrigido na J37 (`c798967`, `tests/crazy`): `jp_parse_array` e o dos objetos param em `kMaxJsonDepth` com "nesting
too deep". Confirmado em 2026-12-11: 200 000 níveis dão o erro, sem crash.

### 63. `json.loads` corta números com mais de 63 caracteres (GRAVE) — FORA: números com mais de 63 caracteres
```python
import json
print(json.loads("1" + "0" * 70))            # zen: 1e+62    CPython: 10**70
print(json.loads("0." + "0" * 65 + "1e66"))  # zen: 0.0      CPython: 1.0
print(json.loads("1" + "0" * 80 + ".5"))     # zen: 1e+62    CPython: 1e+80
```
`jp_parse_number` (`builtin_json.cpp` ~687): `if (nlen >= 63) nlen = 63;`.

### 64. `json.dumps` escreve as chaves float de outra forma (GRAVE; junta-se ao 47) — FORA: só o texto das chaves float (`%.17g`)
`json.dumps({2.0: 2, 0.1: 3})` -> zen `{"2": 2, "0.10000000000000001": 3}`; CPython `{"2.0": 2, "0.1": 3}`. Quem ler
o JSON procura `"2.0"` e `"0.1"` e não encontra. `json_stringify_map` (`builtin_json.cpp` ~185-240), `"%.17g"`.

### 65. Funções nativas e métodos dos tipos de base ignoram os argumentos por nome, sem erro (GRAVE) — CORRIGIDO na J33
```python
f = open("x.txt", mode="w")       # zen: abre em leitura
print(f.write("novo"))            # zen: 0 e nada é escrito          CPython: 4
print(int("11", base=2), round(3.14159, ndigits=2), sum([1, 2], start=10), "[" + str(object="x") + "]")
                                  # zen: 11 3 3 []                   CPython: 3 3.14 13 [x]
print("a,b,c".split(sep=","), "a b c".split(maxsplit=1), "a\nb".splitlines(keepends=True), pow(2, 10, mod=7))
                                  # zen: ['a,b,c'] ['a', 'b', 'c'] ['a', 'b'] 1024
                                  # CPython: ['a', 'b', 'c'] ['a', 'b c'] ['a\n', 'b'] 2
```
Um nome que não existe também é aceite (`abs(-1, foo=1)`, `math.floor`, `random.randint`, `open`, `zip(strict=)`,
`d.get(k, default=3)` -> `None`; CPython: `TypeError`). O compilador manda os nomes num mapa (`compiler_expressions.cpp`
~1618) e só `dict`, `print`, `image`, `json.dumps`, `math`, `subprocess` e `random` lêem `vm->kwargs()`; os outros
nativos (`call_native`, `vm_dispatch.cpp` ~79) nem dão por eles. A Round 13 ("Em falta") diz que `split(sep, maxsplit)`
dá um erro claro: por nome não dá. Uso nos scripts dos packs (fora das ferramentas): 0.
J33: `native_keywords.cpp` tem a tabela de nomes (`int`, `round`, `sum`, `str`, `pow`, `open`, `str.splitlines`, `str.replace`...): os
valores vao para a posicao antes da chamada, e um nome que ninguem toma e `TypeError: f() got an unexpected keyword
argument 'x'`. Um nativo que nao esta na tabela e nao le `vm->kwargs()` da o mesmo erro depois da chamada
(`kwargs_taken_`). Tambem: `dict.update(a=1)`, `splitlines(keepends)`, `zip(strict=True)`. Testes: `tests/148_native_keywords.py`,
`tests/errors/native_kw_*.py`.

### 66. Escrever num ficheiro aberto em leitura dá `0` e segue; ler num aberto em escrita dá `''` (GRAVE) — CORRIGIDO na J34 (OSError; teste 164)
`open("x.txt").write("zzz")` -> zen `0`; `open("y.txt", "w").read()` -> `''`. CPython: `io.UnsupportedOperation`.
`base_file_write` / `base_file_read` (`builtin_base.cpp` ~145 e ~76) e os do `io.File` (`builtin_io.cpp` ~88) não
guardam o modo e devolvem o que o `io.write` / `io.read` do host der.

### 67. Um byte NUL num caminho corta o caminho (GRAVE) — FORA: o NUL só vem de nomes binários com padding; corta no NUL
`open("a\0b", "w")` e `os.mkdir("a\0b")` criam `a`; `os.path.exists("a\0zzz")` é `True`. CPython: `ValueError:
embedded null byte` (e `exists` dá `False`). Os nativos passam `as_cstring(...)` ao sistema sem comparar com o
comprimento (`base_file_ctor`, `builtin_base.cpp` ~49; `builtin_os.cpp`).

### 68. Escrever num campo de uma struct nativa não verifica o tipo (GRAVE, structs registadas pelo host) — CORRIGIDO na J34 (`TypeError: field 'x' of native struct 'Pt' cannot take a float`; inteiros fora do intervalo dão a volta como em C; teste em `test_embedding`)
Com `register_native_struct("Pt", ...)` e campos `i32 x`, `f32 f`, `boolean b`, `u32 u`, `f64 d`, `byte c`:
`p.x = 2.7` -> `-1717986918`; `p.x = 2.0` -> `0`; `p.x = "abc"` ou `None` -> lixo (`p.f`, `p.d` igual); `p.b = 5` guarda
um `bool` inválido (UBSan); `p.c = 300` -> `44`; `p.u = -1` -> `4294967295`; um campo ponteiro aceita qualquer valor.
`vm_execute.inl` ~3560-3590: `*(int32_t *)base = (int32_t)val.as.integer` sem olhar para `val.type`. Visto com um host
de teste à parte contra a biblioteca; o `zen` da linha de comandos não regista structs destas.

### 69. Mais de 32 valores por omissão num `def` escrevem fora da pilha do compilador (GRAVE) — CORRIGIDO (`9513af5`)
```python
def f(p0=0, p1=1, ..., p139=139):    # 140 parametros com valor por omissao
    return p0 + p139
print(f())
```
zen release: SIGSEGV (140); com 40 dá o valor certo por sorte. `bin/zen` (ASAN) acusa `stack-buffer-overflow` com 33.
`compiler_statements.cpp` ~599 (`kMaxDefaults = 32`) e ~655: `default_is_strk[di]` e `default_vals[di]` sem verificar
`di`; o caminho dos métodos (~989-1129) é igual.

### 70. Um erro de sintaxe a seguir a funções com valores por omissão rebenta o compilador (GRAVE) — CORRIGIDO (`9513af5`)
```python
def f1(p, a="x", b="y", c="z"):
    pass
def f2(a=1, b, c):
    pass
```
zen release (`--check` também): escreve `Non-default parameter cannot follow a default parameter` e dá SIGSEGV
(código 139). Depois do erro, o ciclo que preenche `fn->defaults` (`compiler_statements.cpp` ~725-734) lê entradas de
`default_is_strk` / `default_vals` que nunca foram escritas, e usa-as como índice nas constantes. O resultado depende
do lixo na pilha: com um `def` sozinho pode não rebentar. Num animator, um script de um modelo com este erro mata o
programa em vez de dar a mensagem.

### 71. Duas instruções na mesma linha sem separador são aceites (GRAVE) — CORRIGIDO (`a333dec`)
```python
x = 1 2                      # zen: x = 1
print("a") print("b")        # zen: a, b
x = 5; x = x - 1 x = 100     # zen: 100
def f():
    retrun x                 # zen: duas instruções (retrun; x), sem erro
    return 1 2               # zen: aceite
assert 1 == 1 2 == 3         # zen: passa
y = total total              # zen: aceite
y = 2. 0
y = 5x = 1
```
Todas são `SyntaxError` no CPython. No fim de `Compiler::declaration` (`compiler_statements.cpp` ~137-147) e nas
outras instruções o fim de linha é `match(TOK_NEWLINE)`, opcional: nada exige `NEWLINE`, `;`, `DEDENT` ou o fim.

### 72. Um byte NUL no ficheiro fonte acaba o programa ali, sem erro (GRAVE) — CORRIGIDO (`3fbb4c1`)
`printf 'print("a")\n\0print("b")\nraise ValueError("c")\n' > n.py; zen n.py` -> escreve `a` e sai com 0. CPython:
`SyntaxError: source code cannot contain null bytes`. `Lexer::is_at_end` (`lexer.cpp` ~376) é `*current_ == '\0'`;
o `read_file` da linha de comandos (`cli/main.cpp` ~27) dá o tamanho, que não chega ao lexer.

### 73. Os operadores de bits aceitam floats (GRAVE; o 25 é o mesmo para o que não é número) — CORRIGIDO na J34 (`|`, `&`, `^` só com int e bool, como `<<`; teste 165 e `tests/diff/34`)
`print(2.5 | 1, 2.5 & 3, 7.9 ^ 1, 1.5 << 2, 9.9 >> 1, ~2.5)` -> zen `3 2 6 4 4 -3`; `print(1e300 | 0)` ->
`-9223372036854775808`. CPython: `TypeError`. `bitwise_slow` (`vm_dispatch.cpp` ~668) e `to_integer`
(`value.h` ~227: `(int64_t)v.as.number`, comportamento indefinido fora do intervalo; o fuzz apanha-o com UBSan).

### 74. `int()` de um float enorme, `nan` ou `inf` dá `-9223372036854775808` (GRAVE) — CORRIGIDO na J34 (`ValueError` para `nan`, `OverflowError` para `inf` e para o que não cabe em 64 bits; teste 165)
`int(1e300)`, `int(float("nan"))`, `int(float("inf"))`. CPython: o inteiro grande, `ValueError`, `OverflowError`.
`nat_int` (`builtin_base.cpp` ~252).

### 75. Um float onde se pede um inteiro é aceite (GRAVE) — CORRIGIDO na J34 para `range()` (builtin e `for`) e `lista.pop(i)` (`TypeError: 'float' object cannot be interpreted as an integer`); `round(x, 1.5)` fica FORA
`range(2.9)` -> `[0, 1]`; `chr(65.7)` -> `A`; `round(2.5, 1.5)` -> `2.5`; `[1, 2, 3].pop(1.5)` -> `3`. CPython:
`TypeError` em todos. Os nativos usam `to_integer` sobre o argumento. (Índices de fatia: é o 33.)

### 76. Ficheiros deixados por fechar esgotam os descritores antes de o GC correr (menor) — CORRIGIDO na J34 (`open()` recolhe e repete quando faltam descritores; teste 164)
```python
with open("x.txt", "w") as f:
    f.write("1")
for i in range(5000):
    t = open("x.txt").read()
```
Com `ulimit -n 1024`: zen `FileNotFoundError: File: cannot open 'x.txt' (mode 'r')`; CPython acaba. O GC só arranca
por bytes da heap (`memory.cpp` ~23), e um `File` quase não pesa. A mensagem também engana (o ficheiro existe). É
menor pela regra (há erro), mas um script de ferramenta que leia muitos ficheiros assim pára a meio. Local provável:
`base_file_ctor` (`builtin_base.cpp` ~54): quando o `open` falha por falta de descritores, colectar e tentar de novo.

### 77. `random.randint(0, 9223372036854775807)` dá "empty range" (menor) — FORA: só `b = 9223372036854775807` (limite de 64 bits)
zen: `ValueError: empty range in randrange(0, -9223372036854775808)`; o mesmo com `randrange` sobre o int64 todo.
`b + 1 - a` dá a volta (`builtin_random.cpp` ~590).

### 78. `super().__init__()` de uma classe base nativa não existe (menor) — CORRIGIDO na J33
```python
from random import Random
class R(Random):
    def __init__(self):
        super().__init__(3)     # zen: parent class 'Random' has no method '__init__'
R()
```
O mesmo com `File`. O construtor nativo corria antes do `__init__` do script, com os mesmos argumentos.
J33: um `__init__` com `super().__init__(...)` (`ObjFunc::calls_super_init`, bytecode 2.20) deixa o construtor nativo para esse
call; sem a chamada, corre cedo como antes. Sem `__init__` acima nem base nativa, `super().__init__()` nao faz nada
(`TypeError` com argumentos). Testes: `tests/147_super_native_base.py`, `test_embedding` (Test 10).

### 79. `json`: diferenças no texto e no que aceita (menor) — CORRIGIDO na J34 o texto dos floats (`100.0`, `1e+16`); o resto FORA (NaN/Infinity, 1e-400, 64 níveis)
`json.dumps([100.0])` -> `[1e+02]` (CPython `[100.0]`); `json.loads("1e-400")` é erro (CPython `0.0`);
`NaN` e `Infinity` não são aceites; `dumps` pára a 64 níveis. Um erro de um nativo que ninguém apanha escreve uma
segunda linha, `native function 'loads' returned error`. (`json` dar `RuntimeError` é o 49.)
`builtin_json.cpp` ~300 (`%.*g`), ~711, ~81.

### 80. `struct`: formatos que o CPython aceita (menor) — CORRIGIDO na J34 os espaços no formato; repetição acima de 128 (`<200f`) FORA: erro claro, limite de 128 itens
`struct.calcsize("i i")` e formatos com mais de 128 itens (`"b" * 130`) dão `invalid format string`; `unpack` aceita
um buffer maior do que o formato (CPython: `struct.error`). `builtin_struct.cpp` ~65-110.

### 81. Ficheiros e `os`: outras diferenças (menor) — CORRIGIDO na J34 `os.listdir()` sem argumento; o resto FORA
`with f:` sobre um ficheiro já fechado entra no bloco (CPython `ValueError`); `open(".")` abre e o `read()` diz
`File.read: too large` (CPython `IsADirectoryError` no `open`); `os.listdir()` sem argumento é
`expected string path`.

### 82. `print` de uma classe ou de um módulo (menor) — CORRIGIDO para classes (`<class 'K'>`); `print(módulo)` mostra o dict, FORA
`print(ValueError)` e `print(K)` -> `<object>` (CPython `<class 'ValueError'>`, `<class '__main__.K'>`);
`print(math)` escreve o dict do módulo inteiro. `py_append_value` (`builtin_base.cpp` ~1722). (O `repr` das strings,
que voltou a aparecer no diferencial dos packs em `gui_font.py`, é o 35.)

### Os scripts dos packs e dos exemplos como bateria (secção 2)
`tools/check_corpus.py --list` (corre `zen --check`; o que falha é compilado em memória com o `compile()` do CPython,
sem escrever `__pycache__`), sobre `kinetix2d-games/packs` e `iGUI-projects/animator/examples/scripts`:

| ficheiros | compilam | falham e o CPython compila | nenhum compila | rebentam | esgotam o tempo |
|---|---|---|---|---|---|
| 712 (698 + 14) | 696 | 16 | 0 | 0 | 0 |

### 83. 16 ferramentas dos packs não compilam (menor) — FORA: ferramentas numpy/PIL; as 16 continuam a dar erro claro de compilação
São todas ferramentas escritas para o CPython (numpy, PIL), nenhuma é um script de jogo nem do animator:
`packs/{_base/topdown-hero, lumen-drift, neo-gravity-2, neo-gravity-2/neo-gravity, toad-toss-2, toad-toss,
topdown-hero}/check.py` e `packs/sand-vulture/arte/{base, casas, div_explosao, mundo, s2, s4, tiles, veic, vox}.py`.
As construções são as da tabela da Round 13: índices e fatias com vírgula, posicionais depois de `*a` (`casas.py`),
atribuição a uma fatia (`s2.py`), `print(flush=True)` (`s4.py`). Todas dão um erro de compilação claro.

### O diferencial sobre os scripts dos packs só em Python puro
674 dos 712 só importam módulos que o CPython também tem. Corridos em cópias, dentro de `bwrap`, com
`tools/diff_cpython.py --whole`: 674 iguais, mas **nenhum escreve nada** (513 são `build(a, p)` que precisam do
`anim` do animator), por isso o sinal é fraco. Segunda passagem com um invólucro que importa o módulo, escreve as
constantes e chama as funções sem argumentos obrigatórios: 420 módulos, 2343 nomes, 151 chamadas; 415 módulos iguais,
7 linhas diferentes em 5 ficheiros, nenhuma um bug novo:
- `gui_font.py` (2 cópias): o `repr` não escapa `\` nem plicas (35).
- `iron-verdict/vantek.py`, `j_idle`, `j_fly`, `j_shoot`: o CPython dá `KeyError: 'cx'` e o zen devolve valores (uma
  chave em falta é `None` fora do strict: By design). Em strict, como no animator, essa leitura deve dar `KeyError`
  (não corrido: a linha de comandos não tem modo strict).
- `topdown-hero` `preview.py` / `pvlight.py`: `json["parse"](...)` sobre um módulo; o CPython dá `TypeError` e o zen
  aceita (os módulos são dicts: By design, escrito agora em `zenpy_python_compat.md`).

**Não verificado:** os scripts que precisam do `anim` não correram (isso é do animator, `TEST_SCRIPT_RUN`).

### O fuzz do compilador (secção 3)
libFuzzer com ASAN e UBSan, `-max_len=4096 -timeout=5`, em `bwrap` (tudo só de leitura menos a pasta do corpus, sem
rede) e com tecto de memória. Sementes: 261 ficheiros tirados de `tests/`, `tests/diff/`, módulos, erros e o corpus
antigo (cortados a 3-4 KB), mais 5 escritos à mão com `try`/`with`/funções aninhadas, geradores, muitos registos e
classes. Dicionário de Python em `tests/fuzz/python.dict` (322 entradas). Build à parte (`build-fuzz/`) com o `libzen`
instrumentado (ver 85).

| corrida | o que é | tempo | processos | execuções | artefactos de crash | artefactos de tempo esgotado |
|---|---|---|---|---|---|---|
| A | o harness como está no repositório | 2427 s | 3 | 2,35 milhões | 46 | 37 |
| B | cópia com a arena trocada por `malloc` (o ASAN vê os objectos pequenos, ver 55) | 2410 s | 2 | 1,35 milhões | 8 | 19 |
| C | cópia da B com os 69, 70 e o `to_integer` tapados, para o fuzz passar para lá deles | 1518 s | 3 | 1,21 milhões | 2 (os dois são o 84) | 28 |

Ao todo cerca de 61 minutos de relógio e 4,9 milhões de execuções.

**Os 54 crashes das corridas A e B, e os 2 da C, estão todos explicados.** A maior parte não repetia sozinha (liam lixo da pilha).
Num build com `-ftrivial-auto-var-init=pattern` (a pilha começa sempre com o mesmo padrão) repetem os 54:

| onde o UBSan/ASAN pára | artefactos | achado |
|---|---|---|
| `compiler_statements.cpp` 731 (`default_is_strk` nunca escrito, `def`) | 46 | 70 |
| `compiler_statements.cpp` 1126 (o mesmo, método) | 2 | 70 |
| `compiler_statements.cpp` 1043 (índice 49 em `bool[32]`, método) | 1 | 69 |
| `value.h` 227 (`to_integer` de um float fora do int64) | 4 | 73, 74 |
| `object.h` 731 (valor nunca escrito, a partir de `OP_ASSERT`) | 1 | 84 |

Os tempos esgotados são ciclos que as mutações tornaram infinitos (`--check` compila todos os de A, B e C vistos até às
13:00 em menos de 5 s; com o `gdb`, 62 dos 72 estavam no `execute_plain` e os outros 10 em concatenação de strings,
`str()`, comparação, chamadas de operadores, escrita de `print` ou alocação, dentro de ciclos). **Nenhum encravamento
do compilador.** Nos registos e nos blocos `try`/`with`/`except` e funções aninhadas não apareceu nenhum crash novo.

Reproduções em `tests/fuzz/crashes/`: `069_more_than_32_defaults.py` e `070_error_after_defaults.py` (escritas à mão;
a 070 depende do lixo na pilha: rebenta no `zen` release, no harness pode passar), `070_error_after_defaults_min.py`
(`def=,`, 5 bytes, do `-minimize_crash`; rebenta no build com o padrão na pilha), `073_bitwise_on_huge_float.py`
(`d&1e38`) e `084_assignment_inside_assert.py` (41 bytes). Os crashes que não repetem no harness não se podem
minimizar nele.

### 84. `=` é aceite onde se pede um valor: `if x = 5:` atribui, e `assert a.n = 5` lê um registo nunca escrito (GRAVE) — CORRIGIDO (`a333dec`)
```python
x = 0
if x = 5: print("entrou", x)     # zen: entrou 5          CPython: SyntaxError
while x = 0: pass                # zen: atribui e sai
y = (x = 7)                      # zen: y = 7
if x > 0 and x = 0: pass         # zen: aceite, x = 0
class C: pass
a = C(); a.n = 1
if a.n = 5: print("sim")
else: print("nao", a.n)          # zen: nao 5  (atribui e o teste lê lixo)
print(a.n = 9, a.n)              # zen: None 9
assert a.n = 5                   # zen release: AssertionError; bin/zen (ASAN): SIGSEGV em is_truthy_full
```
Um `=` em vez de `==` num script muda a variável sem erro. Com um atributo ou um índice à esquerda, o valor da
"expressão" é um registo que ninguém escreveu (lixo do que lá estava: o fuzz apanhou-o como leitura de memória não
inicializada, `object.h` ~731, a partir de `OP_ASSERT`). `prefix_rule` (`compiler_expressions.cpp` ~188) passa
`can_assign = true` ao `variable` qualquer que seja a precedência; o mesmo no ponto e no índice. Devia ser só quando
se está a ler uma instrução (`expression()` entra com `PREC_ASSIGNMENT + 1`). Caso minimizado:
`tests/fuzz/crashes/084_assignment_inside_assert.py`.

### 85. O harness de fuzz mede pouco e esconde erros (menor, ferramentas) — por corrigir (ferramenta): os 4 pontos continuam; `set_sandbox` já existe e o harness não o usa
- `tests/fuzz/CMakeLists.txt` não compila o `libzen` com `-fsanitize=fuzzer-no-link`: com a configuração por omissão o
  libFuzzer só vê a cobertura do próprio harness (o `vm.cpp` leva só `-fsanitize=address,undefined`). O fuzz anda às
  cegas.
- O UBSan não pára (`-fno-sanitize-recover` em falta): um comportamento indefinido só escreve uma linha.
- O harness **corre** o script com o `open()` verdadeiro: sem uma caixa (`bwrap`), um script mutado escreve no disco.
- Um erro que dependa do lixo na pilha não repete; compilar com `-ftrivial-auto-var-init=pattern` torna-o certo.

Como foi corrido aqui: `-DZEN_BUILD_FUZZ=ON -DCMAKE_BUILD_TYPE=Debug -DZEN_SANITIZE=OFF`, `CMAKE_C_FLAGS` e
`CMAKE_CXX_FLAGS` com `-O1 -g -fsanitize=fuzzer-no-link,address,undefined`, clang 18, e
`UBSAN_OPTIONS=halt_on_error=1`.

### O desempenho contra o CPython e o Lua (secção 4)
`bench/run_vs.sh`, tabela e tamanhos em `bench/vs_python_lua.md`. O `zen` release é 2 a 4 vezes mais rápido do que o
CPython em tudo menos nas strings; contra o Lua 5.4.8 ganha em `objects` (0,53) e `tables` (0,47) e é mais lento nos
sete casos abaixo. Os valores de controlo são iguais nos três. Os locais prováveis vêm do `--dis-only` e de medições de
construções soltas; **não houve perfil** (o `perf` não está autorizado nesta máquina).

### 86. `loops`: 1,22 vezes o Lua (menor) — CORRIGIDO (0,99 do Lua, J31)
```python
acc = (acc + i * 7 + (i // 3) % 11) % 1000003
if i % 2 == 0: ...
```
zen 0,82 s, Lua 0,67 s. Cada constante é primeiro carregada num registo (`LOADI` / `LOADK` antes de `MUL`, `IDIV`,
`MOD` e da comparação: 6 instruções a mais por volta); o Lua tem `MULK`, `MODK`, `IDIVK`, `EQI`. O zen só tem a forma
com constante no `+` e no `-` (`ADDI`, `SUBI`) e nas comparações com salto. `compiler_expressions.cpp` (`binary`).

### 87. `calls` 1,09 e `closures` 1,10 vezes o Lua (menor) — closures CORRIGIDO (0,95 do Lua); calls por corrigir (1,06 do Lua, J32)
zen 0,45 e 0,38 s; Lua 0,41 e 0,34 s. O bytecode do `fib` já é curto (`LTIJMPIFNOT`, `SUBI`, `CALLGLOBAL`, `ADD`), por
isso o que sobra é o custo de cada chamada: a montagem do frame no `OP_CALL` / `OP_CALLGLOBAL` (`vm_execute.inl`, com o
`clear_new_regs`). Nos fechos, `n += step` são quatro instruções (`GETUPVAL`, `GETUPVAL`, `ADD_AUG`, `SETUPVAL`) e o
programa chega a 21,7 MB contra 2,3 MB do Lua.

### 88. `pack_tiles` (mosaicos do dungeon): 1,45 vezes o Lua (menor) — CORRIGIDO na J32 (0,89 a 1,10 do Lua; era 1,45)
zen 0,58 s, Lua 0,40 s. Muitas chamadas a funções nativas dentro de outras: `int(math.floor(x))` custa 1,5 vezes o
`math.floor` do Lua (são duas chamadas), `max(0, min(a, b))` 1,2 vezes, `math.sqrt` 1,25 vezes. `int(math.floor(x))`
compila em `GETGLOBAL int`, `MOVE`, `GETGLOBAL math`, `MOVE`, `INVOKE floor`, `CALL`, `MOVE`: a chamada de fora não usa
o `CALLGLOBAL`. `call_native` (`vm_dispatch.cpp` ~79) e `call_expr` (`compiler_expressions.cpp`).

### 89. `pack_field` (campo de luz do vfx): 1,36 vezes o Lua (menor) — por corrigir (perf): 1,16 a 1,29 do Lua na J32 (era 1,36)
zen 0,66 s, Lua 0,47 s. Ciclos encaixados com contas em float, `math.sqrt`, `max` / `min` / `int` (ver 88), uma função
`clamp` e um método `vmax` por pixel (custo por chamada, ver 87).

### 90. `strings`: 1,48 vezes o Lua e 2,3 vezes o CPython (menor) — CORRIGIDO na J30 (0,51 do Lua, 0,81 do CPython)
zen 1,02 s e 37 MB; Lua 0,68 s e 10 MB; CPython 0,44 s. A maior parte da diferença está em construir muitas strings
curtas:
```python
parts.append("item" + str(i % 1000) + ";")      # 800 mil: zen 0,34 s e 109 MB; Lua 0,21 s e 19 MB
```
`new_string_concat` (`memory.cpp` ~258) reserva pelo menos 64 bytes para cada resultado (`new_cap`), calcula o hash e
não partilha as strings curtas iguais (o Lua partilha-as); o `str()` (`nat_str`, `builtin_base.cpp`) monta o texto num
`ct::String` e depois procura-o na tabela de internamento. Também o `split` (156 ms contra 104 do Lua e 25 do CPython).

### 91. `alloc`: 1,32 vezes o Lua e o dobro da memória (menor) — por corrigir (perf): 1,20 do Lua e 1,9 vezes a memória (J31)
zen 1,16 s e 85 MB; Lua 0,88 s e 43 MB; CPython 1,52 s e 29 MB. 300 mil `{"id": i, "name": "n" + str(i),
"pos": [i, i + 1]}`: 337 ms contra 220 (a criação do dict, `OP_NEWMAP` e as escritas, e a concatenação do 90). As
árvores de listas que morrem logo: 770 ms contra 650 (colector, `memory.cpp`). Na memória, o CPython gasta um terço.

### 92. `benchmark_vs_python.py` não mede o que diz (menor, ferramentas) — por corrigir (ferramenta): usar `bench/run_vs.sh`
Tem sete testes fixos (não aceita os scripts dos packs); os tempos são de décimas de milissegundo; o `array_strings`
falha no CPython (`.push`); usa `./bin/zen`, que na raiz deste repositório é o build Debug com ASAN; e escreve em
`/tmp/zenpy_bench.py`. Para comparar, usar o `bench/run_vs.sh`.

### Em falta, não proposto (parte 2)

| o que falta | uso nos scripts dos packs | custo no caminho quente se for feito |
|---|---|---|
| os argumentos por nome dos nativos (65): ou um erro claro, ou aceitá-los | 0 | nenhum para um erro: só quando a chamada traz nomes |
| `super().__init__` de uma base nativa (78) | 0 | nenhum: só o ramo que hoje dá erro |
| `NaN`/`Infinity` no `json`, mais de 64 níveis no `dumps` | não contável | nenhum: biblioteca |
| espaços no formato do `struct` | não contado | nenhum: biblioteca |
| `os.listdir()` sem argumento | não contado | nenhum: biblioteca |
| as construções das 16 ferramentas (83) | 16 ferramentas | as da tabela da Round 13 |

## Round 15 — encontrados na J29 (2026-12-05)

Reproduzidos no binário de `4d14cfc` (`tmp/zen-j29-base`).

### 93. Um segundo `*nome` nos parâmetros é aceite e conta um valor por omissão que nunca foi escrito (GRAVE; CORRIGIDO, `9513af5`)
```python
def f(a="x", *x, *y):
    return a
print(f())                   # zen: x          CPython: SyntaxError: * argument may appear only once
```
O mesmo com `def f(*, *x)` e `lambda *x, *y: 0`. O `continue` a seguir ao `*` saltava a verificação, e o
`default_count` ficava com uma entrada de `default_vals` por escrever. Agora: `* argument may appear only once.`

### 94. Os nomes dos parâmetros eram cortados aos 128 (64 numa lambda) (menor; CORRIGIDO, `9513af5`)
Uma função com 140 parâmetros chamada por nome dava `TypeError: f() was compiled without parameter names, keyword
arguments cannot be matched`. CPython aceita. Os nomes cabem agora todos (o limite é o dos locais, 200).

### 95. Um nome de parâmetro repetido é aceite (GRAVE; CORRIGIDO na J31)
`def f(a, a): return a` e `f(1, 2)` -> zen `2`; CPython `SyntaxError: duplicate argument 'a' in function definition`.
Agora é um erro de compilação com essa mensagem, em `def`, método e `lambda`. Testes: `tests/errors/dup_parameter.py`,
`tests/errors/dup_parameter_lambda.py`.

### 96. Um `*` sozinho sem parâmetros a seguir é aceite (menor; por corrigir) — FORA: aceita código que o CPython rejeita
`def f(a, *): pass` -> aceite; CPython `SyntaxError: named arguments must follow bare *`.

### 97. Numa função com `*args`, uma chamada com um argumento por nome ignora os valores por omissão (GRAVE; CORRIGIDO na J33)
```python
def f(a=1, *x, **kw):
    return a
print(f(k=2))                # zen: TypeError: f() missing 1 required positional argument: 'a'    CPython: 1
```
É do VM, não do compilador: `VM::bind_keyword_args` (`vm.cpp` ~3008) usa `required = P` quando a aridade é negativa.

### 98. `a.n = b.n = 4` deixa `a.n` a `None`: o valor de uma atribuição a atributo ou índice é lixo (GRAVE; CORRIGIDO, `a333dec`)
```python
a = C(); b = C()
a.n = b.n = 4
print(a.n, b.n)              # zen: None 4     CPython: 4 4
l = [0, 0]; m = l[0] = 8     # zen: m = [8, 0]  CPython: 8
```
É a mesma raiz do 84: a "expressão" `b.n = 4` devolvia um registo que ninguém escrevia.

### 99. Texto a mais dentro de um `{}` de f-string é ignorado (GRAVE; CORRIGIDO, `a333dec`)
`f"{x x}"` -> zen: o valor de `x`; `f"{x = 1}"` atribuía. CPython: `SyntaxError`. Também `f"{a, b}"`, que o CPython
aceita (um tuplo) e o zen imprimia só como `a`: agora é erro de compilação.

### 100. Um ficheiro fonte com fins de linha CRLF não compila (GRAVE; CORRIGIDO na J31)
`printf 'if True:\r\n    print(1)\r\n' > a.py; zen a.py` -> `[line 1] Error: Unexpected character.` CPython: `1`.
Agora `Compiler::compile` troca CR LF (e CR) por LF antes de ler o texto; os números de linha não mudam. Teste:
`tests/145_crlf_source.py` (o `.gitattributes` mantém-lhe os CR LF).

### 101. Atribuições encadeadas são feitas da direita para a esquerda (menor; CORRIGIDO na J33)
`x = 0; d = [5, 5]; x = d[x] = 1` -> CPython faz `x = 1` e depois `d[1] = 1`; o zen faz primeiro `d[x]` com o `x`
antigo.
J33: uma cadeia com um alvo `x[i]` ou `o.f` guarda o valor da esquerda para a direita (`tests/154_chained_assignment.py`); as cadeias só de nomes ficam como estavam.

### 102. Código válido que o zen recusa, visto na J29 (menor) — FECHADO com erros claros: decorador no corpo da classe (J37) e `else` de `for`/`while` (diz como fazer com uma flag); `(x[1]) = 3` e `match = 3` FORA
- `while False: pass` numa linha seguido de `else:` -> `Expected expression.`
- `@staticmethod` (qualquer decorador) dentro do corpo de uma classe -> `Expected method definition in class body.`
- `(x[1]) = 3` (alvo entre parênteses).
- `match = 3` (`match` é palavra reservada no zen).

### 103. Um tuplo sem parênteses à direita de `=` não existe (menor) — CORRIGIDO na J34 (`t = x, y`, `a.p = x, y` e `a[i] = x, y` dão o erro de compilação `A tuple needs parentheses here`)
`t = 1, 2` -> erro de compilação (antes `Expected expression.`, desde a J29 `A tuple needs parentheses here`); CPython
`(1, 2)`. Quando o primeiro valor é um nome (`t = x, y`) compila e dá `ValueError: too many values to unpack
(expected 1)` ao correr.

## Round 16 — encontrados na J30 (2026-12-05)

### 104. `setattr` com um nome feito em execução falha num campo novo (GRAVE; CORRIGIDO na J30)
```python
o = C()
setattr(o, "f" + str(1), 5)   # zen: setattr() needs an instance of a class     CPython: ok
```
Só falhava quando o nome não aparecia escrito em lado nenhum da fonte: os nomes de campo são comparados por ponteiro
e a string concatenada não era internada. O `setattr` interna agora o nome. Teste: `tests/125_runtime_string_names.py`.

### 105. Um campo criado numa instância aparece em todas as instâncias da classe (menor; CORRIGIDO na J30)
```python
a = C(); a.z = 5              # ou setattr(a, "z", 5)
b = C()
print(hasattr(b, "z"), getattr(b, "z", "x"))   # zen: True None     CPython: False x
```

### 106. `delattr` não existe (menor; CORRIGIDO na J30)
`delattr(a, "x")` -> `'NoneType' object is not callable`.
Corrigidas as duas: um campo criado em execução fica "por definir" nas outras instâncias (`AttributeError`,
`hasattr` False, fora do `dir`). O `delattr` apaga esses campos; num campo declarado pela classe (atribuído como
`self.x` ou no corpo) dá um `TypeError` claro, porque as leituras por índice não o veriam (na J31 deixou de dar, ver 119).
Um campo declarado e ainda não atribuído continua a ler `None`. Teste: `tests/134_instance_own_fields.py`.

### 107. Um `str` ou `repr` do utilizador muda todas as f-strings (GRAVE; CORRIGIDO na J30)
`def str(x): return "SHADOW"` e `print(f"a{5}b")` -> zen: `aSHADOWb`; CPython: `a5b`.

### 108. Um espaço depois da chaveta numa f-string não compila (menor; CORRIGIDO na J30)
`f"{ x }"` ou `f"{ {1: 2} }"` -> `Expected expression.` CPython aceita.
Teste: `tests/135_text_cases.py`.

### 109. `repr` de uma instância ignora o `__repr__` (GRAVE; CORRIGIDO na J30)
Com `__str__` e `__repr__` próprios, `repr(p)` e `f"{p!r}"` dão o texto do `__str__`, e `print([p])` dá `<P instance>`.
Um `__str__` que não devolve str dá `<P object>` em vez de `TypeError`.
Corrigido: `repr` usa o `__repr__`, `str`/`print` usam o `__str__` e caem no `__repr__`, também dentro de
contentores. Uma instância sem nenhum dos dois mostra-se `<P object>` (o `print` dizia `<P instance>`).
Teste: `tests/131_repr_dunder.py`.

### 110. `__format__` do utilizador: não é chamado sem spec e um spec próprio é recusado (menor; CORRIGIDO na J30)
`f"{obj}"` usa o `__str__` (CPython chama `__format__('')`); `f"{obj:abc}"` -> `ValueError: Invalid format
specifier`.
Teste: `tests/135_text_cases.py`.

### 111. `list.append` devolve um valor (menor; CORRIGIDO na J30)
`print(xs.append(2))` -> zen: o tamanho; CPython: `None`.
O `push` (só do zen) continua a devolver o tamanho. Teste: `tests/135_text_cases.py`.

### 112. Um nome declarado dentro de uma f-string apontava para a pilha do compilador (GRAVE; CORRIGIDO na J30)
`f"{[x for x in xs]}"` ou `f"{(y := 1)}"`: os nomes ficavam a apontar para o buffer da expressão (ASAN:
stack-use-after-return em `store_locvars`). Teste: `tests/129_fstring_declares_names.py`.

### 113. Casos de texto que diferem do CPython, vistos na J30 (menor; CORRIGIDO na J30)
- `"\0" in "a"` -> zen `True` (o `in` pára no byte NUL).
- `"a".replace("", "-")` -> zen `a`; CPython `-a-`.
- `s.split(sep, 1)` (maxsplit) não é aceite.
- O `repr` de uma lista com uma string com NUL imprime o byte em bruto em vez de `\x00`.
- Ao corrigir: o `repr` não escapava nada (`\n`, `\\`, aspas), o `rsplit()` sem separador era um erro e a comparação de
  strings parava no byte NUL. O `split("")` foi corrigido na J31 (ver 119).
Teste: `tests/135_text_cases.py`.

### 114. Um erro dentro de `str.format` ou de `list.sort` saltava o `try/except` (GRAVE; CORRIGIDO na J30)
`try: "{x}".format()  except KeyError:` e um `sort` com um `key` ou `__lt__` que levanta: o script acabava com
exit 1 sem mensagem. Os três ramos saíam do ciclo da VM com `return`. Teste: `tests/131_repr_dunder.py`.

### 115. Um dunder nativo não se podia chamar pelo nome (menor; CORRIGIDO na J30)
`ValueError(1).__str__()` e `super().__str__()` numa subclasse de uma excepção -> `has no method '__str__'`.
Teste: `tests/131_repr_dunder.py`.

### 116. `list.sort(key=...)`: as chaves não eram raízes do GC (GRAVE; CORRIGIDO na J30)
Um `key` que devolve strings novas e aloca o suficiente para uma recolha: a lista saía mal ordenada, sem erro
(`[0, 37, 74, 10, ...]`). E um `key` que acrescentava à lista passava sem erro.
Corrigido: chaves e valores guardados num contentor marcado; a lista aparece vazia durante o sort e, se o script lhe
puser algo, `ValueError: list modified during sort`, como no CPython. Teste: `tests/132_sort_keys_and_reverse.py`.

### 117. `reverse=True` trocava a ordem dos elementos iguais (GRAVE; CORRIGIDO na J30)
`list.sort(key=..., reverse=True)` e `sorted(...)` invertiam o resultado no fim. E depois de um `__lt__` levantar,
`sort`/`sorted`/`min`/`max` voltavam a chamar o script. Teste: `tests/132_sort_keys_and_reverse.py`.

### 118. Ordenar tipos sem relação dava um valor em vez de `TypeError` (GRAVE; CORRIGIDO na J30)
`1 < "a"` -> `False`, `None > 0` -> `False`, `sorted([None, 1])` -> `[None, 1]`, `sorted([P(), P()])` sem `__lt__`
passava. Os conjuntos não comparavam como subconjuntos (`{1} < {1, 2}` -> `False`), `if [2] <= [1]:` entrava, e listas
com instâncias ignoravam o `__lt__`. Teste: `tests/133_ordering_types.py`.
O `sort`/`sorted`/`min`/`max` levantam desde o commit anterior; os operadores ficam num commit à parte, que um
`git revert` desfaz sozinho (um script que compare `None` com um número passa a levantar). O `tests/59_fused_branches.py`
fixava os resultados antigos de `None < 2` e `"a" < 2` e passou a esperar o `TypeError`.

### 119. Um método de um tipo nativo não se pode ler como valor (menor; CORRIGIDO na J31)
`f = xs.append` -> `'list' object has no attribute 'append'`. Agora `f = xs.append; f(1)` funciona para list, str, dict,
set e buffer (um método ligado sintético que faz o mesmo `OP_INVOKE`; só o caminho lento). Um nome que não existe
continua a dar `AttributeError`. Teste: `tests/139_builtin_method_values.py`.
Na mesma tarefa:
- `del obj.x` compila (`OP_DELFIELD`, bytecode 2.19) e faz o que o CPython faz, incluindo `AttributeError` quando o
  atributo não existe. Num campo declarado pela classe já não dá `TypeError`: a leitura por nome, `hasattr` e `getattr`
  levantam `AttributeError` (ou dão o valor da classe, se a classe o tem). Limitação: `self.x` num método e `obj.x` de um
  objecto de classe conhecida são leituras por índice sem teste e, depois do `del`, dão `None` em vez de levantar. Pôr o
  teste no `OP_GETFIELD_IDXC` custou 13% de ciclos no `objects` com as mesmas instruções (medido; layout do interpretador),
  por isso ficou de fora. Teste: `tests/140_del_attribute.py`.
- `"abc".split("")` e `split("", n)` levantam `ValueError: empty separator`, como o `rsplit`. Teste: `tests/141_split_empty.py`.
- Um campo no corpo de uma classe aceita qualquer expressão (`gold_tint = Vec3(1.0, 0.82, 0.18)`, `2 * 3`, `[]`), avaliada
  uma vez quando a classe é criada; era um erro de compilação e o `power_up.py` do prisma-fight não compilava. Teste:
  `tests/142_class_field_expression.py`; `tools/game_corpus.sh` compila os 201 scripts e entra no `run_tests.sh`.

### 120. Um resto de vírgula flutuante igual a zero não levava o sinal do divisor (menor; CORRIGIDO na J30)
`-2.5 % 2.5` -> `-0.0` (CPython `0.0`), `0.0 % -7` -> `0.0` (CPython `-0.0`); também no `divmod`.
Teste: `tests/136_constant_operands.py`.

### 121. A forma com `switch` do interpretador não compilava (GRAVE; CORRIGIDO na J30)
Com `-DZEN_DISPATCH_MODE=1` (a que o MSVC e o WebAssembly usam) dava `use of undeclared identifier 'ZEN_METER_TICK'`:
a macro estava definida só no ramo do computed goto (desde `c6475af`, antes da J30). Agora compila e passa 202/202
(`run_tests.sh --bytecode`, testes de C++ incluídos).

### 122. O que uma instância persistente nova guardava podia ser libertado (GRAVE; CORRIGIDO na J30)
Uma instância de uma classe `persistent(true)` fica fora da lista do GC e nascia preta: na primeira coleta o marcador
saltava-a e os objectos que só ela guardava eram libertados. Teste em `test_embedding` (falha antes: 311/1; depois
312/0, também em ASAN e em stress de GC). Visto no código e não testado: uma instância persistente que não é alcançada
numa coleta também não segura os seus campos (não é raiz).

### 123. A variável de um `for` desaparecia com o ciclo (GRAVE; CORRIGIDO na J31; alvos `for a, b in` na J33)
```python
def last_index(items, target):
    for i in range(len(items)):
        if items[i] == target:
            break
    return i                 # zen: None (era um nome por definir)   CPython: o índice
```
J33: os alvos de `for a, b in ...` e de `for i, (a, b) in ...` tambem ficam (locais da funcao, ou globais no topo).
Também `for item in items: pass` seguido de `item`, e a variável lida num `except` do mesmo `try`. Era `None` em silêncio;
com o 13 passou a `NameError`. Agora a variável é um local da função (o ciclo escreve-lhe directamente) ou, num
`for ... in range(...)`, recebe uma cópia à saída (a cada volta, no topo do módulo e dentro de um `try`); um ciclo que não
chega a correr deixa o valor que o nome já tinha. No topo do módulo é uma global.
Fica por fazer: o alvo de um `for a, b in ...` (desempacotado) continua a morrer com o ciclo.
Teste: `tests/144_loop_variable_after.py`.

## Round 17 — encontrados na J34 (2026-12-06)

### 124. `x in lista`, `lista.index`, `lista.count` e `lista == lista` ignoravam o `__eq__` do utilizador (GRAVE) — CORRIGIDO na J34
`Cell(1, 0) in path` dava `False` com um `__eq__` por valor; `path.index(Cell(1, 1))` dava `ValueError`. A igualdade profunda
(`values_deep_equal`) passa a chamar `__eq__` de instâncias que o têm, como o caminho das chaves de dict. Teste 163 e `tests/diff/33`.

### 125. Vírgula final numa chamada ou num `def` era erro de compilação (GRAVE para código escrito por modelos) — CORRIGIDO na J34
`f(1, 2,)`, `def f(a, b,):`, `len(x,)`, `print(a,)` e `range(3,)`. Teste 162.

### 126. Um erro de `math.f()` aparecia uma chamada nativa depois (GRAVE) — CORRIGIDO na J34
`v = math.factorial(-1)` seguido de `print("depois")` escrevia `depois` e só então levantava. O `OP_CALLMOD` e o caminho de módulos do
`OP_INVOKE` não olhavam para `had_error_` depois de chamar o nativo. Teste 163.

### 127. `lista.remove(x)` remove o índice, não o valor (GRAVE) — CORRIGIDO na J35 (remove o primeiro igual a `x`, `ValueError` se não há; `del a[i]` e `a.pop(i)` são as formas por índice; teste 166 e `diff/35`)
`[5, 0, 1].remove(1)` dá `[5, 1]`; o CPython dá `[5, 0]`. Documentado em `docs/zenpy_python_compat.md`. Código escrito em Python perde
um elemento errado em silêncio. J35: passou a remover pelo valor (decisão de 2026-12-06); `tarefas/J34/consumidores.md` linha 39.


### 128. `lista.insert(i, x)` com `i` fora de `[0, len]` levantava `IndexError` (CORRIGIDO na J35)
O CPython corta o índice (negativo conta desde o fim, depois fica em `[0, len]`). Achado pela bateria contra o CPython
(`tools/fuzz`), 37 dos primeiros 200 programas. Teste: `tests/167`, `diff/36`; `consumidores.md` linha 41.

### 129. `del a.b[k]`, `del a[i][j]`, `del d["k"][0]` não compilavam (CORRIGIDO na J35)
Só `del nome[k]` funcionava. O alvo é agora tudo até ao último `[`. Teste: `tests/168`, `diff/37`.

### 130. `|=`, `&=`, `-=`, `^=` em sets criavam um set novo (GRAVE; CORRIGIDO na J35)
`b = a; b |= {9}` não mudava `a`; `def merge(dst, src): dst |= src` não mudava o set do chamador. Quatro opcodes novos
(`OP_SUB_AUG`, `OP_BAND_AUG`, `OP_BOR_AUG`, `OP_BXOR_AUG`, bytecode 2.23) partilham os handlers de OP_SUB/BAND/BOR/BXOR e
trocam o conteúdo do set da esquerda. Com inteiros o caminho é o mesmo. Teste: `tests/169`, `diff/38`.

### 131. A classe e a linha de vários erros não eram as do CPython (CORRIGIDO na J35)
`None.f()` dava `RuntimeError` (agora `AttributeError`); `f(k=1)` com `f` por definir dava `RuntimeError` (agora `NameError`);
nativos com a contagem de argumentos errada (`sorted()`, `math.sin()`) davam `RuntimeError` (agora `TypeError`); um erro de
contagem de argumentos de uma função do utilizador mostrava o quadro da função chamada na linha 0 (agora o quadro é o do
chamador); o `NameError` de um nome por definir e o `TypeError` de `for i in 5:` davam a linha do comando anterior; um erro
dentro de `{...}` de uma f-string dava a linha 1. Testes: `tests/170`, `diff/39`, `tests/errors/*_line.py`.

### 132. Argumentos a mais numa função builtin ou em `lista.append` eram ignorados (CORRIGIDO na J35)
`abs(x, 0)`, `set(a, 0)`, `round(x, 1, 0)`, `reversed(a, 0)`, `dict(a, 0)`, `list(a, 0)`, `sorted(a, 0)`, `int(1.5, 0)`;
`append(a, b)` acrescentava os dois. Agora `TypeError` (`ZEN_NATIVE_MAX` nos bits altos de `flags`, só para a tabela `base`;
`push(a, b)` continua variádico). Os métodos de `str`/`list`/`dict`/`set` e as funções dos módulos continuam a ignorar
argumentos a mais (ver 136). Teste: `tests/171`, `diff/40`.

### 133. `v[f()] = g()` avalia `f()` antes de `g()` (menor; CORRIGIDO na J36, ver 144)
O CPython avalia primeiro o lado direito e só depois o contentor e o índice. O compilador, de uma passagem, já tem o índice em
registos quando vê o `=`; mudar a ordem exigiria reordenar código com saltos. Só se nota quando a chamada do índice muda o que o
lado direito lê. Achado pela bateria (seed 2394).

### 134. Um campo declarado e nunca atribuído lê `None` por índice (menor; CORRIGIDO na J44, ver 176)
`self.zz` num método, ou `obj.zz` de uma classe conhecida, não levanta `AttributeError` se `zz` aparece noutro sítio da classe
(medido na J30: o teste no `OP_GETFIELD_IDXC` custou 13% de ciclos em `objects`). Também afecta `self.nome_errado(...)`
(`TypeError: ... is not callable` em vez de `AttributeError`). O mutador não troca nomes de campos lidos.
Corrigido na J44 (176): um campo sem valor no corpo da classe começa no sentinela `missing` (o `new_instance`), e as
leituras por índice (`GETFIELD_IDX`, `GETFIELD_IDXC`, `GETFIELD_MUL`/`SUB`, `FIELD_MULADD`) testam-no: o valor da
classe se o houver, senão `AttributeError`. Custo medido (`perf stat`, 5 corridas): `bench/py/objects.py` +6,7%
instruções / +5,0% ciclos; `game_frame.py` +4,3% / +2,2%. Teste `tests/211_unset_field_attribute_error.py` (igual ao
`python3`).
Revisão (J44c): o `instance_field` e o `del` confundiam "a classe deu `None`" com "a classe não tem valor"
(`class A: k = None`, `a.k = 3`, `del a.k`, `a.k` dava `AttributeError`; o Python dá `None`). Agora só `unset`/`missing`
contam como sem valor; o `del` marca o campo `missing` e a leitura mostra o valor da classe (um segundo `del` dá
`AttributeError`, como no Python). Daí apareceu o `grow_field_defaults` (campo dinâmico acrescentado a uma instância)
a encher os lugares novos com `None` em vez de `unset`: corrigido. O teste nos três opcodes fundidos passou para o
caminho lento (o sentinela não passa o teste de número; ver 178). Medido outra vez (`perf stat -r 5`, Release,
instruções / ciclos, três medições de ciclos):

| | antes do 134 | 134, 1.ª versão | 134 revisto |
|---|---|---|---|
| `objects` instruções | 4,199 G | 4,480 G (+6,7%) | 4,260 G (+1,4%) |
| `objects` ciclos | 1,016 G | 1,066 G (+5,0%) | 1,045–1,056 G (+3–4%) |
| `game_frame` instruções | 7,464 G | 7,785 G (+4,3%) | 7,485 G (+0,3%) |
| `game_frame` ciclos | 2,096 G | 2,141 G (+2,2%) | 2,170–2,190 G (+3,5–4,5%) |

As instruções voltaram quase à base; os ciclos não acompanham (no `game_frame` sobem com menos instruções): é o
efeito de disposição do interpretador que a J30 já tinha visto. Testes 211 (com o `del` e o campo dinâmico) e 212.

### 135. Em `obj.nome_errado(f())`, `f()` corre antes do erro (menor; ACEITE/DOCUMENTADO na J45)
O CPython procura o atributo primeiro e falha sem avaliar os argumentos. Só muda o que um programa que vai falhar imprime antes.
Medido na J36: fechar pede uma procura do método antes dos argumentos em todas as chamadas que dão certo e têm uma chamada nos
argumentos (`self.balas.append(Bala())`, `no.set_position(Vec3(...))`, cerca de 2600 linhas dos jogos). Uma procura por nome a
mais custa ~75 instruções: +16% num ciclo de `o.m(f())` + `xs.append(f())`. Fica aberto.

### 136. Argumentos a mais em métodos de `str`/`list`/`dict`/`set` e nas funções dos módulos são ignorados (menor; CORRIGIDO EM PARTE na J36 e na J50, ver 143)
`'x'.title(0)`, `xs.sort(0)` (aceita `"desc"` por desenho), `math.sqrt(4, 1)`. Falta a aridade máxima por método.
Também com argumentos a menos nas funções de módulo que não verificam: leem o registo que lá estava e devolvem um número
(`math.radians()`, `math.ping_pong()`); o ASAN não vê acesso inválido (as que esperam um objeto dão `TypeError`).
J50: ver 143 para o que passou a ser `TypeError` e o que fica.

### 137. `len`, `range`, `super`, `iter`, `next` verificam os argumentos ao compilar (menor; ACEITE/DOCUMENTADO na J45)
`len(x, 0)` e `len()` são erro de compilação e o programa não corre; o CPython levanta `TypeError` em execução, depois de
imprimir o que vem antes. O erro acontece mais cedo e é claro; o mutador evita estes nomes.

### 138. Iterar uma lista que o ciclo muda (`zip(a, b)` com `b` alterada no corpo; ACEITE/DOCUMENTADO na J45, ver 145)
`zip` constrói os pares no início; o CPython lê as listas ao vivo. O gerador copia as listas que usa (`list(v)`).

### 139. `val_nil()` deixava o payload sem inicializar: um `None` podia passar por nome por definir (GRAVE; CORRIGIDO na J35)
`is_undefined_global()` e `is_missing_field()` lêem o payload de um nil. `val_nil()` só escrevia o tipo, por isso um `None`
construído sobre um sítio da pilha que antes tivera um desses valores era lido de volta como `NameError: name 'x' is not
defined` (ou como campo em falta). Apareceu como 10 programas "máquina de estados" que só falhavam no binário de stress
(`-O0`, `nxt = tabela[estado].get(ev)` seguido de `if nxt is None`); o release tinha a mesma probabilidade de colisão, só não
a mostrava. `val_nil()` limpa o payload. Teste: `tests/cpp/test_embedding.cpp` (corre sob o binário de stress e o ASAN).

Custo medido (instruções, `tools/speed_gate.sh`): limpar o payload em todos os `val_nil()` custou até +12% em chamadas (o laço
`*p = val_nil()` de `clear_new_regs` passou a ser um `memset`) e, depois de repor esse, +3,7% em chamadas de método (a
alocação de registos de `execute` muda com cada `val_nil()` do ciclo). Ficou assim: `val_nil()` limpo em tudo o que fica
fora do ciclo (nativos, métodos de `dict`/`list`/`set`/`str`, API de embedding, `LOADNIL`, valores por omissão de campos
de classe) e `val_nil_bare()` (só o tipo, como antes) no preenchimento de registos de uma chamada (`clear_new_regs`), nos
retornos, nos valores por omissão de instâncias e nas tabelas de métodos. Sobra um risco pequeno (ABERTO): um registo que
copiou um campo em falta e é depois reutilizado por um desses `None` do ciclo pode levar o payload e passar por campo em
falta ou nome por definir. Mais 3 sítios limpos no ciclo chegaram a +1,3% (limite 1%).
J50: confirmado que o texto é este e que não se mexe (o custo medido já passa o limite da tarefa, +0,2%).

## Round 18 — J36 (2026-12-07)

### 140. `s &= set()` dentro de `for x in s:` rebentava o processo (GRAVE, segfault; CORRIGIDO na J36)
`|=`, `&=`, `-=`, `^=` (J35, bugs 130) trocavam a tabela de nós do set; o `for` em curso guardava a capacidade antiga como fim e
lia para além da tabela nova (ASAN: heap-buffer-overflow em `iter_step_table`; release: SIGSEGV). E uma mudança de tamanho sem
crescimento (`|=` com um item, `-=`, `&=`, `^=`, `remove`, `discard`, `clear`) não levantava nada. Os quatro operadores
reescrevem agora o set na própria tabela, que cresce mas nunca encolhe; o set guarda o tamanho com que o `for` começou e
compara-o no fim: diferente é `RuntimeError: set changed size during iteration`. O passo por elemento não muda (só o início e
o fim de cada ciclo). Teste: `tests/172`, `diff/41`.
Diferenças que ficam: o erro vem no fim do ciclo (o CPython dá-o no passo seguinte; é o que o dict do zenpy já fazia), e um
segundo `for` (ou `list(s)`) sobre o mesmo set dentro do ciclo volta a registar o tamanho, por isso o de fora não vê uma
mudança feita antes dele. Mudança de comportamento: `remove`, `discard` e `clear` no próprio `for` passam a levantar; nenhum
dos 2190 scripts dos jogos o faz.

### 141. `del d[k]` / `d.pop(k)` dentro de `for k in d` não levanta (menor; POR DESENHO, documentado)
O CPython levanta `RuntimeError`; o zenpy percorre as chaves que restam (os nós não mudam de sítio). Mais permissivo, sem
valores errados.

### 142. `dict(zip(chaves))` e outros itens que não são pares davam `TypeError` (menor; CORRIGIDO na J36)
O CPython levanta `ValueError: dictionary update sequence element #0 has length 1; 2 is required`, e `TypeError` só quando o
item não é uma sequência. E um par que não fosse lista (`dict(["ab"])`, um range, um set de dois) dava erro. Teste: `tests/173`.

### 143. Argumentos a mais (bugs 136; CORRIGIDO EM PARTE na J36 e na J50)
Só onde o método já verificava a contagem, trocando o limite inferior por um intervalo no mesmo teste (nenhum ramo novo):
`str.find`, `replace`, `pad_left`, `pad_right`, `index`, `rfind`, `rindex`, `center`, `ljust`, `rjust`, `zfill`, `partition`,
`rpartition`; `dict.get`, `setdefault`, `pop`; `open`, `File()`, `File.seek`, `json.stringify`, `xml.stringify`,
`struct.unpack_from`, `http.get`, `post`, `download`. Falham também os argumentos que o zenpy não implementa e antes deitava
fora, devolvendo um valor errado (`s.index(x, início)`, `s.rfind(x, início)`, `s.find(x, i, fim)`). Teste: `tests/174`.
ABERTO, porque não há teste nenhum a que juntar o limite: `str.len`, `sub`, `upper`, `lower`, `strip`/`lstrip`/`rstrip`,
`reverse`, `title`, `capitalize`, `swapcase`, `is*`; `list.pop`, `len`, `slice`, `reverse`, `clear`, `join`, `sort`, `copy`;
`dict.keys`, `values`, `items`, `size`, `clear`, `copy`; `set.size`, `clear`, `values`, `copy`, `symmetric_difference`;
`math.random`, `math.prod`, as funções de `random` (menos `random` e `getrandbits`), `os.exit`, `File.read`. Também abertos
`net.recv`, `recvfrom`, `tcp_listen` e `http.ping`: respondem a uma contagem errada com `None`/`False` sem erro, e apertar o
teste faria falhar em silêncio uma chamada que hoje funciona.
J50: um teste `arg_count != 0` (`NO_ARGS()` em `vm_execute.inl`) nos métodos sem argumentos que criam um objeto, e um limite
máximo nos que já tinham um ramo para o argumento. `TypeError` agora em: `str.upper`, `lower`, `reverse`, `title`,
`capitalize`, `swapcase`, `isalpha`/`isdigit`/`isalnum`/`isspace`/`isupper`/`islower`; `list.copy`, `reverse`, `clear`,
`pop` (mais de 1), `sort` (mais de 1 posicional); `dict.keys`, `values`, `items`, `copy`; `set.values`, `copy`;
`random.seed`/`randrange`/`randint`/`uniform`/`choice`/`shuffle`/`sample` e `os.getcwd`. Teste: `tests/227`. Speed gate
contra o `013f6fd`: pior +0,05% (`tables`). Medido e desfeito, porque passa o limite de 0,2%: `str.len`, `list.len`,
`dict.size`, `set.size`, `dict.clear` e `set.clear` (+2,8% em `call_m_typed`, +2,5% em `method_call`, +1,3% em
`call_m_void`: as chamadas de métodos de classes, que não passam por estes cases, gastam mais instruções; a causa no código
gerado do `execute` não foi investigada), e o limite de `strip`/`lstrip`/`rstrip` (o mesmo efeito: +2,8%). O `list.clear`
passou; o `dict.clear` e o `set.clear` não. Ficam abertos: esses, `str.sub` e `list.slice`,
`time.time`, `time.sleep`, `json.loads`, `math.prod`, e `net.*` e `http.ping` (acima).

### 144. `v[f()] = g()` avaliava `f()` antes de `g()` (bugs 133; CORRIGIDO na J36)
Um alvo que precisa de mais do que uma carga (um índice, `a.b.c`, uma chamada) numa instrução em que um dos lados chama uma
função segue o caminho das atribuições em cadeia: valor primeiro, depois o contentor e o índice, como no CPython. Só
compilação; `self.x = f()` e instruções sem chamadas geram o mesmo código, e o bytecode de `v[i] = expr` não cresce: em 13
formas fica igual ou uma instrução mais curto (`self.v[i] = min(a, 3)`: 9 -> 8). Teste: `tests/175`.

### 145. `for i, x in enumerate(v)` e `for a, b in zip(xs, ys)` não viam o que o ciclo mudava (GRAVE; bugs 138; CORRIGIDO na J37)
Os pares eram todos feitos no início. `for i, x in enumerate(v): v[i + 1] += x` dava `[1, 2, 2, 2]` em vez de `[1, 2, 3, 4]`,
sem erro, e um `enumerate` de uma lista a que o ciclo acrescenta parava cedo; `enumerate(gerador_sem_fim)` não acabava.
Escritos como o iterável inteiro de um `for`, passam por um opcode novo (`OP_ZIPNEXT`, bytecode 2.24; o commit eef4b80 da
J36) que avança os argumentos durante o ciclo, sem criar pares: um ciclo destes fica 3 vezes mais rápido. Speed gate contra
o main bad91d1: pior +0,11% (`game_frame`). `zip`/`enumerate` usados como valor e dentro de compreensões continuam a construir
a lista no início (ABERTO, raro). Testes: `tests/176`, `tests/177`.
J50: as compreensões de lista, set e dict e o gerador passado a uma chamada (`comprehension_into`) passam a usar o
`OP_ZIPNEXT` quando o iterável é `zip(...)` ou `enumerate(...)` e a chamada acaba num `if`, `for` ou fecho de parêntesis
(sem opcodes novos): `[up(i, x) for i, x in enumerate(v)]` dá `[1, 2, 3, 4]`. Fica mais rápido e com menos memória (200 000
elementos: 0,70 s e 77 MB passam a 0,35 s e 49 MB, instruções -32%); o speed gate não mexe (pior +0,01%). Teste:
`tests/225`. O que fica: `z = zip(a, b)`, `enumerate(zip(a, b))` e `list(zip(a, b))` como valor continuam a construir os pares
logo.

### 146. `getattr`/`hasattr` numa classe não viam as variáveis de classe (GRAVE; CORRIGIDO na J36)
`hasattr(Cls, "x")` dava `False` e `getattr(Cls, "x")` `AttributeError`, quando `Cls.x` funcionava. Agora resolvem como
`Cls.x` (variáveis, herdadas também, métodos e `__name__`), e `setattr(Cls, "x", v)` muda uma variável declarada. Achado ao
escrever o motor falso da secção 1. Só o caminho dos nativos. Teste: `tests/178`.

### 147. `f = Cls.metodo; f(obj)` dava `TypeError` (menor; CORRIGIDO na J37)
`Cls.metodo` lido como valor é agora um método ligado a uma pequena função que faz `Cls.metodo(*args)`, como já fazia
`xs.append` (`builtin_method_value`): `f(obj, x)` corre com `obj` como `self`. Também `getattr(Cls, "m")`. Só o caminho
lento (`GETFIELD` numa classe). Ver também 164. Teste: `tests/188`.

### 148. `Base.x = v` depois de definida a subclasse não chega à subclasse (menor; FECHADO na J37 com erro claro)
Os campos de classe são copiados para a subclasse quando ela é criada: `A.i = 50` deixa `B.i` no valor antigo (o CPython lê o
de `A`). Fechar mexeria no esquema dos campos.
Fechado na J37 (`64088f9`): escrever uma variável de classe pela classe é `AttributeError` (ao compilar pelo nome, em
execução por variável ou `setattr`), documentado. J39: um atributo novo numa classe (`k = A; k.novo = 5`) dizia "methods
cannot be changed"; agora "methods and class attributes cannot be added or changed" (`tests/errors/class_new_attribute.py`).

### 149. Importar um módulo que importa um módulo podia rebentar (CRÍTICO; CORRIGIDO na J36)
Segfault (heap use-after-free): a fiber do módulo do meio só estava numa variável local C++, e uma recolha durante o import
mais fundo libertava-a ainda a correr. `import_script_module` e `run_nested` guardam agora a fiber de quem chamou numa
referência do host (e o import passa a correr a nova antes de alocar mais nada). Também rebenta no main 123751d. Achado
pela secção 1 (um nível do prisma-strike). Teste: `tests/179` (+ `mod179_*`).

### 150. `modulo.__name__` não existia (menor; CORRIGIDO na J37)
O nome vai no mapa `slots` do módulo, numa chave que nenhum nome pode ser (`-1`), quando o módulo é construído; um módulo
nativo (`math`) usa o nome global que o tem. Também com `import m as outro`, `getattr` e `hasattr`. Teste: `tests/187`.

### 151. Um atributo posto na instância não tapava um método com o mesmo nome (GRAVE: valor errado sem erro; CORRIGIDO na J37)
```python
p.shoot = outra
p.shoot()          # zen: o método da classe; CPython: `outra`
```
Decisão (sem teste na chamada de método): a atribuição falha. `self.shoot = f`, `p.shoot = f` e `setattr(p, "shoot", f)`,
com `shoot` método da classe ou de um pai, dão `AttributeError: 'P.shoot' is a method; zenpy instance attributes cannot
hide methods`: ao compilar quando o compilador vê os dois (também uma variável de classe com o nome de um método, e um
método com o nome de um campo que o pai declara), senão no caminho lento que acrescenta um campo (`instance_set_attr`) ou
ao criar a classe (`OP_CLASSSEAL`, para um pai de outro ficheiro; também no loader de `.zbc`). As escritas rápidas
(`SETFIELD_IDX`, `SETFIELD_IDXC`, o ciclo por nome de `SETFIELD`) só escrevem nomes que já estão em `field_names`, e nenhuma
classe pode ter um campo com o nome de um método (prova no log da J37). De caminho:
- `cb = self.handler` numa base cujo `handler` só uma subclasse declara lia `None` (o compilador fazia de `handler` um campo
  da base); `self.label()` também criava um campo. Agora um nome que só uma subclasse do ficheiro tem como método vai por
  nome, e uma chamada `self.f(...)` não cria campo.
- O compilador copiava todos os campos de uma classe viva da VM (os acrescentados em execução também) para uma tabela de
  256, sem limite (escrita fora da tabela com uma classe de mais de 256 campos), e um nome nulo rebentava a emissão.
- Mudança de comportamento: `tests/134` fazia `x.hello = 3` sobre um método (agora erro). O motor falso põe as
  propriedades do motor com `_e_set`, que salta um nome que a classe do script tem como método (era um `delattr` depois).
Testes: `tests/184` (+ `mod184_*`), `tests/errors/151_*`.

### 152. `Cls.x` de um campo que só `self.x = ...` cria dava `None`; um método com esse nome ficava tapado (CORRIGIDO na J36)
`Base` faz `self.name = n` e `Filho` define `def name(self)`: `Filho.name` era `None`. Agora um campo sem valor no corpo da
classe não é atributo da classe (`AttributeError`, como o CPython) e o método com esse nome é encontrado. Teste: `tests/178`.

### 153. `None.x = 1` era `RuntimeError` e não `AttributeError` (CORRIGIDO na J36)
Um `except AttributeError` não o apanhava. Teste: `tests/178`.

### 154. `repr` de algumas potências de dois tinha 17 dígitos em vez de 16 (menor; CORRIGIDO na J36)
`repr(2.0 ** -44)`: `5.6843418860808015e-14`, CPython `5.684341886080802e-14` (46 das 2098 potências). O valor era o mesmo.
Achado pelo hash de estado de uma moto ao fim de 1158 frames. Teste: `tests/180`.

### 155. Herdar de uma classe importada no mesmo ficheiro trocava os campos (CRÍTICO: valores errados sem erro; CORRIGIDO na J36)
```python
from base import Node            # ou `import base; Base = base.Node`
class Auto(Node):
    def go(self):
        self.x = 5
        return self.a              # zen: o `self.b` do pai; CPython: `self.a`
```
O compilador numera os campos; sem a classe do pai (ainda não importada) a filha numerava os seus por cima dos do pai. Agora,
com o pai desconhecido ao compilar, `self.x` dessa classe (e das que a herdam) vai por nome, e um nativo (`__class_open__`)
dá-lhe os slots do pai e põe as variáveis do corpo ao criar a classe. Nada muda no ciclo de execução nem nas classes com o pai
conhecido. Não acontece nos 1587 scripts dos jogos (0 classes herdam de um nome vindo de `from`); os módulos que usam um nome
de quem os importou já estavam certos. Teste: `tests/181` (+ `mod181_*`).

### 156. Um `set` vazio e um `range` vazio eram verdadeiros em `if`/`while`/`not`/`and`/`or` (CRÍTICO; CORRIGIDO na J36)
`while abertos:` num A* nunca acabava e `if a & b:` corria sem nada em comum. `bool(s)`, `any` e `all` estavam certos: só os
saltos usavam outra função (`is_truthy_full`), que não conhecia `set` nem `range`. Também no main 123751d. Achado pelo jogo
de plataformas da secção 2 (o herói "morria nos espinhos" no primeiro frame). Teste: `tests/182`.

### 157. `sum()` de floats soma da esquerda para a direita; o CPython 3.12+ compensa o erro (menor; ACEITE/DOCUMENTADO na J45)
`sum([0.1] * 10)`: `0.9999999999999999`, CPython 3.12 `1.0`; `sum([1e16, 1.0, -1e16])`: `0.0`, CPython `1.0`. Até ao 3.11 o
CPython dava o mesmo que o zen. Achado pelo jogo de estratégia da secção 2 (o centro de um esquadrão).

### 158. `math.dist` e `math.hypot` diferem do CPython no último dígito (menor; ACEITE/DOCUMENTADO na J45)
O CPython arredonda a norma corretamente; o zen soma os quadrados escalados (`dist`) ou usa o `hypot` da libm: `dist` difere
em 717 de 2000 pares aleatórios, `hypot` em 16. Achado pelo corredor da secção 2 (curvatura da pista).

### 159. `math.hypot` com um número de argumentos diferente de 2 calculava com registos antigos (grave; CORRIGIDO na J36)
`math.hypot(3, 4, 12)` dava `5.0` (CPython `13.0`) e, depois disso, `math.hypot(-3)` dava `12.37`. Em Python as duas formas
são válidas. Agora é `TypeError`; a norma em N dimensões fica por fazer (`math.dist` já a calcula). Nenhum script dos jogos
o faz. Teste `tests/183_hypot_argument_count.py`.
J37: `math.hypot(*xs)` aceita qualquer número de argumentos, como o Python 3.8+ (`hypot()` é 0, `hypot(x)` é `abs(x)`, a
norma em N dimensões escalada pelo maior, `inf` ganha a `nan`). Teste reescrito: `tests/183`.

### 160. `File.read()` sem tamanho devolve `""` em `/proc`, pipes e outros ficheiros sem tamanho (menor; CORRIGIDO na J39)
O tamanho vem de um `seek` ao fim, que ali dá 0. `read(n)` funciona. Achado pela medida de memória da secção 3.
\n
Correção (J39): `read_to_end` (`text_internal.h`) lê aos blocos até ao EOF; o tamanho do `seek` é só uma pista. Usado
em `File.read`/`readlines`/`readbytes` e `io.read`/`readlines`/`readbytes`. De caminho: `read(-1)` dava `""` (agora lê tudo) e
`readbytes(n)` além do fim dava `n` bytes com zeros no fim. Teste `tests/205_read_to_end.py`.

### 161. Com um programa grande carregado, cada recolha custa ~2 ms e um frame pesado faz dezenas (desempenho; MELHORADO na J37/J41, o resto a medir num jogo real)
Com o motor falso (~150 classes): 8845 objetos, 3.5 MB, 2.2 ms por `collect()` (programa vazio: 0.01 ms). Perfil de uma
recolha: 36% a varrer as vtables (indexadas pelo número global do seletor, a maior parte `None`), 15% o sweep, ~8% a
tabela de strings. O limiar é `max(2 x vivo, 4 MB)` e um tuplo de dois custa ~190 bytes (é uma lista; CPython 56), por
isso um frame que faz muitos tuplos recolhe muitas vezes: a cidade chega a 75 recolhas num frame (109 ms; CPython, em
2000 frames: p99 5 ms, pior 17), o roguelike a 15. Possível: marcar só os slots usados de cada vtable. Não se pode simplesmente
deixar de a marcar: o loader de `.zbc` cria objetos para a vtable que não são os do mapa de métodos.
Estado em 2026-12-11 (v2.0.0): o texto acima é de antes da J37 e da J41. A J37 passou a marcar só as entradas usadas
das vtables (`vtable_used`) e deixou de reconstruir a tabela de strings. A J41 trouxe o coletor por páginas, com
cabeçalho de 8 bytes, e os tuplos pequenos com os itens dentro do objeto: um par ocupa 64 B. Medido com
`tools/fakeengine/run.py --session times --own`, 3000 frames:
- city: pior frame 5,25 ms, GC 2,26 ms por frame com recolha (mediana), no máximo 2 recolhas num frame, heap 6,7 MB;
- strategy: pior frame 2,9 ms, GC 1,8 ms;
- roguelike: pior frame 1,1 ms, GC 0,5 ms.
Nenhum frame passa dos 16,7 ms. O que resta é o custo de uma recolha completa, ~0,35 ms por MB de heap vivo: só um jogo
real com dezenas de MB de heap de scripts diz se isso pesa.

## Round 19 — J37 (2026-12-07)

### 162. As funções de `math` aceitavam qualquer valor como 0 (GRAVE: valor errado sem erro; CORRIGIDO na J37)
`math.sqrt("4")` dava `0.0`, `math.hypot("a", 1)` `1.0`, `math.sin(None)` `0.0`, `math.clamp("a", 0, 1)` `0.0`; e as de aridade
fixa com argumentos a menos (`math.clamp(5)`, `math.lerp(1, 2)`) liam registos antigos (a chamada de um nativo de módulo não
conta os argumentos). Agora: `TypeError` com o tipo, e a contagem verificada em cada função de `math`. A conversão e o teste
são o mesmo passo (`math_num`), por isso as chamadas ficaram mais baratas (`atan2` -15, `hypot` -6, `sqrt` -6 instruções).
O resto dos nativos de módulo com aridade fixa continua sem contar (ver secção 1 da J37). Teste: `tests/185`.

### 163. Uma chamada com palavras-chave a um método que não existe era `TypeError` (menor; CORRIGIDO na J37)
`None.sort(key=f)`, `(5).sort(key=f)`, `"s".nada(k=1)`, `f.nada(k=1)`, `range(3).nada(k=1)`: `TypeError: sort() got an
unexpected keyword argument 'key'` em vez de `AttributeError` (o mutante `none_attr_class`, semente 656 de
`GATE_START=900000`). O caminho das palavras-chave dos métodos de tipos da VM verificava as palavras antes de saber se o
método existe. Também `zen_type_name` de um `range`, de um método ligado e de um gerador. Teste: `tests/186`.

### 164. `A.metodo(b)` com `b` de outra classe escrevia nos campos de `b` (GRAVE: valor errado sem erro; CORRIGIDO na J37)
```python
class A:
    def set(self): self.a = 1
class B:
    def __init__(self): self.b = 0
A.set(b); print(b.b)    # zen: 1; CPython: 0
```
O método lê e escreve os campos pelos índices de `A`. Agora chamar um método pela classe com uma instância que não é da
classe nem de uma subclasse é `TypeError: A.set() needs an instance of A as self, got B` (caminho lento, `Cls.m(obj)`);
um `self` que não é instância continua permitido (uma classe usada como espaço de funções: `Util.twice(4)`). Teste:
`tests/188`.

### 165. J37 secção 1: `tests/crazy` (GRAVE: crashes, bloqueios e valores errados sem erro; CORRIGIDOS na J37)
Cada caso de `tests/crazy/` é um programa e o que o CPython faz com ele (`NOME.out`, ou `# expect: X`); `run.py` corre-os
em release, `--zbc`, ASAN+UBSan e GC stress. A lista completa, por família, está em `tarefas/J37/report.md`. Os maiores:
- crash: lambdas aninhadas (~180; a pilha C do compilador), 17 ciclos aninhados (`loops[16]` do compilador), um corpo de
  ciclo com mais de ~16000 instruções (o salto de 16 bits dava a volta: use-after-free / soma errada), `json.loads("["*100000)`,
  geradores dentro de geradores (~3000; pilha C), `"%300d" % 5` e `"%-300s" % s` (escrevia fora de `tmp[128]`),
  `"ab".repeat(2**32+1)` (32 bits e escrita fora do buffer), `list.remove` com um `__eq__` que esvazia a lista (memmove de
  tamanho negativo), qualquer alocação falhada (ponteiro nulo; agora `MemoryError: out of memory` e saída 1).
- bloqueio: `1 ** 10**10`, `list(range(M-2, M))` perto de 2**63, `"%2000000000d"` (capacidade `int` a dar a volta).
- valor errado: `match` com mais de 128 casos (o caso seguinte também corria), literais e `int()` acima de 64 bits
  (encostavam a 2**63-1), `(-3)**40`, `(-2**63)//-1`, `abs(-2**63)`, `1 // 0.1`, `round(1e300, 2)`, `len(range(0, 2**63-1, 2))`
  negativo, `range(10)[100]`, `"abcd" * 2**62 == ""`, repr/`==`/chaves de tuplos com mais de 256/512/32 níveis, `x in lista`,
  `lista.count(x)`, `lista.index(x)` e `lista == [..]` sem chamar o `__eq__` de uma instância contra um int ou uma string,
  um gerador que levantou voltava a levantar em vez de acabar, `"%.2000000000f"` dava `""`, `"%s %"` cortava o `%`, um
  `__hash__`/`__eq__` que levanta dentro de `in`/`d[k]`/`set.add` não se apanhava (ip antigo) ou acabava o programa com
  código 0 sem nada escrito (`key_error_` esquecido).
Testes: `tests/crazy/` (243 casos), `tests/78` atualizado (`(-2**63)//-1` é `OverflowError`).

## Round 20 — J39 (2026-12-10)

### 166. `a = b = v` dentro de uma função declarava só `a` como local (GRAVE: valor errado sem erro; CORRIGIDO na J39)
`b` era escrito como global do módulo (sem `global`: uma global `b` do módulo ficava estragada) e a local `b`, usada a
seguir (`b = min(b, x)`), lia `None` ou o que estivesse no registo. A cadeia de nomes simples (`chain_assign_kind` 1)
seguia o caminho normal da atribuição, que só declara o primeiro alvo; dentro de funções passa agora pelo
`chain_assignment`, como as cadeias complexas (um `MOVE` a mais por cadeia, só nessa linha). Achado pela demo
`tests/manual/softbody` (`x0 = y0 = 1e30` numa caixa envolvente). Teste `tests/206_chain_assign_function_locals.py`.

## Round 21 — J40 (2026-12-10)

### 167. Um gerador retomado por baixo de uma chamada nativa parava a meio (GRAVE: erro falso ou gerador cortado; CORRIGIDO na J40)
`external_call_stop_depth_` (a profundidade onde o `execute()` de uma chamada nativa, como `A.metodo(self)`, a `key` do
`sorted` ou um `__repr__`, deve voltar) é um só valor da VM, mas era comparado com o `frame_count` da fibra que estivesse a
correr. Um gerador corre na sua fibra: o primeiro `return` de uma função que ele chamava (`self.wrap(...)`) deixava-a com
1 frame, abaixo da profundidade do nativo, e o `execute()` voltava com o gerador ainda RUNNING. A seguir: "a generator
cannot consume itself" / "cannot iterate running fiber", ou valores em falta. Agora quem corre outra fibra (os 5 sítios
que retomam um gerador no `for`/`next`, `generator_next`, o `resume` de fibras e o `run_nested`) põe a profundidade a -1
enquanto ela corre e repõe-a depois; nada muda no caminho quente (e os `return` dentro de geradores passam a usar o
caminho rápido). Achado numa demo (`Animal.choose(self, world)` com `list(world.neighbours(...))`). Reprodutor:
`tests/210_generator_under_native_call.py`.

### 170. `print(*xs)` é um erro de compilação (menor: divergência do Python; CORRIGIDO na J45)
`print(*xs)` e `print(0, *xs)` dão "'*' unpacking works in a call (f(*xs)) and in an assignment target, not inside a
list, tuple or set", mas são chamadas. Numa função do script (`f(0, *xs)`) funciona; o `print` deve ser tratado à parte
pelo compilador (`compiler_expressions.cpp`). `docs/zenpy_python_compat.md` diz que o `*` funciona nos argumentos de
uma chamada. Mínimo: `xs = [1, 2, 3]` e `print(*xs)` (o CPython escreve `1 2 3`; o zen não compila: "'*' unpacking
works in a call ... not inside a list, tuple or set").
Correção: o `print` é uma instrução (`OP_PRINT` por valor), não uma chamada, e o `*` só era aceite nas chamadas. O
`print_statement` aceita agora `*expr` em qualquer posição: com um argumento assim, cada valor sai sozinho (`C=2`) com
o separador antes dele quando já saiu um (um registo-bandeira, porque o número de valores só se sabe ao correr), e o
`*expr` é um ciclo sobre o iterável compilado como um `for` (iterável, índice, item; `FOR_NEXT` no fim). Só opcodes que
já existiam: o formato do bytecode não muda. Teste `tests/213_print_star.py` (igual ao `python3`: listas, string,
gerador, dict, vazio com `sep`, `end`, dois `*`, dentro de uma função e de um ciclo).

## Round 22 — J44, apps de jogo (2026-12-11)

### 171. Um erro num script chamado por um nativo deixava os frames do callee na fibra (GRAVE: valores errados, `print` repetido, script parado; CORRIGIDO na J44)
Um nativo chamado do script volta a chamar o script (`call_fn`, `call_method`, o `__init__` do `make_instance`, um
operador): se o callee falha, o `execute()` aninhado pára onde está e os frames do callee ficam na fibra. O
`call_fn_bound`, o `make_instance(klass, args, n)` e o `invoke_operator` repunham o `stack_top` mas não o
`frame_count` (os dois `invoke` já o faziam). Um host que limpa o erro e continua (é o que um `emit` de sinais faz com
um listener que falha) voltava ao script com um frame a mais: o `return` seguinte tirava o frame errado. Mínimo, com
um nativo `call_it(f)` que faz `vm->call_fn(f)` e `vm->clear_error()`:
`def bad(): return 1 // 0`, `x = call_it(bad)`, `print([1])` escreve `[1]` duas vezes; `y = f()` (que devolve 5) dá
`<object>`; `print(tick(), call_it(bad), tick())` pára o script sem mensagem. Agora `VM::drop_failed_frames` (em
`vm.h`) fecha os upvalues abertos acima da base da chamada e repõe a profundidade nos cinco pontos de entrada. Achado
pelo `tests/manual/gamehost` (`probes/nested_errors.scene`). Teste `test_host_swallows_callback_error` no
`test_embedding` (os casos do `call_fn` e da closure falham sem a correção; o do `__init__` passava já).

### 172. O erro de um callback chamado por um nativo perde-se quando há um `try` mais acima (média: erro invisível; CORRIGIDO na J44)
O `handler_in_reach()` procura um `try` em todos os frames da fibra, também abaixo da fronteira do nativo
(`external_call_stop_depth_`). Com um `try` à volta da chamada ao nativo, o erro do callback fica pendente (não é
escrito no `print_err`), à espera de que o nativo devolva -1 e o `try` o apanhe. Um host que limpa o erro e volta
normalmente (um `emit` com um listener que falha) perde-o sem rasto: nem mensagem nem exceção. Mínimo (o mesmo
`call_it`): `try: call_it(bad)` / `except Exception: ...` não escreve nada e não entra no `except`. Sem `try` a
mensagem aparece. Não corrigido: o `handler_in_reach` não pode parar na fronteira (a `key` do `sorted` que falha tem de
chegar ao `try` do script), e o host não tem como escrever uma exceção pendente: precisa de uma API pública (por
exemplo `VM::report_pending_error()`) ou de outra regra. Visto no `gamehost`
(`probes/nested_errors.scene`: o erro do listener aparecia como "signal failed with no error text").
Correção (a regra: **um erro só fica calado quando chega a um `except`**), sem API pública nova: o `VM::clear_error()`
escreve a exceção retida que ainda não foi escrita (`had_error_`, sem `fatal_error_`, `pending_exception_` não nil)
como não apanhada, com o mesmo texto que sairia sem o `try`, e só depois limpa. A escrita é o `write_uncaught`, separado
do `report_uncaught` para não pôr a fibra em `FIBER_ERROR` (o host pode limpar dentro de uma corrotina que continua).
O `take_exception` (o `StopIteration` de um iterador, consumido de propósito) usa a limpeza calada `discard_error()`;
não há outros chamadores do `clear_error` na libzen, nos módulos nem nos bindings. Teste
`test_host_clear_error_writes` no `test_embedding` (o caso com `try` falha sem a correção; os outros são guardas). O
`gamehost` chama agora o `clear_error()` antes de ler o texto.

### 173. Um método nativo que levanta um erro e devolve uma contagem deixava o script continuar (GRAVE: código corre depois de um erro; CORRIGIDO na J44)
Um nativo que chama `vm->runtime_error()` e volta com 0 ou 1 (um `void` do `zen_bind`, ou um nativo cru que não
devolve -1, como o `add_child` do `test_node_engine` e do `gamehost`) falhou. As chamadas a funções globais verificam o
`had_error_` depois do nativo; as chamadas a métodos (`OP_INVOKE`, o caminho da vtable, `super().m()`), as funções de
módulo e os getters/setters de propriedades só viam `nret < 0`. O erro era escrito como não apanhado e o script
continuava: `t.fails()` seguido de `print("depois")` escrevia "depois"; `print("A", t.fails())` num `try` escrevia "A"
antes do `except`. Agora esses sítios saem pelo caminho do erro quando o `had_error_` está posto. Achado pelo
`gamehost` (`probes/stale_refs.scene`: o rótulo do `add_child` saía duas vezes). Teste
`test_native_raises_and_returns` no `test_embedding` (os três casos falham sem a correção).

### 174. Três entradas do host não limpavam os registos do callee: o GC lia valores velhos ou nunca escritos (GRAVE: o GC pode marcar um objeto já libertado; CORRIGIDO na J44)
O `invoke(instância, slot, ...)` (o que um motor usa para o `_process`), o `invoke(instância, "nome", ...)` e o `__init__`
do `make_instance(klass, args, n)` punham o `self` e os argumentos na pilha e subiam o `stack_top` até `base + num_regs`
sem limpar os outros registos. O GC percorre todos os registos do frame: lia o que uma chamada anterior lá deixou (que
pode apontar para um objeto já recolhido) ou memória da pilha nunca escrita. O `invoke_operator` e o `call_fn` já
limpavam. Achado pelo valgrind no `gamehost` (shooter, `ZEN_GC_STRESS_EVERY=50` e `--collect`: "Conditional jump depends
on uninitialised value" em `gc_mark_value`, origem no `new_fiber` do `VM()`); o caso dos valores velhos o valgrind não o
vê. Agora os três limpam de `1 + nargs` até `num_regs`. Teste `test_host_call_clears_registers` no `test_embedding`
(enche a pilha acima do `stack_top` com um marcador; os três casos falham sem a correção).

### 175. `VM::make_instance(klass, args, n)` não corria o `__init__` de uma classe de script (GRAVE: objeto por inicializar sem erro; CORRIGIDO na J44)
Procurava o construtor pelo selector `"init"`, um nome antigo; o interpretador usa o `init_selector_` (`__init__`). Um
host que cria uma instância de uma classe do script com argumentos recebia um objeto sem campos e sem erro. O ramo
nativo (o `__init__` das exceções) nunca tinha corrido e passava o `self` em `args[0]` em vez de `args[-1]`: com o
selector certo rebentava no `exc_init` (`raise ValueError` sem parênteses passa por aqui). Agora usa o `init_selector_`
e o ramo nativo vai pelo `call_native_from_cpp`, como o `invoke`. Também quer dizer que o caso do `__init__` do
`test_host_swallows_callback_error` (171) não corria o `__init__`; agora corre. Teste: o caso "make_instance(klass,
args) runs __init__" do `test_host_call_clears_registers`.

### 176. Erros que ficam calados num script de jogo (CORRIGIDO na J44: modo estrito no gamehost, 134 fechado)
Não são bugs novos; são dois comportamentos documentados que um jogo encontra logo à primeira e que escondem erros de
escrita (o erro de propósito do shooter ficou calado nos dois casos):
- `d[k]` de uma chave que não existe dá `None` fora do modo estrito (`docs/zenpy_python_compat.md`); o Python dá
  `KeyError`. A Lua dá `nil`, como o zen. `vm.set_strict(true)` dá o comportamento do Python.
- `self.nome` de um campo que nunca foi atribuído (ou que só é atribuído num método que ainda não correu) dá `None`:
  é o bug 134, aberto porque o teste no `OP_GETFIELD_IDX`/`IDXC` custava 13% no `objects`. Também de fora (`obj.nome` de
  uma classe conhecida).
Hipóteses: os motores ligam o modo estrito por omissão; o 134 fecha só nos acessos a `self` com um campo que nenhuma
atribuição do `__init__` garante.
Decidido (Luis, J44): as duas coisas. O `gamehost` liga o `set_strict(true)` por omissão (`--lenient` desliga), como
um motor deve fazer; o pong, o shooter e as sondas dão o mesmo digest nos dois modos. O 134 está fechado em todos os
modos (custo no 134). Sonda `tests/manual/gamehost/probes/silent_errors.scene`: `KeyError`, `AttributeError`,
`AttributeError`, `5`.

### 177. Dois VMs vivos com o mesmo tipo do `zen_bind`: destruir um rebenta o outro (GRAVE: memória libertada; CORRIGIDO na J44)
O registo de classes do `zen_bind` é um estático por tipo C++ (`ClassOf<C>::klass`), não por VM: com dois VMs vivos (um
editor e um jogo), o último que faz `def_class<C>` ganha. O `wrap(vm_editor, ptr)` faz então uma instância no heap do
editor cuja classe é a do VM do jogo, e o `instance_is` compara com a classe do jogo. Enquanto os dois vivem, corre
(`thing.hp()` dá 10 nos dois). Quando o VM do jogo é destruído e o editor continua, o editor usa a classe libertada:
`exit 139`, e o valgrind mostra "Invalid read ... inside a block free'd by gc_sweep_all / VM::~VM". Está escrito como
limitação no `zen_bind.hpp` ("with several VMs alive, the most recently bound one wins"), mas é exatamente o caso de
um motor com editor e jogo, e o terceiro ponto da 44c. Reprodutor: `tests/manual/gamehost/probes/two_vms_bind.cpp`.
Correção proposta (não pequena): uma marca por tipo C++ na `ObjClass` (posta pelo `def_class`), o `instance_is` a
comparar a marca ao longo da cadeia de classes (sem depender do VM), e o `wrap` / `ClassOf` a procurar a classe do
próprio VM (uma tabela marca → classe no VM). Mexe no `zen_bind.hpp`, na `ObjClass` e no `VM`.
Corrigido: `ObjClass::cpp_type_id` (no enchimento a seguir ao `num_fields`), `ClassOf<T>::id()` de processo, o
`instance_is_type` pela cadeia de pais (o `Arg<C*>::check` sem VM), `VM::bound_class(id)` (vetor por VM, raiz do GC)
para o `wrap`; o `ClassOf<C>::klass` global desapareceu (`bind::class_of<C>(vm)`, `bind::is_a<C>(v)`). Três testes no
`test_multi_vm`; o reprodutor corre até ao fim e está limpo no valgrind. Bench `test_node_engine --bench` A/B
intercalado: dentro de ±2% exceto `find_child` +4,9%, aceite porque a linha de controlo "host só" (C++ puro) piora
+6,9% (disposição do código).

### 178. As formas fundidas de campo e aritmética contavam um `None` como 0 (média: valor errado sem erro; CORRIGIDO na J44)
`self.s * k`, `self.s - k` e `self.p = self.p + self.v * dt` compilam para `GETFIELD_MUL`, `GETFIELD_SUB` e
`FIELD_MULADD`, cujo caminho rápido usava o `is_numeric_type` (`type <= VAL_FLOAT`, que inclui `None` e `bool`) e o
`to_number`: com `s = None`, `self.s * 2` dava `0.0` e o `FIELD_MULADD` somava 0 calado; os operadores normais (o
`NUM_BINOP`) dão o `TypeError`. Também `True * 3` dava `3.0`. Agora o caminho rápido aceita só int e float
(`ZEN_INT_OR_FLOAT`); o resto vai à palavra normal, que dá o erro ou o int. Achado ao rever o 134 (o sentinela
`missing` é um `VAL_NIL` e passava o teste "numérico"). Teste `tests/212_none_in_fused_field_arithmetic.py` (igual ao
`python3`).

### 179. Um VM corrido de dentro de um nativo de outro ficava como o VM "ativo" da thread: o dicionário de quem chamou usava o `__hash__`/`__eq__` no VM errado (GRAVE: valores errados, código de um VM a correr no outro; CORRIGIDO na J44)
O código dos dicionários e conjuntos não tem VM e chama o `__hash__` / `__eq__` de uma chave que é instância pelo
`active_vm`, um `thread_local` que o `VM::execute` põe e nunca repunha. Um nativo do VM A que faz o VM B correr código
(um editor que manda recarregar um script no jogo) deixava o `active_vm` em B: ao voltar, `d[K(2)]` de um dicionário
de A corria o `__eq__` de A na fibra e nos globais de B (o `isinstance(o, K)` lia o global de B no índice do `K` de A:
"TypeError: isinstance() arg 2 must be a class" escrito por B) e dava `None` em A; `K(1) in d` dava `False`. Com B
destruído e código do host a comparar chaves fora de um `execute`, o ponteiro ficava pendurado. Achado na auditoria
do estado global da 44d. Reprodutor: `tests/manual/gamehost/probes/two_vms_nested.cpp` (caso 1). Correção: o `execute`
guarda o VM do `execute` de fora (uma profundidade `thread_local`) e repõe-no ao sair; fora de qualquer `execute` fica
o último, como antes; o `~VM` limpa o `active_vm` se for ele (`forget_active_vm`). Teste no `test_multi_vm` (falha sem
a correção).

### 180. Um VM que importa um módulo que outro VM está a importar recebia um "módulo" montado com os globais do outro (GRAVE: módulo errado, leitura de globais por índices de outro VM; CORRIGIDO na J44)
Os módulos cujo topo está a correr (`import_frames`, para responder a um import circular com o que o módulo já
definiu, como o CPython) eram um `thread_local` procurado só pelo nome. O VM A importa `m`; o topo de `m` chama um
nativo que faz o VM B correr `import m`: B encontrava o frame de A, não corria `m` e montava o módulo com o
`saved_globals`, o `post_compile_globals` e o snapshot de A lidos nos globais de B (`m.WHO` dava AttributeError; o
módulo tinha os builtins de B). Com mais globais em A do que em B, os índices passam do fim dos de B. Achado na
auditoria da 44d. Reprodutor: `two_vms_nested.cpp` (caso 2, correr de `probes/scripts`). Correção: cada frame guarda o
VM que o abriu e só esse o encontra. Teste no `test_multi_vm` (falha sem a correção).

### 181. `map_get`/`map_set` com uma chave instância, chamados pelo host fora de um `execute()`, usam o último VM que correu (limite conhecido, sem correção; ACEITE/DOCUMENTADO aqui e no código)
Da família do 179. O código dos dicionários não tem VM: para o `__hash__`/`__eq__` de uma chave que é instância usa o
`active_vm` da thread. Dentro de um `execute()` (um nativo, um callback) é o VM certo desde o 179. Fora dele, entre
corridas, fica o último VM que correu: um host com dois VMs (editor e jogo) que chame `map_get`/`map_set` sobre um
dicionário de A com uma chave instância depois de B ter corrido chama o `__hash__`/`__eq__` de A em B (o mesmo erro
do 179); depois do `~VM` do último é nulo e a procura falha. Hoje ninguém fora da libzen chama esses dois com chaves
instância (procurado no zenpy: só o `test_embedding`, com uma chave string, dentro de um nativo; no prisma3d: nenhum).
Se aparecer um chamador, a correção é uma variante que recebe o VM (o dono do dicionário) e o põe como `active_vm`
durante a procura. Comentário ao lado do `active_vm` em `vm_dispatch.cpp`.

## Round 23 — J47, código escrito como Python normal (2026-12-11)

### 182. Um método chamado pela classe perdia os argumentos com nome (`A.g(x, 1, 2, c=5)` dava `c` com o valor por omissão; CORRIGIDO na J47)
O `Cls.metodo(obj, ...)` passa pelo `invoke_chain.inl`, que deixava o mapa das palavras-chave em `vm->kwargs_`, onde
só os nativos o leem: uma função do script recebia os argumentos posicionais e ficava com os valores por omissão,
sem erro. Achado ao chamar um `@staticmethod` herdado com `roll=5` pela classe filha
(`tests/manual/natural/strategy.py`). Correção: uma função do script tem os nomes ligados ali, com o
`bind_keyword_args`, como no `OP_CALL`. Teste `tests/217_class_call_keywords.py` (falha sem a correção).

### 183. `VM::invoke` de um método nativo com argumentos dava "expected 0 args but got 1" (CORRIGIDO na J47)
O `VM::invoke(obj, "write", &s, 1)` verificava a aridade registada de um método do `ClassBuilder`, que não conta o
`self` sempre da mesma maneira (o `File.write` está registado com 1). O `call_fn_bound` e o `OP_INVOKE` não a
verificam, por isso o `f.write(s)` do script funcionava e o mesmo pedido do host não. Achado no `json.dump` novo (que
escreve no ficheiro pelo `VM::invoke`). Correção: os dois caminhos do `VM::invoke` (por slot e por nome) chamam o
nativo sem essa verificação, como o `call_fn_bound`. Teste `tests/219_json_dump_load.py` (falha sem a correção).

### 184. `inst[k] = v` nunca chamava o `__setitem__`, e `inst[k].campo = v` falhava numa classe só com `__getitem__` (CORRIGIDO na J47)
O `OP_SETINDEX` não tinha caminho para instâncias: `inst[k] = v` dava "RuntimeError: cannot index value (container
type: instance)", com ou sem `__setitem__` definido. O mesmo erro saía de `editor.root[nome].pos = p`, porque depois
de `x[k].campo = v` o compilador escreve `x[k]` de volta (para um `Vec2` guardado por valor; para um objeto é a mesma
referência). Achado no `tests/manual/natural/level_editor.py`. Correção, no caminho lento do `OP_SETINDEX` (o rápido
não muda): uma instância com `__setitem__` chama-o; sem ele, a escrita de volta logo a seguir ao `SETFIELD` do mesmo
registo não faz nada para um objeto; o resto é o `TypeError: 'X' object does not support item assignment` do
CPython (também para strings e outros tipos). Teste `tests/221_instance_setitem.py` (falha sem a correção).

## Round 24 — J48, contentores pequenos (2026-12-11)

### 185. O gamehost lia para lá do fim da tabela de funções do `math` (ERRO DE MEMÓRIA no host de teste; CORRIGIDO na J48)
O `make_math_lib` do `tests/manual/gamehost/gamehost.cpp` copia as funções do `math` para trocar o `random` e
percorria a tabela até um `name` nulo. A tabela do `builtin_math.cpp` não tem essa entrada vazia no fim: o tamanho
está no `num_functions` (o comentário do `NativeLib` em `module.h` dizia "null-terminated", e foi isso que enganou).
O valgrind não vê leituras fora de um global, por isso a J45 passou; o ASAN vê, e os seis jogos do gamehost davam
`CRASH` no `run_real_apps.sh build-asan --small` (global-buffer-overflow em `gamehost.cpp:1160`). Correção: o ciclo
vai até `num_functions`, a cópia guarda o seu próprio `num_functions`, e o comentário do `module.h` diz que as
tabelas não terminam em nulo. O resto da `libzen` já usava sempre o `num_functions`. Confirmado: gamehost ok no ASAN,
digests iguais no Release.

## Round 25 — scripts reais do animator na J48 (2026-12-12)

Encontrados por `tools/replay_scripts.py` do animator, que corre 1532 scripts reais com duas versões do zenpy e
compara o que cada um produz (J36 `bad91d1` contra J48 `4dc3b17`).

### 186. Muitos `for` seguidos esgotavam os registos (REGRESSÃO da J37; CORRIGIDO)
`animator/tarefas/J5d/tiles.py` corria na J36 e deixou de compilar: "Too many registers needed at the top level of the
file". Um `for` não numérico nunca devolvia os registos do iterador: 2 ou 3 por ciclo, e 7 com `enumerate`/`zip` desde
o `OP_ZIPNEXT` (bug 145, J37). Numa função, as locais criadas no corpo ficavam por cima deles e prendiam-nos. Agora as
locais do corpo são reservadas antes dos registos do ciclo, e estes voltam no fim. O `reserve_region_locals` também não
contava o parêntese com que o cabeçalho começa (`for x in [..]:`) e não reservava nada. Teste `tests/223`.

### 187. A variável do `for` lia um valor antigo depois do ciclo (VALOR ERRADO SILENCIOSO; CORRIGIDO)
Numa função, quando o corpo do `for i in range(..)` criava uma local, o `end_scope` parava nela e o `i` do ciclo ficava
na tabela a tapar o `i` da função: uma atribuição depois do ciclo ia para o registo errado, e o código anterior, na volta
seguinte de um ciclo de fora, lia o valor velho (`[7, 2, 2]` em vez de `[7, 50, 51]`). Igual com `for a, b` de registos
não consecutivos. No topo do ficheiro, `for i in range(3): i = i * 5` deixava `i` a 2 em vez de 10. Com `global i` numa
função, o `for i` não escrevia no global. E uma closure do corpo via uma cópia do `i`, não a variável. Agora o corpo usa a
própria variável nesses casos; os outros ciclos ficam com o código que tinham. Teste `tests/224`.
Limite que ficava: no topo do ficheiro, se uma função chamada pelo corpo mudar o global do ciclo (`global i; i = 9`), o
resto dessa volta ainda lê o valor do ciclo.
J50: fechado no topo do ficheiro quando uma `def` já compilada declara `global` com o nome do ciclo (o compilador guarda
os nomes de `global` das funções, `fn_globals_`; o ciclo usa então o próprio global, como no caso do corpo que o muda). O
bytecode dos 252 ficheiros de `tests/` e `bench/` sem o caso não mudou, e o speed gate também não (pior +0,00%). Teste
`tests/226`. Fica: um ciclo dentro de uma função que declara o nome `global` (o corpo lê o valor do ciclo; depois do ciclo
o valor é o certo), e uma função definida depois do ciclo não existe ainda quando ele corre.

### 188. `return` com mais de 8 valores dizia "Expected newline or ';'" (MENSAGEM; CORRIGIDO)
Agora diz que são no máximo 8 e que se devolve uma lista. Teste `tests/errors/return_nine_values.py`.

## Round 26 — ASAN e stress do GC sobre a arena (2026-12-12)

O ASAN não via os objetos do GC desde as páginas da J41: um uso depois do sweep lia memória da arena, válida para ele. Os
"ASAN ok" da J41 à J48 não provavam isso. A arena marca agora, só em builds ASAN, os blocos livres e a sobra de cada bloco
em uso; `test_gc_native` confirma-o, e `test_gc_native --use-after-free` tem de acabar num relatório. Os `tests/*.py` foram
corridos com `ZEN_DEBUG_STRESS_GC` e ASAN (`ZEN_GC_STRESS_EVERY` 1, 20 e 2000): nenhum relatório. O
`137_string_chains.py` não acaba em ASAN em tempo útil (um `mmap` por cada string grande).

### 189. `collect()` chamado por um script não mudava o limiar da recolha seguinte (MEMÓRIA A MAIS; CORRIGIDO)
Uma nativa corre com o GC em pausa, com o `next_gc` verdadeiro guardado em `pause_saved_next_gc`. O `gc_collect` escrevia
o limiar novo em `next_gc` e o fim da pausa repunha o antigo. Depois de largar um heap grande, ou de baixar o mínimo com
`gc_tune`, a memória voltava a crescer até ao limiar antigo: com 1 MB de mínimo chegava aos 39 MB sem uma recolha. O
limiar novo vai agora para o que está pendente, como no `set_gc_tuning`. Teste `tests/81_gc_tuning.py`, que também passa a
reconhecer o stress com `ZEN_GC_STRESS_EVERY`.
