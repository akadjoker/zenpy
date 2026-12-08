# J37 log

Branch `j37-estabilidade` from `origin/main` (bad91d1; J36 merged at 7d5a261).
Baseline before any change: release `./run_tests.sh` 260/260. Speed numbers of bad91d1 are in `build_release/speed_gate/`.
Every build and run: `systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 nice -n 19 ...`, `-j4`.

## Section 0

- 145 DONE: eef4b80 (`OP_ZIPNEXT`) cherry-picked as it was. `tools/speed_gate.sh main`: worst +0.11% (game_frame),
  every other program within ±0.04%. Release and `--bytecode` 262/262. tests/176, tests/177.
- 151 DONE. Proof that the fast store path never reaches a method name:
  - the three fast stores write only a name that is already a field of the receiver's class: `OP_SETFIELD_IDX` writes
    the slot the compiler gave `self.x` (a field of the compiled class, so of the receiver's class or a parent of it:
    a subclass repeats the parent's slots first); `OP_SETFIELD_IDXC` writes only when `k->field_names[idx] == name`;
    the by-name `OP_SETFIELD` writes only when its loop finds `name` in `klass->field_names`. Every other store goes to
    `instance_set_attr`, the only place that adds a field to a class at run time.
  - so it is enough that no class has a field named like one of its methods (own or inherited). Fields enter a class
    at: `OP_CLASSFIELD`/`_R` (compiler layout), `__class_open__` (unknown parent: copies the parent's slots, class
    variables), `instance_set_attr` (run time), `ClassBuilder::field` (host), the `.zbc` class reader. Methods enter at
    the class body's `OP_SETFIELD` on the unsealed class, `ClassBuilder::method`, the `.zbc` reader; after
    `OP_CLASSSEAL` a script class takes no method (`class '%s' is closed`).
  - checks: the compiler (sees the store and the method, a class variable and a method, a `def` over an inherited
    field); `OP_CLASSSEAL` (`class_field_hiding_method`, once per class: the parent from another file); the `.zbc`
    reader (same function); `instance_set_attr` before it adds a field. Native properties are left out (zen_bind's
    documented order: script field, property, method; test_node_engine `Wide.fov`).
  - `ClassBuilder::field` + a method of the same name is the host's own layout; left to section 1 (embedding).
- Found on the way (each a wrong value): `cb = self.handler` in a base whose `handler` only a subclass declares read
  `None` (the compiler made it a field slot; a call `self.label()` did too). Now a name that only a subclass of the
  file has as a method goes by name, and a call never registers a field. With the base in another file the compiler
  could not see it: there the class is refused when it is made (seal check), never a silent `None`.
- The compiler copied a live VM parent's field list unbounded into a 256-entry table and emitted `OP_CLASSFIELD` from a
  possibly null name: now only its compile-time slots (`< first_dynamic_field`), more than 256 -> open layout, nulls
  skipped. Also takes that class's methods into account (`class_has_method`).
- Fake engine: the 25 scenes that failed after the change set engine "properties" with `setattr` on nodes whose script
  class has a method of that name (`drive`, `name`, `get_node` from a phantom). `_e_set` skips them (J36 deleted them
  after the fact). 50/50 scenes and 8/8 own games equal to CPython again.
- Found, not fixed yet (section 1): `A.set(b)` with `b` of an unrelated class writes `A`'s slot into `b`
  (`b.b` becomes 1, CPython 0).
- Release and `--bytecode` 266/266. Speed gate: worst +0.11% (same as with 145 alone).
- hypot DONE: any number of arguments (Python 3.8). While there: every `math` function took a string, None or a list
  as 0 and the fixed-arity ones read stale registers for missing arguments (bugs 162). One inline conversion that also
  says "not a number" (`math_num`); the error text is out of line. First version cost +5..+10 instructions per call
  (game_frame +0.57%), the merged one is cheaper than main: atan2 -15, hypot -6, sqrt -6, degrees +1 per call.
- `None.sort(key=f)` DONE (bugs 163): `bind_method_keywords` now says AttributeError when the receiver's type has no
  such method; checked None, int, float, bool, str, list, dict, set, instance, class, function, range, tuple. Mutants
  `--seed 900000 --count 1000`: 0 found.
- 150 DONE: the module's name is stored in its `slots` map under the key -1 (no name can be that key); a native
  module uses the global that holds it. 147 DONE: `Cls.method` read as a value is a bound method of a generated
  `(*args) -> Cls.method(*args)`, like `builtin_method_value`. Found with it (bugs 164): `A.set(b)` with `b` of an
  unrelated class wrote A's slots into `b`; now TypeError when self is an instance of another class.
- Speed gate after all of section 0: every program at or below main (worst -0.08%). Release and `--bytecode` 270/270,
  fakeengine 50/50 (300 frames) and 8/8 own games (2000 frames).

## Section 1: tests/crazy

- `tests/crazy/run.py`: each case is `NAME.py` + `# expect: A|B` (default `out`: `NAME.out`, CPython's stdout plus
  `raises X`, recorded with `--record`; written by hand where CPython cannot run the case or zen is documented to
  differ, with a comment in the case). A crash, a hang or a sanitizer report always fails. `--zbc` dumps and runs the
  `.zbc`; the ASAN binary is found by its symbols (no address-space limit there, its own allocation cap).
- First batch, recursion and the compiler (88 cases). Found:
  - crash: 180 nested lambdas (a CompilerState is 41.5 KB of C stack; `def` is capped by indentation at 64, lambdas
    were not). Now 64 nested functions, "Functions nested too deeply."
  - crash/wrong: a loop body over ~16000 statements: the backward jump did not fit 16 bits and wrapped (ASAN
    use-after-free; 70000 statements ran with a wrong sum). The emitter now checks every 16-bit offset it writes
    (`Emitter::sbx`), "Function too large near line N: a jump does not fit its encoding".
  - crash: 17 nested loops wrote past `loops[16]` in the compiler (UBSan index 103). "Loops nested too deeply."
  - wrong: `match` with more than 128 cases, more than 32 `|` alternatives or 64 failure jumps dropped the jump: the
    case after ran too (`f(135)` -> `[135, 'default']`). Now compile errors.
  - crash: `json.loads("[" * 100000)` (and `{"a":` nesting). `json.loads`/`dumps` stop at 1000 levels with
    RecursionError (dumps stopped at 64 with ValueError).
  - wrong: `repr` of a list nested past 256 printed `[...]` as if it were a cycle; deep `==` past 512 said False; a
    tuple key nested past 32 was not found by an equal tuple (a set held two equal tuples). Now RecursionError past
    1000 (repr, ==, key equality); hashing still stops at 32, equal keys hash the same.
  - wrong: `1e400` written out (400 digits) was 1e+126 (cut at 127 chars); `9223372036854775808` was 2**63-1,
    `0xffffffffffffffff` was -1 and `-9223372036854775808` was -2**63+1. Literals past 64 bits are a compile error;
    -2**63 folds exactly (only as the direct operand of a unary minus).
  - crash: generators resumed inside generators past ~3000 (release) or ~300 (ASAN): C stack. Past kMaxFiberDepth (64)
    nested resumes, each resume asks `c_stack_low()` (`stack_bounds.cpp`: pthread_getattr_np / pthread_get_stackaddr_np
    / VirtualQuery, a quarter of the stack or 512 KB kept) and raises RecursionError. First put in `VM::execute()`:
    speed gate +3..+20% on every program (the check changed the code of the whole dispatch loop; out of line, +1.7% on
    vec_math_class: 10M operator calls). At the resume sites the gate is flat.
- Re-entrancy: a `__hash__`/`__eq__` that raises inside `in`, `d[k]`, `d[k] = v`, `del d[k]`, `set.add`, `list.index`
  and friends could not be caught when nothing earlier in the `try` body had saved the instruction pointer (the
  handler was looked up from a stale ip). `SAVE_IP` before those operations (map and set paths, `OP_CONTAINS`, the
  builtin-receiver `OP_INVOKE` chain). And a `__hash__` failing inside a native (`dict(pairs)`) left `key_error_`
  set: the next dict operation ended the program with exit code 0 and nothing printed. Cleared when an exception is
  caught and on `clear_error`, and `ZEN_KEY_CHECK` only exits when an error is set.
- int64 family (46 cases). Found:
  - wrong: `int("9"*40)` was 2**63-1, `int("-9223372036854775808")` -2**63+1, `int("--5")` 5, `int("12\0")` 12,
    `float("1.5abc")` 1.5, json `1` + 70 zeros 1e62 (cut at 63 chars), json `12345678901234567890` a float. Shared
    digit parser (`parse_digits_u64`); past 64 bits OverflowError (json: ValueError).
  - wrong: `(-3) ** 40` was -6289078614652622815 (the overflow check missed negative results); hang: `1 ** 10**10`
    (a loop of `exp` multiplications). By squaring with `__builtin_mul_overflow`, past 64 bits a float as documented.
    Same in `pow()`, which also gave `pow(2, 0, 1)` 1, mishandled a negative modulus and read strings as 0.
  - wrong: `(-2**63) // -1` and `divmod` wrapped; `abs(-2**63)` too. OverflowError.
  - wrong: `1 // 0.1` was 10.0 (CPython 9.0), `inf // 2` inf (nan), `-2 // inf` -0.0 (-1.0). CPython's float divmod
    (`float_floordiv`), out of line.
  - wrong: `round(1e300, 2)` was 1e+62 (64-byte buffer), `round(nan)` -2**63, `round(2**53 + 1, 2)` lost the last
    digit, `round("a")` 0.
  - wrong: `len(range(0, 2**63 - 1, 2))` negative, `range(10)[100]` 100 and `range(10)[-1]` -1 (no bounds check);
    hang/abort: iterating a range near 2**63 wrapped (list(range(M - 2, M)) asked for all memory); `len(range(...))`
    built the whole list. One unsigned length (`range_count`, `range_item`); IndexError, OverflowError past 2**63-1.
    `x in range(...)` was a TypeError: now arithmetic, as CPython.
  - wrong: `"abcd" * 2**62` was "" (the size wrapped to 0); `[1, 2] * 2**62` grew until killed; `"ab".repeat(2**32+1)`
    cut n to 32 bits and wrote past its buffer. MemoryError (also the other "too large" errors, which said
    RuntimeError).
  - `1 >> 64` raised; now 0 (or -1), as Python. `1 << 64` OverflowError, negative counts ValueError.
  - struct: `999999999999i` overflowed an int (UB), `0i` counted 1, `unpack` took a longer buffer. Fixed.
  - `math.floor(inf)` said ValueError: OverflowError now (nan stays ValueError).

- Speed gate after the first batch: +3..+20% everywhere. Bisected (perf instructions, 3 programs): the stack check in
  `execute()` (above), then 1 instruction per loop iteration from one `SAVE_IP()` at the top of `invoke_chain.inl`
  (before every builtin method call): moved into the list, dict and set branches, where a user `__eq__`/`__hash__` can
  run. call_base 292M -> 287M (main 287M), forrange_empty 702M -> 582M (main 582M).
- Second batch: re-entrancy (22), generators (14), exceptions (16), strings (24), files (9). Found:
  - crash: `"%300d" % 5`, `"%-300s" % s` (snprintf into `tmp[128]`, then memcpy of the full length: ASAN
    stack-buffer-overflow); hang: `"%2000000000d"` (`int` capacity doubling wrapped negative). The printf form now uses
    a heap buffer when the output is longer, a 64-bit capacity, ValueError past INT_MAX ("width too big"), MemoryError
    when it does not fit or snprintf fails (`"%.2000000000f"` gave `""`: glibc returned 0 under the address limit).
  - crash: `list.remove(x)` with an `__eq__` that clears the list: `array_find` kept the old length (reads past the
    end), then memmove with a negative size. The length is read on each step; list `==` and dict `==` too (dict `==`
    kept `MapNode*` across a user `__eq__`; now indices, and a dict that changes size compares False).
  - crash under an address limit: 20000 live generators (each reserved 2000 frames, 112 KB): a generator now gets no
    more frames than its stack has slots. Any failed allocation (arena chunk, big malloc, realloc) wrote through a null
    pointer: now `[zen runtime error] MemoryError: out of memory (N bytes)` and exit 1. `str.replace` builds its result
    in place (it needed twice the result size).
  - wrong: `x in xs`, `xs.count(x)`, `xs.index(x)`, `xs == [...]` never called a user `__eq__` when one side was not an
    instance (`2 in [A(2)]` False). `mixed_instance_equal` on the paths where the tags already differ.
  - wrong: a generator that raised raised the same exception again on the next `next()`/`for` (the second `for` ended
    the program). Marked done.
  - wrong: `"%s %" % (1,)` was `'1 '`, `"%z" % 1` copied `%z`, `"%" % ()` was `'%'`: ValueError as CPython. Missing
    arguments say TypeError (was RuntimeError). File errors: closed file ValueError, `write(5)` TypeError, a directory
    OSError (all were RuntimeError).
  - left as documented differences: deleting dict keys during a `for` (allowed), a list changed during sort where the
    change cancels out (no error, sorted result right), recursion inside a generator (256-register stack, RecursionError
    near 60 levels).
- crazy under ASAN (runner: 768 MB address limit per process in release, ASAN `hard_rss_limit_mb=800` and 512 MB
  per allocation, both read as MemoryError; 4 jobs stay under the 4 GB scope):
  - crash (stack overflow) in 15 cases: script code called from a native (`__eq__`, `__repr__`, `__hash__`, `__len__`,
    `__iter__`, an operator, a sort key) nests `execute()` on the C stack; kMaxFrames (2000) is 6 MB of C stack in
    release (fits Linux's 8 MB, not a 1 MB Windows thread) and ~54 MB under ASAN. `invoke_operator`, `invoke` (both),
    `call_fn_bound` compare `frame_count >= kMaxFiberDepth` where they compared with the frame table's size, and only
    then ask the table and `c_stack_low()` (out of line): RecursionError. `call_closure_from_cpp` and `make_instance`
    ask at entry. vec_math_class +0.22% (first try, a separate check at entry: +0.59%).
  - heap-use-after-free: a key's `__eq__` that grows the set or dict being searched (`set_add` kept its `SetNode*`; all
    seven chain walks did). `node_has_key`: when the comparison can run user code (two objects), the node array, bucket
    array and count are compared before and after; changed -> RuntimeError ("dictionary changed size during a key
    comparison"), the walk stops. CPython restarts the lookup instead (documented).

## 2026-12-07 evening: 1 MB stack, generated families, .zbc garbage
- Speed gate after the ASAN batch: tables.py +4.39%, strings.py +1.78%. `node_has_key` took the int key path through
  the out-of-line object compare; the int/int compare is now inline first and the user-`__eq__` path (two objects) is
  out of line, returning -1 when the table changed. tables +0.35%, strings -0.3%.
- `tests/crazy/run.py --stack 1024` (the Windows main thread): comp_def_nest_300 and comp_lambda_1000 crashed. Each
  nested `def`/`lambda`/`class` keeps a CompilerState (~41 KB) on the C stack, so 64 levels is 2.6 MB.
  `function_nesting_too_deep()` now also stops when `c_stack_low()` (past 8 levels), and `def`/`class` ask it too
  (only `lambda` did). 220/220 at 1 MB.
- Generated families (`tests/crazy/gen/gen_cases.py` -> `tests/crazy/generated/`, not in git, ~70 MB; run with
  `run.py --dir generated`): sizes 255/256/257, 32767..32769, 65535..65537 for locals, parameters, call arguments, list
  and dict literals, float and string constants, globals, fields, match cases, `if` and loop bodies (jump distances);
  nesting 255/256/257/1000/5000 for parentheses, lists, calls, unary minus, `+` chains, and 100 for if/for/def; sizes
  2**31 +-1 and 2**32 for `[0]*n`, `'a'*n`, center/ljust/rjust/zfill, range, slices, insert, index; every integer
  operator over 22 int64 edges (0, +-1, 2**31, 2**32, 2**62, INT64_MAX-1 ..), unary and builtins. Expected: CPython's
  value, or the documented zen behaviour (+ - * wrap, ** past 64 bits is a float, // and << past 64 bits OverflowError).
  Found:
  - crash: `'ab'.center(2**31 - 1)` (and ljust, rjust, zfill): unchecked malloc of 2 GB under the address limit.
    Written in place into the new string; every other unchecked malloc in the string and list methods goes through
    `checked()`.
  - wrong: `1 << 63`, `3 << 62`, `INT64_MAX << 1` wrapped silently (`1 << 63` gave INT64_MIN): OverflowError now when
    bits go past the sign, as `//` and `divmod` already do.
  - wrong: `float(2**63 - 2) == 2**63 - 2` was True (the int went through a double); also `<`, `<=`, sort and
    `values_compare`. `compare_numbers()`: an int against a float is exact, as CPython; float/float and int/int paths
    unchanged.
- `.zbc` garbage (`tests/crazy/zbc/flip.py`): two programs dumped, then every byte xor 0xff and xor 0x01, every
  truncation, every 4-byte field set to 0, 0xffffffff, 0x80000000: 45114 files, 612 aborts, all
  `ct::HeapAlloc: sem memoria`: a string length or a count read from the file sized an allocation before anything
  checked it against the file. `BytecodeReader::fits(count, bytes_each)` before every count (strings, selectors,
  globals, code/lines/constants/upvalues, defaults, parameter names, handlers, record fields, enum entries, class
  fields, field defaults, methods, vtable); negative default/field-default counts refused; `read_value` stops on
  `c_stack_low()` (constants nest through functions). New libFuzzer target `tests/fuzz/fuzz_zbc.cpp` (loader only),
  corpora from `tools/fuzz/seed_corpora.sh` (595 sources, 567 .zbc): 5 min, 190 k inputs, no crash.
- The exact int/float compare first cost tables.py +2.1%: any call in `values_equal` (even out of line, only on the
  mixed path) made `map_get`'s chain loop spill. Now inline without a call: compare as doubles, and only when equal
  check the float holds the int. tables +0.35%; speed gate worst +0.64%.
- The hand cases over 200 KB (13, 12.5 MB) are no longer in git: `tests/crazy/gen/write_*.py` (the scripts that wrote
  the hand families) write them into `generated/` too; 4 whose `.out` CPython cannot produce (its parser stops first)
  keep a hand-written `.out` in `tests/crazy/gen/out/`. tests/crazy is 1.5 MB.
- Check before the first section-1 commit: release and `--bytecode` 270/270; crazy (221) in release, `.zbc`, ASAN,
  1 MB stack and GC stress all 0 failed; generated 194 (then 207) 0 failed; ASAN suite 269/270, the one failure is
  test_embedding's new host-misuse test, which goes in the next commit with its fix.

## Embedding misuse (test_embedding: test_host_misuse)
- Cases: a handle used after unref (and twice released, negative, huge), a native that raises and returns a value,
  call_fn of an int, call_global of a missing name or with too few arguments, invoke on None, compiling bad source
  from inside a native, a native destructor that calls into the VM during a collection. Nested `run` was already
  covered (Test 11).
- crash (ASAN heap-use-after-free): the destructor case. A native destructor runs inside the sweep; calling script
  there ran the VM on a half-swept heap. `GC::in_destructor` is raised around the destructor call;
  call_fn/call_global (call_fn_bound), call_closure_from_cpp, invoke (both), run (both) and resume_fiber refuse while
  it is set: "[zen] RuntimeError: a native destructor called into the VM; ignored" on stderr, nil returned, nothing
  in the VM touched. One predicted-false branch per host call: speed gate worst +0.64% (unchanged).
- The other cases already gave nil or the exception (the raised error wins over the returned value).
- Release and ASAN suites 270/270 (test_embedding 337/337).

## .zbc: checksum
- With the loader bounded, flip.py still had 730 failures out of 45162: the damaged file loaded and its garbage
  instructions crashed at run time (rc -11, one `realloc(): invalid pointer`). Bytecode minor 25: the last 4 bytes are
  the CRC-32 of the rest (`bytecode_crc32`, written by BytecodeWriter as it goes). From minor 25 the loader checks it
  before reading anything ("damaged bytecode file (checksum mismatch)"); older files load as before. A CRC-32 catches
  any change of up to 32 consecutive bits, so every single flipped byte, every cut and every 4-byte field.
  flip.py: 45162 variants, 0 failed. A crafted file with a valid checksum is still trusted (no verifier of the
  instructions): documented.
- fuzz_zbc rewrites its input's last 4 bytes with the CRC before loading, so mutations reach the parser.
- `--bytecode` suite 270/270, crazy `--zbc` 208/208, test_embedding 337/337.

## Section 2: the collector
Frame tables: `tools/fakeengine/run.py --session times --jobs 1`, own games city/roguelike/fighting/strategy (20000
frames) and prisma-tank, prisma-shoter, prisma-strike (3000 frames), build_release, nothing else of ours running;
the 1-minute load average is printed before and after each half (the machine had another user compiling at times).

### Table 0: before any change (b4beb74), load 0.84 before own games, 1.45 after; 0.98 before prisma, 2.42 after
| run | median ms | p99 ms | worst ms | >16.7 ms | GC frames (median ms, most in one frame) |
|---|---|---|---|---|---|
| city | 0.012 | 14.706 | 29.099 | 68 | 1898 (8.528, 14) |
| fighting | 0.132 | 2.507 | 2.852 | 0 | 573 (2.349, 1) |
| roguelike | 0.087 | 1.894 | 4.365 | 0 | 1006 (1.671, 3) |
| strategy | 1.672 | 11.395 | 15.371 | 0 | 509 (11.343, 1) |
| prisma-shoter/arena | 0.884 | 5.797 | 7.726 | 0 | 69 (5.681, 1) |
| prisma-strike/m1 | 0.567 | 0.797 | 20.188 | 4 | 4 (23.240, 1) |
| prisma-tank/batalha | 1.519 | 8.113 | 12.020 | 0 | 144 (8.264, 1) |

Where a collection goes (city, perf instructions, the GC's static functions made noinline for the count):
marking (`gc_blacken`) 19.9% of the whole run, sweep 3.9%, intern-table rebuild 1.7%. City collects 1082 times in
3000 frames; the frames with 2..14 collections are the JSON save every 500 frames.

### Step 1: mark only the used vtable slots
Every class marked `vtable_size` slots (one per selector the VM knows, a few hundred) at every collection. Write
sites of a vtable, all now through `class_vtable_set`/`class_vtable_inherit`/`class_vtable_grow` (memory.cpp), which
keep `ObjClass::vtable_used`, the slots the collector marks:
- `OP_SETFIELD` on a class (a method added to a class: vm_execute.inl), the parent copy in `OP_INHERIT`
  (vm_execute.inl), `bind_iterator_selector` (vm.cpp), `ClassBuilder::method` (both overloads) and
  `ClassBuilder::end` (parent copy) (vm.cpp), `read_class` in the .zbc loader (bytecode.cpp).
- The stress build (`ZEN_DEBUG_STRESS_GC`) checks after marking, at every collection, that every object in every
  slot of every live class is marked, and aborts with the class name otherwise (`gc_check_vtables`).
- City: 9.34 G -> 8.72 G instructions (-6.6% of the whole run).

## libFuzzer, 1 hour each (build-fuzz, ASAN+UBSan, GC stress), seeds from tools/fuzz/seed_corpora.sh
- fuzz_zbc: 1868112 inputs in 3601 s, no crash (loader with the count checks; the CRC is fixed up by the harness).
- fuzz_embedding: 433813 inputs in 3601 s, no crash.
- fuzz_zen: stopped twice on its own seeds before any mutation: `str_many_concat_loop` (100000 steps, minutes with a
  collection per allocation) and the process RSS reaching 2 GB over many large-allocation seeds (ASAN quarantine;
  alone the seed it blamed takes 120 MB). Seeds over 5 s or 1 GB alone go to `corpora/slow` (seed_corpora.sh), ASAN
  quarantine 64 MB. Then found:
  - UB (UBSan): `hash_value` of a float converted it to int64 before checking the range: `hash(inf)`,
    `{1e300: 1}`. The range is checked first, and it is now exactly [-2**63, 2**63): floats between 9.2e18 and 2**63
    that equal an int hashed differently from it (a dict key not found). tests/crazy/nan_inf_hash.
  - a timeout that is not a bug: the input holds NUL bytes, the harness passes a C string, and what is left is
    `for x in xs: xs.append(x)` with the counter's `+= 1` cut off (endless in CPython too).
  - restarted in fork mode with -ignore_timeouts/-ignore_ooms for its hour.

## gate.sh 20000 10000, GATE_START=20261207 (the two commands without gate.sh's 900 s / 600 s caps, --jobs 3)
`gate: seeds 20000 | found 1 | genbad 1 | mutants 10000 | cpython raised 6215 | found 12 | extra_arg_class 1 | missing_arg_zen-silent 11 | 1544s`
- 11 x missing_arg zen-silent: `type()` and `repr()` with no argument returned a value (they read the register the
  argument would have been in). The family generator now calls every builtin with 0 and 5 arguments
  (tests/crazy/gen, `arity_*`): `all() any() callable() hash() repr() type()` gave a value, `bin() hex() oct()
  enumerate()` a RuntimeError, `min() max()` a ValueError. All TypeError now, with CPython's text.
  `id` and `vars` do not exist in Zen (NameError, as documented).
- extra_arg_class: `5[1:2]` gave "RuntimeError: slice not supported on this type"; now TypeError "'int' object is not
  subscriptable", as `5[0]` already did.
- genbad 20262478: the generator wrote a call CPython rejects (generator defect, not Zen).
- All 12 programs now match CPython (strict). Note: outside strict mode `d[missing]` is None, so an error in the
  `except KeyError` handler never happens: not a bug (checked).

## fuzz_zen, the hour (fork mode, after the hash fix)
1515546 inputs in 3675 s: 0 crashes, 0 OOM, 3 timeouts. All three are endless loops the mutation made, in CPython
too: `i = i + 1` turned into `i = i + 0`; `c44 += 1` into `c4 =4+ 1`; a `while i < 5` whose increment was cut off.
No hang in Zen (checked on the release binary, the text up to the first NUL as the harness sees it).

## Table 1: step 1 (vtable: only the used slots are marked), zen: cec81da +local args: 
```
zen: cec81da +local args: 
load before own games: 0.93 2.39 2.81
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.011  p99   13.806  worst   28.533 ms  over 16.7 ms    31  stutters  1921 | GC frames 1904, GC median 7.772 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.134  p99    2.458  worst    2.797 ms  over 16.7 ms     0  stutters   562 | GC frames 567, GC median 2.258 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.086  p99    1.783  worst    3.260 ms  over 16.7 ms     0  stutters  1152 | GC frames 993, GC median 1.517 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.700  p99   11.202  worst   13.631 ms  over 16.7 ms     0  stutters   496 | GC frames 500, GC median 11.114 ms
load after own games: 2.10 2.15 2.56
load before prisma: 0.85 1.69 2.34
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.881  p99    5.732  worst    6.516 ms  over 16.7 ms     0  stutters    68 | GC frames 68, GC median 5.601 ms
    _fire          median    0.824  p99    5.811  worst    6.290 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.852 ms
    _fling         median    0.818  p99    5.791  worst    6.294 ms  over 16.7 ms     0  stutters    52 | GC frames 52, GC median 5.836 ms
    _hits          median    0.824  p99    5.826  worst    6.287 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.835 ms
    _kills         median    0.823  p99    5.882  worst    6.285 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.778 ms
    _perf          median    0.815  p99    5.455  worst    5.898 ms  over 16.7 ms     0  stutters    56 | GC frames 56, GC median 5.411 ms
    _pose          median    0.823  p99    5.799  worst    6.502 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.831 ms
    socom_test     median    0.028  p99    0.044  worst    4.710 ms  over 16.7 ms     0  stutters     2 | GC frames 2, GC median 4.575 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.563  p99    0.794  worst   19.627 ms  over 16.7 ms     4  stutters     4 | GC frames 4, GC median 19.565 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.510  p99    7.841  worst    8.221 ms  over 16.7 ms     0  stutters   142 | GC frames 143, GC median 7.317 ms
    _stress        median    1.505  p99    7.842  worst    8.209 ms  over 16.7 ms     0  stutters   142 | GC frames 142, GC median 7.365 ms
load after prisma: 1.25 1.47 2.10
```
Against Table 0: city frames over 16.7 ms 68 -> 31, GC median 8.53 -> 7.77 ms, p99 14.7 -> 13.8; batalha worst
12.0 -> 8.2 ms, GC median 8.26 -> 7.32; strike m1 GC frame 23.2 -> 19.6 ms; the rest 2-6 % lower. In: it moves the
table. Instructions: city 9.34 G -> 8.70 G. Speed gate worst +0.62 %.
The first version (the class-method store moved to an out-of-line helper) cost +4.9 % on call_m_dyn and foreach
in the gate: pure codegen of execute_plain, the same code inline costs nothing. The inline blocks stay, only their
stores call class_vtable_set / the inheritance loop.
Checks: stress suite 270/270 with gc_check_vtables after each collection (aborts with the class name), crazy under
GC stress 209/209 + generated 299/299, test_embedding ASAN 337/337.
crazy/run.py: ASAN quarantine 64 MB (fields_32768 under the stress binary peaked at 1.5 GB of quarantine, 180 MB
without it: no leak).

## Table 2: step 2 (string table: dead strings leave it in the sweep, no rebuild per collection), zen: 6a1d12a +local args: 
```
zen: 6a1d12a +local args: 
load before own games: 0.94 2.20 2.04
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.011  p99   13.160  worst   27.450 ms  over 16.7 ms    19  stutters  1922 | GC frames 1904, GC median 7.385 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.134  p99    2.401  worst    3.170 ms  over 16.7 ms     0  stutters   562 | GC frames 567, GC median 2.181 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.086  p99    1.709  worst    2.998 ms  over 16.7 ms     0  stutters  1149 | GC frames 993, GC median 1.435 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.695  p99   11.177  worst   13.478 ms  over 16.7 ms     0  stutters   496 | GC frames 500, GC median 10.999 ms
load after own games: 2.23 1.96 1.94
load before prisma: 0.96 1.45 1.73
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.883  p99    5.671  worst    6.514 ms  over 16.7 ms     0  stutters    68 | GC frames 68, GC median 5.478 ms
    _fire          median    0.832  p99    5.741  worst    6.225 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.720 ms
    _fling         median    0.824  p99    5.677  worst    6.143 ms  over 16.7 ms     0  stutters    52 | GC frames 52, GC median 5.675 ms
    _hits          median    0.836  p99    5.684  worst    6.186 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.705 ms
    _kills         median    0.829  p99    5.710  worst    6.205 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.733 ms
    _perf          median    0.822  p99    5.337  worst    5.759 ms  over 16.7 ms     0  stutters    56 | GC frames 56, GC median 5.354 ms
    _pose          median    0.828  p99    5.623  worst    6.341 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.656 ms
    socom_test     median    0.028  p99    0.047  worst    4.399 ms  over 16.7 ms     0  stutters     2 | GC frames 2, GC median 4.464 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.572  p99    0.803  worst   19.459 ms  over 16.7 ms     4  stutters     4 | GC frames 4, GC median 19.067 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.503  p99    7.727  worst    8.238 ms  over 16.7 ms     0  stutters   142 | GC frames 143, GC median 7.286 ms
    _stress        median    1.512  p99    7.782  worst    8.150 ms  over 16.7 ms     0  stutters   142 | GC frames 142, GC median 7.251 ms
load after prisma: 1.43 1.51 1.70
```
Against Table 1: city frames over 16.7 ms 31 -> 19, GC median 7.77 -> 7.39 ms, p99 13.8 -> 13.2; roguelike GC median
1.52 -> 1.44; prisma 1-3 % lower. In. Instructions: city 8.70 G -> 8.54 G. Speed gate worst +0.65 %.
The table was rebuilt from scratch at every collection (all live strings rehashed); now gc_sweep removes each dead
interned string with backward-shift deletion (no tombstones). During the sweep the table still holds dead strings
not yet visited: find_interned skips a white string while a native destructor runs (the only code that runs then).
Test: tests/crazy/strtable_churn (strings dying and coming back across collections, lookups after removals).
Checks: suites release/bytecode/stress 270/270, test_embedding ASAN 337/337, crazy release/stress/ASAN 210/210,
generated under stress 299/299.

## Step 3: the threshold policy (now max(2 x live, 4 MB)), tables with run.py --gc-factor / --gc-floor, zen: 0f59e72 +local
### f15: --gc-factor 1.5
```
zen: 0f59e72 +local args: --gc-factor 1.5
load before own games: 0.87 1.36 1.64
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.011  p99   14.538  worst   28.340 ms  over 16.7 ms    39  stutters  1948 | GC frames 1950, GC median 8.266 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.125  p99    1.456  worst    1.676 ms  over 16.7 ms     0  stutters  1124 | GC frames 1130, GC median 1.279 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.083  p99    1.085  worst    3.658 ms  over 16.7 ms     0  stutters  1922 | GC frames 1867, GC median 0.883 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.688  p99    6.975  worst   11.659 ms  over 16.7 ms     0  stutters   966 | GC frames 996, GC median 6.522 ms
load after own games: 1.02 1.18 1.49
load before prisma: 0.79 1.12 1.47
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.890  p99    5.031  worst    5.388 ms  over 16.7 ms     0  stutters   136 | GC frames 137, GC median 4.847 ms
    socom_test     median    0.028  p99    0.046  worst    4.331 ms  over 16.7 ms     0  stutters     3 | GC frames 4, GC median 3.234 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.572  p99    0.816  worst   18.201 ms  over 16.7 ms     1  stutters     7 | GC frames 8, GC median 10.735 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.530  p99    7.308  worst    7.710 ms  over 16.7 ms     0  stutters   284 | GC frames 284, GC median 6.576 ms
load after prisma: 1.05 1.10 1.38
```
### f3: --gc-factor 3
```
zen: 0f59e72 +local args: --gc-factor 3
load before own games: 0.81 1.04 1.36
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.012  p99   12.317  worst   23.212 ms  over 16.7 ms    15  stutters  1915 | GC frames 1761, GC median 7.756 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.135  p99    3.322  worst    4.163 ms  over 16.7 ms     0  stutters   281 | GC frames 283, GC median 3.473 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.090  p99    2.488  worst    3.203 ms  over 16.7 ms     0  stutters   749 | GC frames 506, GC median 2.286 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.671  p99   11.900  worst   22.015 ms  over 16.7 ms   111  stutters   248 | GC frames 248, GC median 15.955 ms
load after own games: 1.14 1.11 1.26
load before prisma: 0.89 1.06 1.24
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.886  p99    6.380  worst    8.158 ms  over 16.7 ms     0  stutters    34 | GC frames 34, GC median 6.711 ms
    socom_test     median    0.028  p99    0.048  worst    4.388 ms  over 16.7 ms     0  stutters     1 | GC frames 1, GC median 4.329 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.583  p99    0.807  worst   35.309 ms  over 16.7 ms     2  stutters     2 | GC frames 2, GC median 35.619 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.504  p99    8.294  worst    9.343 ms  over 16.7 ms     0  stutters    71 | GC frames 71, GC median 8.094 ms
load after prisma: 1.11 1.08 1.18
```
### fl8: --gc-floor 8
```
zen: 0f59e72 +local args: --gc-floor 8
load before own games: 0.86 1.02 1.16
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.011  p99   13.202  worst   26.349 ms  over 16.7 ms    20  stutters  1926 | GC frames 1895, GC median 7.554 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.133  p99    2.402  worst    2.694 ms  over 16.7 ms     0  stutters   562 | GC frames 564, GC median 2.202 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.086  p99    1.701  worst    3.021 ms  over 16.7 ms     0  stutters  1162 | GC frames 990, GC median 1.450 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.692  p99   11.169  worst   13.215 ms  over 16.7 ms     0  stutters   496 | GC frames 499, GC median 11.067 ms
load after own games: 1.20 1.13 1.17
load before prisma: 0.94 1.08 1.15
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.891  p99    5.623  worst    6.344 ms  over 16.7 ms     0  stutters    68 | GC frames 67, GC median 5.475 ms
    socom_test     median    0.028  p99    0.046  worst    4.391 ms  over 16.7 ms     0  stutters     2 | GC frames 2, GC median 4.371 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.572  p99    0.816  worst   19.348 ms  over 16.7 ms     4  stutters     4 | GC frames 4, GC median 19.152 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.512  p99    7.731  worst    8.157 ms  over 16.7 ms     0  stutters   142 | GC frames 143, GC median 7.361 ms
load after prisma: 1.07 1.09 1.14
```
### fl16: --gc-floor 16
```
zen: 0f59e72 +local args: --gc-floor 16
load before own games: 0.83 1.04 1.12
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.012  p99   11.932  worst   24.904 ms  over 16.7 ms    14  stutters  1912 | GC frames 1711, GC median 7.860 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.133  p99    3.610  worst    4.829 ms  over 16.7 ms     0  stutters   226 | GC frames 224, GC median 4.021 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.090  p99    2.625  worst    3.563 ms  over 16.7 ms     0  stutters   691 | GC frames 416, GC median 2.548 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.667  p99   11.804  worst   22.136 ms  over 16.7 ms   111  stutters   240 | GC frames 242, GC median 16.342 ms
load after own games: 1.18 1.09 1.10
load before prisma: 0.92 1.03 1.08
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.885  p99    5.558  worst    6.335 ms  over 16.7 ms     0  stutters    68 | GC frames 67, GC median 5.438 ms
    socom_test     median    0.028  p99    0.045  worst    4.319 ms  over 16.7 ms     0  stutters     2 | GC frames 2, GC median 4.406 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.573  p99    0.811  worst   19.518 ms  over 16.7 ms     4  stutters     4 | GC frames 4, GC median 19.122 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.523  p99    7.762  worst    8.254 ms  over 16.7 ms     0  stutters   142 | GC frames 143, GC median 7.294 ms
load after prisma: 1.09 1.04 1.07
```
| setting | city >16.7 | strategy >16.7 / worst | strike m1 worst | city peak RSS |
|---|---|---|---|---|
| factor 2, floor 4 MB (Table 2) | 19 | 0 / 13.5 ms | 19.5 ms | 17.1 MB |
| factor 1.5 | 39 | 0 / 11.7 ms | 18.2 ms | 14.3 MB |
| factor 3 | 15 | 111 / 22.0 ms | 35.3 ms | 22.4 MB |
| floor 8 MB | 20 | 0 / 13.2 ms | 19.3 ms | 17.2 MB |
| floor 16 MB | 14 | 111 / 22.1 ms | 19.5 ms | 25.3 MB |
A pause is marking the live heap plus sweeping everything allocated since the last one. A smaller factor runs more
collections inside city's JSON-save frames (up to 14 in one frame): 39 frames over budget. A larger factor or floor
makes each sweep longer: strategy goes from 0 to 111 frames over 16.7 ms and strike to 35 ms. Floor 8 MB is the same as
4 MB within noise. Decision: keep max(2 x live, 4 MB); no code change. (run.py gains --gc-factor for this.)

## City against its Lua twin (run_twins.py --frames 20000 --games city, machine idle, load next to each run)
| tree | zen | lua | zen/lua |
|---|---|---|---|
| main bad91d1 (J37 start) | 8.83 / 8.88 s | 6.70 / 6.73 s | 1.32 / 1.32 |
| b4beb74 (before section 2) | 7.46 / 7.44 / 7.42 s | 6.76 / 6.80 / 6.72 s | 1.10 / 1.09 / 1.10 |
| a1325e2 (section 2 steps 1-3) | 7.37 / 7.39 / 7.38 s | 6.72 / 6.91 / 6.88 s | 1.10 / 1.07 / 1.07 |
Loads 0.87-0.97. J36 gave 2.13x; main does not reproduce it today (1.32x). Sections 0/1 took 16 % off the twin (the
int fast path of node_has_key and the out-of-line object compare in dict lookups); the collector steps take ~1 %
(the twin has no engine and a small heap). The new number: 1.07-1.10x.

## Step 4: where the bytes that trigger collections go (city, main_main_0.py, temporary counters, not committed)
Per allocation site (return address of zen_alloc / zen_alloc_now / zen_realloc, addr2line), after steps 1-3:
| site | bytes | calls | each |
|---|---|---|---|
| new_fiber: frames of a generator (256 x 56 B) | 2850 MB | 198764 | 14.3 KB |
| new_fiber: stack of a generator (256 values) | 814 MB | 198764 | 4.1 KB |
| array_push_slow (first push: 0 -> 8 slots) | 589 MB | 4358755 | 135 B |
| new_array | 173 MB | 4336912 | 40 B |
| new_fiber: the fiber object | 24 MB | 198764 | 120 B |
| everything else | < 20 MB | | |
Total 4463 MB in 1060 collections. The ~190-byte tuple is there (40 + 128 for the first growth to 8 slots: 17 % of
the bytes), but 83 % are generator expressions: each one is a fiber with a 256-slot stack and 256 frames, 18.5 KB,
freed only by the next collection, so every ~220 generator expressions cost a collection.
The frames cannot be fewer: the call opcodes check kMaxFrames, not the fiber's capacity, and a generator relies on
"no more frames than stack slots" (a no-argument recursion inside a generator reaches 253 levels; it is the stack
that stops it). Instead a finished generator gives its stack and frames back at once: VM::execute, when the fiber it
ran is DONE and marked OBJ_FLAG_RELEASE_DONE (set only on generators), closes its upvalues and frees both. Nothing
reads a finished generator's stack (every resume path checks DONE first). new_fiber now also zeroes obj.flags (the
arena does not zero blocks).
Result: collections 1060 -> 196, city instructions 8.54 G -> 7.48 G. Test: tests/crazy/gen_release_done (closures
made in a generator read its locals after it ended, nonlocal through a finished generator, finally, a generator
that raised, 300000 generator expressions).
The tuple: not changed. With the generators gone it is the next 17 %; one allocation per small list would touch every
place that reallocates arr->data.

## Table 4: step 4 (a finished generator frees its stack and frames), zen: a1325e2 +local args: 
```
zen: a1325e2 +local args: 
load before own games: 0.92 1.67 1.76
city                 scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.011  p99    9.689  worst   24.538 ms  over 16.7 ms    15  stutters  1917 | GC frames 1392, GC median 7.744 ms
fighting             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.133  p99    2.393  worst    2.704 ms  over 16.7 ms     0  stutters   562 | GC frames 567, GC median 2.166 ms
roguelike            scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    0.088  p99    2.294  worst    2.825 ms  over 16.7 ms     0  stutters   752 | GC frames 435, GC median 2.137 ms
strategy             scripts  1 (classes run  0/ 1)  runs  1  script errors   0  ok
    main           median    1.694  p99   11.151  worst   12.928 ms  over 16.7 ms     0  stutters   494 | GC frames 494, GC median 11.085 ms
load after own games: 1.06 1.27 1.55
load before prisma: 0.82 1.21 1.52
prisma-shoter        scripts 20 (classes run  0/20)  runs  8  script errors   0  ok
    arena          median    0.893  p99    5.676  worst    6.535 ms  over 16.7 ms     0  stutters    68 | GC frames 68, GC median 5.449 ms
    _fire          median    0.836  p99    5.728  worst    6.218 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.680 ms
    _fling         median    0.821  p99    5.676  worst    6.222 ms  over 16.7 ms     0  stutters    52 | GC frames 52, GC median 5.749 ms
    _hits          median    0.833  p99    5.712  worst    6.165 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.684 ms
    _kills         median    0.831  p99    5.683  worst    6.202 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.701 ms
    _perf          median    0.823  p99    5.320  worst    5.754 ms  over 16.7 ms     0  stutters    56 | GC frames 56, GC median 5.318 ms
    _pose          median    0.833  p99    5.664  worst    6.343 ms  over 16.7 ms     0  stutters    52 | GC frames 53, GC median 5.734 ms
    socom_test     median    0.028  p99    0.046  worst    4.425 ms  over 16.7 ms     0  stutters     2 | GC frames 2, GC median 4.421 ms
prisma-strike        scripts 19 (classes run  0/18)  runs  1  script errors   0  ok
    m1_poder_aereo_ilha median    0.574  p99    0.811  worst   19.461 ms  over 16.7 ms     4  stutters     4 | GC frames 4, GC median 19.516 ms
prisma-tank          scripts  7 (classes run  0/ 6)  runs  2  script errors   0  ok
    batalha        median    1.515  p99    7.759  worst    8.214 ms  over 16.7 ms     0  stutters   142 | GC frames 143, GC median 7.287 ms
    _stress        median    1.523  p99    7.753  worst    8.210 ms  over 16.7 ms     0  stutters   142 | GC frames 142, GC median 7.268 ms
load after prisma: 1.04 1.12 1.41
```
Against Table 2: city p99 13.16 -> 9.69 ms, frames over 16.7 ms 19 -> 15, worst 27.5 -> 24.5, frames with a
collection 1904 -> 1392. roguelike: collections 993 -> 435, each longer (GC median 1.44 -> 2.14 ms, p99 1.71 -> 2.29 ms;
total GC time 1.43 s -> 0.93 s). The rest unchanged. In.
Checks: release/bytecode/stress/ASAN suites 270/270; crazy release, .zbc, ASAN, 1 MB stack, GC stress 211/211;
generated 299/299 in release and under GC stress; speed gate worst +0.65 %.

## The frames still over 16.7 ms (after step 4)
- city, 15 frames: exactly the save frames (every 500 from frame 4000). Each runs 2-3 collections of ~7 ms (the live
  heap is ~8 MB) because the save builds to_dict x3, json.dumps x3, json.loads and a whole new city while the old one
  is still live: about twice the live heap in one frame. Frames without a collection average 0.1 ms.
- prisma-strike m1, 4 frames: one collection of a 173 MB heap, 19 ms.
Both need marking that is faster per live MB or a collector that splits the work (incremental, out of this task).
The threshold cannot help: Table 3 (a larger factor or floor makes each pause longer).

## Resume note (context)
Done and pushed through ef8f346: sections 0, 1, 2 steps 1-4. Left: the final gates (script $T/final.sh -> final.txt:
gate.sh default and 700000, corpora, diff_cpython, fakeengine 50 scenes / zbc / own / on the stress binary,
long sessions 1M frames, speed gate vs ee87e0e) and report.md (Portuguese; section 2 table started).
