# Running scripts you do not trust

A host that loads plugins written by other people (or by models) needs four things from the VM: a
script that loops forever must not hold the host, a script must not eat all the memory, it must only
read the files the host meant, and two VMs must not disturb each other.

```cpp
zen::VM vm;
vm.open_lib_globals(&zen::zen_lib_base);
vm.register_lib(&zen::zen_lib_math);
vm.register_lib(&zen::zen_lib_random);

vm.add_search_path("/game/plugins");     // the only place `import name` looks
vm.set_import_sandbox(true);
vm.set_plugins_enabled(false);           // no dlopen of <name>.so for an unknown module

vm.set_memory_limit(64 * 1024 * 1024);
vm.set_instruction_budget(50'000'000);   // or: vm.enable_stop_requests();
```

## Instruction budget and stop request

- `set_instruction_budget(n)`: after `n` instructions (counted across runs and calls from this call on) the
  script ends with `RuntimeError: instruction budget exceeded`. `0` lifts the limit.
  `instruction_budget_left()` tells what remains.
- `enable_stop_requests()` then `request_stop()` from **any thread**: the script ends with
  `RuntimeError: execution stopped by the host` within a few thousand instructions. `request_stop()`
  returns `false` if stop requests were not enabled.
- `time.sleep(s)` does not hold the host either: it sleeps in slices of 10 ms and looks at the stop request
  between them, so a script asleep for minutes ends within about 10 ms of `request_stop()` (the interpreter
  only looks every few thousand instructions, and a sleep runs none). The instruction budget does not count a
  sleep. Other natives that wait (`net`, `http`, `subprocess`) do not look at the request: a host that runs
  untrusted scripts does not register them.
- Both end the run for good: the script cannot catch them, not even with `except:` or `finally:`.
  `vm.clear_error()` before the next run.
- An error is only silent when it reaches an `except`: if a native the script called calls back into the script,
  the callee fails with a `try` above the native, and the host clears the error with `vm.clear_error()` instead of
  returning -1, `clear_error()` writes it as uncaught (header and traceback, through `print_err`) before dropping it.
- How it costs nothing when unused: the interpreter loop exists twice (`vm_execute.inl` is included
  for `execute_plain` and for `execute_metered`). A VM that never asked uses the plain one, which
  has no counter and no check in it; the metered one does one decrement per instruction and looks at the
  budget and the stop flag every 4096. The choice is made when the loop is entered, not per instruction.

## Memory limit

`set_memory_limit(bytes)`: the collector runs when the heap reaches the limit; if what survives it is still over,
the script ends with `MemoryError: memory limit exceeded` (an error, not an `abort`) that nothing can catch.
`"x" * n` and `[0] * n` check the size before they allocate (`check_alloc(bytes)`, which a native function that
allocates a lot at once can call too). The limit counts the VM's own heap, not what natives allocate with `malloc`.

## Imports

`set_import_sandbox(true)`: `import name` finds a `.py` file only in the directories given to
`add_search_path`, not in the working directory and not next to the importing script. A name with `..`, an
absolute path, a drive or a backslash is refused. Symbolic links inside a directory are not followed
specially: a host that cares keeps links out of its plugin folders. `set_plugins_enabled(false)` turns off
`try_load_plugin`, the fallback that opens `<name>.so` with `dlopen`.

The native modules a script can import are the ones the host registered with `register_lib`; the
`io`, `os`, `net` and `http` modules do real file and network access, so a sandbox does not register them.

## What the script can name

`vm.set_sandbox(true)`, called after the libraries are opened, takes `open`, `input`, `gc_pause`, `gc_resume`,
`gc_tune` and `collect` out of the globals, and the compiler refuses them, `eval` and the internal `__name__`
helpers (`__format__`, `__kwupdate__`, `__import_star__`, `__exc_match__`) when they appear in a script: a compile
error, `This name is not available in a sandbox.` (`__name__` stays). So a script has only what the host registered.
Off by default.

With it on, the silent mistakes of the next section become errors as well (it turns `set_strict` on).

## Strict mode: errors instead of silent mistakes, without taking any name away

A host that registers `io`, `os`, `path` or `open` (the animator does, for the scripts it runs) cannot use
`set_sandbox(true)`, because that removes `open`. `vm.set_strict(true)` is the part of the sandbox that only
turns silent mistakes into errors and removes no name. Call it before the script is compiled (it applies to
the scripts compiled after the call; a global slot that an earlier compile created stays as it was):

```cpp
vm.open_lib_globals(&zen::zen_lib_base);
vm.set_strict(true);          // open, io, os are still there
```

| Script | Default | With `set_strict(true)` (or `set_sandbox(true)`) |
|--------|---------|---------------------------------------------------|
| `print(naoexiste)` | `None` | `NameError: name 'naoexiste' is not defined` |
| `d['b']` for a missing key | `None` | `KeyError: 'b'` (`d.get('b')` still gives `None`) |
| `a, b = [1, 2, 3]` | `ValueError: too many values to unpack` always (since the `OP_UNPACK` change; it never needed a switch) | the same |
| `1 + 'a'`, `'a' + 1`, `s + 1` | the string `1a` | `TypeError: unsupported operand type(s) for +: 'int' and 'str'` / `can only concatenate str (not "int") to str` |
| `obj + 'a'` (an instance without `__add__`) | the text of `obj` joined with `a` | `TypeError: unsupported operand type(s) for +` |
| `dir(x)` | works for modules, classes and instances | the same; a name that is not defined in the script is the `NameError` above |

`1 + 'a'` stays the concatenation outside strict mode on purpose: scripts that were written for it
(`"n=" + 5`) still run. `f"..."` and `str(x) + 'a'` are not affected. `vm.strict()` tells the state; it is
true when either `set_strict` or `set_sandbox` is on. `for a, b in ...` is not checked yet.

## Two VMs, two threads

Each VM owns its heap, its string table, its globals, its exception state and the generator behind `random`.
The process-wide state that remained was removed: the arena's lookup table is built once under a lock,
the `net` socket table is per thread, and `math.random()` has a generator per thread instead of libc's `rand()`.
A VM itself is not thread-safe: use one VM from one thread at a time (`request_stop()` is the one call
meant for another thread).

## Errors

An error names the file, the line and the function of every frame, and says what was expected:

```
[zen runtime error] TypeError: f() missing 1 required positional argument: 'b'
  File "plugin.py", line 9, in on_update
  File "plugin.py", line 14, in <module>
```

Compile errors add the line of source and a caret.
