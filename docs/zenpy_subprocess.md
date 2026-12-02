# Zen Subprocess Library Reference

**Start programs, talk to them through pipes, wait for them. Linux and Windows backends, no external dependencies.**

Import with: `import subprocess`

The VM does not register this module by itself: a host that wants scripts to start programs calls
`vm.register_lib(&zen_lib_subprocess)`. Only the `zen` command line does it (not on the web build). The
prisma3d editor, the engine runners and any other host that embeds the VM do not get it unless they ask.
`-DZEN_MODULE_SUBPROCESS=OFF` leaves the module, and the two backends, out of the build.

---

## Quick Start

```python
import subprocess

r = subprocess.run(["ls", "-l"], capture_output=True)
print(r.returncode, r.stdout)

try:
    subprocess.run(["make"], check=True, timeout=60)
except subprocess.CalledProcessError as e:
    print("failed with", e.returncode)
except subprocess.TimeoutExpired:
    print("took too long")

p = subprocess.Popen(["sort"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
out, err = p.communicate("b\na\n")
print(out)                       # a\nb\n

out = subprocess.check_output(["git", "rev-parse", "HEAD"]).strip()
```

| Name | What it is |
|------|------------|
| `run(args, ...)` | Runs a program, waits, returns a `CompletedProcess`. |
| `call(args, ...)` | Runs, waits, returns the exit code. |
| `check_call(args, ...)` | Same, raises `CalledProcessError` when the code is not 0. |
| `check_output(args, ...)` | Returns what the program wrote to stdout; raises on a non-zero code. |
| `Popen(args, ...)` | Starts a program and returns at once with an object to talk to it. |
| `list2cmdline(list)` | The Windows command line for a list of arguments. |
| `PIPE`, `STDOUT`, `DEVNULL` | `-1`, `-2`, `-3`, for `stdin`, `stdout` and `stderr`. |
| `SubprocessError`, `CalledProcessError`, `TimeoutExpired` | The exceptions. `FileNotFoundError`, `PermissionError` and `OSError` are the builtin ones. |
| `CompletedProcess` | What `run` returns. |

---

## Arguments

`args` is the one argument that may be given by position; all the others are keywords. A script that gives
a second positional argument gets `TypeError`.

| Keyword | Meaning |
|---------|---------|
| `args` | A list of strings, or a string. A string is the program name on Linux (it is not split) and the whole command line on Windows. |
| `shell` | `True` runs it through `/bin/sh -c` (Linux) or `cmd /c` (Windows, `ComSpec`). A list then becomes the arguments of the shell. |
| `executable` | The program to start, apart from `args[0]`. |
| `cwd` | Working directory. |
| `env` | A dict that **replaces** the environment (`{}` is an empty one). The search for the program uses its `PATH`. |
| `stdin`, `stdout`, `stderr` | `None` (inherit), `PIPE`, `DEVNULL`, or a pipe object of another process (`stdin=p1.stdout`). `stderr=STDOUT` sends it where stdout goes. File descriptors as numbers are not accepted. |
| `text` | `True` (the default here) gives strings, `False` gives `Uint8Array`. `universal_newlines`, `encoding` and `errors` also mean text; no decoding is done: a string holds the bytes, as everywhere in Zen. |
| `bufsize`, `close_fds`, `restore_signals` | Accepted and ignored: the pipes are unbuffered, every other descriptor is closed in the child, and the signals that matter are restored. |
| `input` (`run`, `check_output`) | Sent to the child's stdin: a string or a `Uint8Array`. Not with `stdin=`. `check_output(input=None)` sends nothing and closes stdin. |
| `capture_output` (`run`) | Same as `stdout=PIPE, stderr=PIPE`. Not with either of them. |
| `timeout` (`run`, `call`, `check_call`, `check_output`) | Seconds. |
| `check` (`run`) | Raise `CalledProcessError` on a non-zero code. |

`preexec_fn`, `startupinfo`, `user`, `group`, `extra_groups`, `pipesize`, `process_group`, `umask`,
`start_new_session`, `pass_fds` and `creationflags` raise `NotImplementedError` when given a value that
asks for something. A keyword the function does not have is `TypeError`.

### Text and binary

