# timeit: how long a function, or a text, takes. See docs/zenpy_small_modules.md.
import re
from time import perf_counter

default_timer = perf_counter
default_number = 1000000
default_repeat = 5


def _from_main(found):
    # eval sees the names of the program: only the new ones have to be made
    names = [n.split(" as ") for n in found.group(2).strip("()").replace("\n", " ").split(",") if " as " in n]
    return found.group(1) + ("; ".join([f"{n[1].strip()} = {n[0].strip()}" for n in names]) or "pass")


def _text(code, call, margin):
    if callable(code):
        return margin + call
    if not isinstance(code, str):
        raise ValueError("stmt is neither a string nor callable")
    code = re.sub(r"(?m)^([ \t]*)from __main__ import (\([^)]*\)|.*)$", _from_main, code)
    return margin + code.replace("\n", "\n" + margin)


class Timer:
    def __init__(self, stmt="pass", setup="pass", timer=perf_counter, globals=None):
        self.timer = timer
        self._given = (stmt, setup, globals)
        self._run = None
        if callable(stmt) and (setup == "pass" or callable(setup)):
            return
        body = _text(setup, "_setup()", "    ") + "\n    _start = _timer()\n    for _i in _times:\n" + _text(
            stmt, "_stmt()", "        ") + "\n    return _timer() - _start\n"
        words = set(re.findall(r"[A-Za-z_]\w*", body))
        given = "".join([f"    {name} = _names[{name!r}]\n" for name in globals or {} if name in words])
        eval("def _timeit_run(_times, _timer, _stmt, _setup, _names):\n" + given + body)
        self._run = eval("_timeit_run")

    def timeit(self, number=default_number):
        stmt, setup, names = self._given
        if self._run is not None:
            return self._run(range(number), self.timer, stmt, setup, names)
        if setup != "pass":
            setup()
        timer = self.timer
        start = timer()
        for i in range(number):
            stmt()
        return timer() - start

    def repeat(self, repeat=default_repeat, number=default_number):
        return [self.timeit(number) for i in range(repeat)]

    def autorange(self, callback=None):
        scale = 1
        while True:
            for step in (1, 2, 5):
                took = self.timeit(scale * step)
                if callback:
                    callback(scale * step, took)
                if took >= 0.2:
                    return scale * step, took
            scale *= 10


def timeit(stmt="pass", setup="pass", timer=perf_counter, number=default_number, globals=None):
    return Timer(stmt, setup, timer, globals).timeit(number)


def repeat(stmt="pass", setup="pass", timer=perf_counter, repeat=default_repeat, number=default_number, globals=None):
    return Timer(stmt, setup, timer, globals).repeat(repeat, number)
