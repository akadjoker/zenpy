# traceback: print_exc, format_exc, print_exception, format_exception, format_exception_only, extract_tb, format_list,
# format_tb, print_tb. A traceback is the list e.__traceback__ gives: file, line and function of each frame, the inner one
# first. No ^^^^ under the source line.

import sys


class FrameSummary:
    def __init__(self, filename, lineno, name, line):
        self.filename = filename
        self.lineno = lineno
        self.name = name
        self.line = line

    def __repr__(self):
        return f"<FrameSummary file {self.filename}, line {self.lineno} in {self.name}>"


def _of(exc):
    # the one being handled: without the frames under the function that caught it
    kind, value, trace = sys.exc_info()
    return trace if value is exc else exc.__traceback__


def extract_tb(tb, limit=None):
    frames, texts = [], {}
    if not isinstance(tb, list):
        return frames
    for i in range(len(tb) - 3, -1, -3):
        name, number, function = tb[i], tb[i + 1], tb[i + 2]
        if name not in texts:
            try:
                with open(name) as f:
                    texts[name] = f.read().split("\n")
            except (OSError, TypeError):
                texts[name] = []
        lines = texts[name]
        line = lines[number - 1].strip() if 0 < number <= len(lines) else ""
        function = "<module>" if function in (None, "<script>") else function[function.rfind(".") + 1:]
        frames.append(FrameSummary(name, number, function, line))
    if limit is None:
        return frames
    return frames[:limit] if limit >= 0 else frames[limit:]


def format_list(extracted):
    out = []
    for f in extracted:
        text = f'  File "{f.filename}", line {f.lineno}, in {f.name}\n'
        if f.line:
            text += f"    {f.line}\n"
        out.append(text)
    return out


def format_tb(tb, limit=None):
    return format_list(extract_tb(tb, limit))


def print_tb(tb, limit=None, file=None):
    _write(format_tb(tb, limit), file)


def format_exception_only(exc, value=None):
    if value is not None:
        exc = value
    name, text = type(exc).__name__, str(exc)
    return [f"{name}: {text}\n" if text else f"{name}\n"]


def format_exception(exc, value=None, tb=None, limit=None, chain=True):
    if value is not None:
        exc = value
    if exc is None:
        return ["NoneType: None\n"]
    out = []
    cause = exc.__cause__ if chain else None
    if cause is not None:
        out = format_exception(cause, limit=limit)
        out.append("\nThe above exception was the direct cause of the following exception:\n\n")
    frames = format_tb(_of(exc) if tb is None else tb, limit)
    if frames:
        out.append("Traceback (most recent call last):\n")
        out += frames
    return out + format_exception_only(exc)


def print_exception(exc, value=None, tb=None, limit=None, file=None, chain=True):
    _write(format_exception(exc, value, tb, limit, chain), file)


def format_exc(limit=None, chain=True):
    return "".join(format_exception(sys.exc_info()[1], limit=limit, chain=chain))


def print_exc(limit=None, file=None, chain=True):
    _write([format_exc(limit, chain)], file)


def _write(parts, file):
    (sys.stderr if file is None else file).write("".join(parts))
