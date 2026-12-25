# gc: collect, enable, disable, isenabled. collect() answers 0: nothing counts the objects.

_on = True


def collect(generation=2):
    return __collect__()


def enable():
    global _on
    if not _on:
        _on = True
        gc_resume()


def disable():
    global _on
    if _on:
        _on = False
        gc_pause()


def isenabled():
    return _on
