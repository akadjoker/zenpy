# Zen `threading` Library Reference

zenpy runs one thread. This module is for code that takes locks so that it *could* run in several: `Lock`, `RLock`, `Semaphore`,
`BoundedSemaphore`, `Event`, `local`, `current_thread`, `main_thread`, `get_ident`, `active_count`.

What would wait forever (a held `Lock` taken again, an `Event` nobody sets) is a `RuntimeError`. `Thread(...)` is a
`NotImplementedError`: use a function, a generator, or another program with `subprocess.Popen`.