The default is **text** (CPython's is bytes). A string comes back with `"\r\n"` and `"\r"` read as `"\n"`,
as CPython's text mode does. `text=False` gives a `Uint8Array` that holds every byte, zero bytes included.

---

## Popen objects

| Member | |
|--------|-|
| `args`, `pid`, `returncode` | `returncode` is `None` until the child has been seen to end; it is negative for a signal on Linux. |
| `stdin`, `stdout`, `stderr` | A pipe object, or `None` when that stream is not a pipe. |
| `poll()` | The code, or `None` while it runs. |
| `wait(timeout=None)` | The code. `TimeoutExpired` when the time runs out. |
| `communicate(input=None, timeout=None)` | Sends `input`, reads stdout and stderr to the end **at the same time**, waits. Returns `[stdout, stderr]`. After a `TimeoutExpired` it can be called again and goes on, with what it had read kept. |
| `terminate()`, `kill()` | `SIGTERM` / `SIGKILL` (Linux); `TerminateProcess` of the child's job (Windows). They reach what the child started when the system allows it (see below). Nothing is done to a child that has ended. |

A `Popen` that is thrown away closes its pipes and reaps its child as soon as the collector frees it. A
child still running is left alone and reaped by the next `Popen`/`run`.

### Pipe objects (`p.stdin`, `p.stdout`, `p.stderr`)

`read(n=-1)`, `readline()`, `readlines()`, `write(data)`, `flush()`, `close()`, `fileno()`, `closed`.
`write` to a child that has gone is `OSError: [Errno 32] Broken pipe`. Reading a closed pipe is
`ValueError: I/O operation on closed file.`

`for line in p.stdout:` does **not** work: the VM can only iterate lists, strings, dicts, ranges and
generators, not an object. Use `while True: line = p.stdout.readline(); if not line: break`, or
`p.stdout.readlines()` (which waits for the end).

---

## Exceptions

`SubprocessError(Exception)`; `CalledProcessError` and `TimeoutExpired` derive from it. They are the same
shape as CPython's: `returncode`, `cmd`, `output`, `stdout` (the same as `output`), `stderr`; `cmd`, `timeout`, `output`,
`stdout`, `stderr`. `str(e)` reads `Command '...' returned non-zero exit status N.`, `Command '...' died with
<Signals.SIGKILL: 9>.` and `Command '...' timed out after T seconds`.

The output a `TimeoutExpired` carries is what had arrived, in the mode of the call (CPython always gives bytes);
it is `None` when nothing had.

A program that is not there is `FileNotFoundError: [Errno 2] No such file or directory: 'name'`; a directory
that is not there is the same with the directory's name; no permission is `PermissionError`; anything else
`OSError`. The error of the `exec` comes back to the caller through a pipe of its own, so an exit code of 127
is the program's, never a failure to start. These exceptions carry the text only (no `errno`, `filename`).

Constructing `CalledProcessError`, `TimeoutExpired` or `CompletedProcess` by hand takes positional
arguments only (the VM cannot pass keywords to a native class constructor).

---

## Where it differs from CPython

* `text=True` is the default.
* `args` is the only positional argument (`run(["ls"], 0)` is `TypeError`).
* The child gets **its own process group** (except when it inherits a terminal on stdin, so that it can still
  read the terminal), and a timeout, `kill()` and `terminate()` signal the group: the grandchildren die with
  the child. CPython signals the child only. On Windows the child is put in a job object for the same reason.
* A `Popen` the collector frees closes its pipes; CPython keeps them until the child has been waited for.
* `TimeoutExpired.timeout` is the timeout that was given (CPython shows the time that was left in some paths).
* `TimeoutExpired` from `run` is raised after the child is killed and reaped, without reading the pipes again.
* No `with`, no iteration over a pipe, no `send_signal`, no `getoutput`/`getstatusoutput`, no file
  descriptors or file objects for `stdin`/`stdout`/`stderr`, no `isinstance(p, subprocess.Popen)`
  (`Popen` is a function that returns the object; its class has no name a script can reach).
* `NotADirectoryError`, `BrokenPipeError` and the other subclasses of `OSError` are not there: the error is
  an `OSError` (or `FileNotFoundError`, `PermissionError`) with CPython's text.

---

## How it works

The VM side is `builtin_subprocess.cpp`; the system side is `process.h`, implemented by `process_posix.cpp`
(Linux; the other POSIX systems have a fallback for each Linux-only call, but it has not been compiled) and
`process_win32.cpp`.

**POSIX.** Every descriptor made is `O_CLOEXEC` (`pipe2`, `F_DUPFD_CLOEXEC`, `open`). The child's three ends are
moved to descriptors of 3 or more, so wiring 0, 1 and 2 cannot overwrite one. The child is made with `vfork`
on Linux (`fork` elsewhere): until its `exec` it runs in the parent's memory, so starting a program costs the
same with 300 MB resident as with 3 (about 1 ms), where a `fork` copies the page tables (22 ms at 300 MB was
measured with the first version of this code). All signals are blocked in the parent for the call; the child
gives every signal that had a handler of the parent's its default before the mask comes back. Between `vfork`
and `exec` the child calls only `setpgid`, `sigaction`, `dup2`, `fcntl`, `chdir`, `close_range` (or
`/proc/self/fd` through `getdents64`, or a loop), `execve`/`execv`, `write` and `_exit`: the program list (one
file per entry of `PATH`, as `os.execvpe` tries them), the arguments and the environment are built before. A failed `exec` or `chdir` writes `errno` to a pipe the parent reads until it is closed (it closes
at `exec`); the first error that is not "not found" is the one reported. `communicate` serves stdin (written
without blocking, 64 KB at a time) and both outputs in one `poll`; `SIGPIPE` is blocked in the writing thread
for the length of the exchange and a pending one is taken away, so no handler or global setting changes.
`EINTR` and `EAGAIN` are retried. `wait(timeout)` waits on a `pidfd` where the system has one, with CPython's
sleeping loop otherwise. All times are from the monotonic clock. Outputs grow by doubling.

**Windows.** `CreateProcessW` with the command line as UTF-16, the quoting of `list2cmdline`, and an
environment block sorted by name without regard to case. Only the child's three standard handles are
inherited (`PROC_THREAD_ATTRIBUTE_HANDLE_LIST`; the parent's ends of the pipes are not inheritable);
`CREATE_NO_WINDOW`; the process is created suspended, put in a job object, then resumed, so that
`kill()` and a timeout end everything it started. The exit is found by waiting for the process, never by
reading an exit code of 259. `communicate` runs a thread for each pipe (a thread for the input too), as
the reference does, and waits for them with the timeout. A `.bat` or `.cmd` started without `shell=True` is
refused when an argument holds `"`, `%`, `^`, `&`, `|`, `<`, `>` or a line break: `cmd.exe` would read
them again as commands.

**The collector.** The functions run with the collector paused, so the strings they hand to the system stay
where they are while they wait. The objects keep only C data: no VM value is held by a thread. The streams are
reference counted, so the `Popen`, the pipe objects and the communicate state can be freed in any order.

### Where each part comes from

| Part | Source |
|------|--------|
| Names, arguments, results, error texts, `run`, `call`, `check_*` | CPython 3.12 `Lib/subprocess.py`: `run` 506, `call` 381, `check_call` 398, `check_output` 417, `CompletedProcess` 470, the exceptions 126 and 163 |
| `communicate`, `wait`, timeouts, partial output | `subprocess.py`: `communicate` 1165, `_check_timeout` 1247, `wait` 1259, POSIX `_communicate` 2062, `_wait` 2021, `_internal_poll` 1973, `_handle_exitstatus` 1961 |
| Ending of an abandoned child | `subprocess.py`: `__del__` 1120 (a child still running is reaped later) |
| `exec` error through a pipe, program search | `subprocess.py`: POSIX `_execute_child` 1791 (error pipe 1851), `os.py`: `_execvpe` 593 and `get_exec_path` 625 |
| Quoting on Windows | `subprocess.py`: `list2cmdline` 576 |
| Windows handles, shell, wait, threads | `subprocess.py`: `_get_handles` 1335, `_filter_handle_list` 1423, `_execute_child` 1436 (shell 1509), `_wait` 1580, `_communicate` 1603, `terminate` 1667 |
| Own process group, kill of the tree | zen_plataform `src/process_posix.c`: `setsid` 174, `kill(-pid)` 284, `group_has_members` 66 (`setpgid` here instead of `setsid`, to keep the terminal) |
| Job object, suspended start, exit by waiting | zen_plataform `src/process_win32.c`: suspended 198, job 222, `refresh` 162, `TerminateJobObject` 350 |
| Pipes with `dup2`, `fork` | Godot `drivers/unix/os_unix.cpp`: `execute_with_pipe` 675 |
| Pipes with inheritance, parent end not inheritable, handle list, `CREATE_NO_WINDOW` | Godot `platform/windows/os_windows.cpp`: `execute_with_pipe` 1284 (1323-1332, 1357, 1367), `execute` 1412 |
| `.bat`/`.cmd` argument refusal | Written from the task text; there is no source for it on the disk |
| `vfork`, signal blocking around it, `close_range`, `pidfd`, `getdents64` fallback | Linux system calls (`man 2 vfork`, `close_range`, `pidfd_open`), no reference code |

---

## Cases to run on Windows

This backend was compiled with `x86_64-w64-mingw32-g++` (no warnings in it) and **has not been run**: there
is no Windows machine where it was written. Each case below is a script to run with `zen` and, where it is
Python, with `python` too; the output should be the same.

```
zen.exe case.py        (and:  python case.py)
```

| # | Case | What to look for |
|---|------|------------------|
| 1 | `subprocess.run(["cmd", "/c", "exit 3"]).returncode` | `3`. Also `0`, `1`, `255`, and `exit 259` (a code of 259 is a code, not "still running"). |
| 2 | `run(["cmd","/c","echo","hi"], capture_output=True, text=True).stdout` | `hi\n` |
| 3 | `run(["no_such_program"])` | `FileNotFoundError: [WinError 2] The system cannot find the file specified` |
| 4 | `run(["cmd","/c","cd"], cwd="C:\\Windows").stdout` | `C:\Windows` |
| 5 | `run(["cmd","/c","cd"], cwd="C:\\no\\such\\dir")` | an `OSError`/`NotADirectoryError`-like failure: `[WinError 267]` or `[WinError 3]` |
| 6 | arguments `["a b", "c\"d", "e\\", "", "é ü", "100%", "a&b"]` given to a program that prints its `argv` (for instance `python -c "import sys;print(sys.argv[1:])" ...`) | the same list comes back. `list2cmdline` of the same list matches CPython's. |
| 7 | 10 MB written to stdout and 10 MB to stderr by `cmd /c "type big & type big 1>&2"` with `capture_output=True` | no hang, both lengths right |
| 8 | `run(["findstr","x"], input="x"*50000000, capture_output=True, text=True)` | no hang, 50 MB back |
| 9 | `run(["cmd","/c","exit 0"], input="x"*10000000)` (a child that never reads) | returns, no error |
| 10 | `run(["ping","-n","30","127.0.0.1"], timeout=1)` | `TimeoutExpired` in about 1 s, no `ping.exe` left in the task manager |
| 11 | `run(["cmd","/c","start /b ping -n 60 127.0.0.1 & ping -n 60 127.0.0.1"], timeout=1)` | `TimeoutExpired`, and **both** `ping.exe` are gone (the job object) |
| 12 | 1000 `run(["cmd","/c","exit 0"])` in a loop | the handle count of the process (Process Explorer, or `GetProcessHandleCount`) does not grow |
| 13 | 50 `Popen(["cmd","/c","ping -n 2 127.0.0.1 >nul"], stdout=PIPE)` started together, then `communicate()` on each | all return 0 |
| 14 | a `Popen` dropped and `collect()` called | no handle left behind, no `cmd.exe` stuck |
| 15 | `run(["cmd","/c","set"], env={})`, and with `env={"ZED":"çã","A":"1"}` | only the given variables (plus the few `cmd` adds), accents right |
| 16 | `run("echo a | find \"a\"", shell=True, capture_output=True, text=True)` | `a\n` |
| 17 | `run(["cmd","/c","echo o & echo e 1>&2"], stdout=PIPE, stderr=STDOUT)` | both in stdout |
| 18 | `Popen(["cmd","/c","for /l %i in (1,1,3) do @(echo line%i & ping -n 2 127.0.0.1 >nul)"], stdout=PIPE, text=True)` and `readline()` | the first line arrives before the program ends |
| 19 | stdin, stdout and stderr all inherited from a console, and from a redirected file (`zen case.py > out.txt`) | the child writes to the same place the script's `print` does |
| 20 | `run(["x.bat","a&b"])` with an existing `x.bat`; the same with `shell=True` | `ValueError` for the first, runs for the second |
| 21 | a program that exits with `-1` (`4294967295`) | `returncode` is `4294967295` |
| 22 | `Popen(["cmd"], stdin=PIPE, stdout=PIPE, text=True)`, `p.stdin.write("echo hi\r\nexit\r\n")`, `p.stdin.close()`, `p.stdout.read()` | contains `hi` |
| 23 | `p1 = Popen(["cmd","/c","echo b& echo a"], stdout=PIPE); p2 = Popen(["sort"], stdin=p1.stdout, stdout=PIPE, text=True)` | `a`, `b` |
