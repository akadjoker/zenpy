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
