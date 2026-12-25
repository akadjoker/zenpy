# timeit: how long a function takes. See docs/zenpy_small_modules.md.
from time import perf_counter

default_timer = perf_counter


def timeit(stmt, setup=None, timer=perf_counter, number=1000000, globals=None):
    if not callable(stmt) or (setup is not None and not callable(setup)):
        raise TypeError("zenpy times functions, not text: timeit(lambda: work(), number=1000)")
    if setup is not None:
        setup()
    start = timer()
    for i in range(number):
        stmt()
    return timer() - start


def repeat(stmt, setup=None, timer=perf_counter, repeat=5, number=1000000, globals=None):
    return [timeit(stmt, setup, timer, number) for i in range(repeat)]
