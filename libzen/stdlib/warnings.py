# warnings: warn() writes one line to stderr, once for each text. See docs/zenpy_small_modules.md.
import sys

_action = "default"
_seen = set()
_records = []       # the lists of the catch_warnings(record=True) in progress


class WarningMessage:
    def __init__(self, message, category):
        self.message = message
        self.category = category


def warn(message, category=None, stacklevel=1, source=None):
    if isinstance(message, Warning):
        category = type(message)
    else:
        category = category or UserWarning
        message = category(message)
    if _action == "error":
        raise message
    if _action == "ignore":
        return
    if _records:
        _records[-1].append(WarningMessage(message, category))
        return
    text = category.__name__ + ": " + str(message)
    if _action == "always" or text not in _seen:
        _seen.add(text)
        sys.stderr.write(text + "\n")


def simplefilter(action, category=None, lineno=0, append=False):
    # one action for every warning: the category does not count
    global _action
    if action not in ("default", "error", "ignore", "always", "module", "once", "all"):
        raise ValueError("invalid action: " + repr(action))
    _action = "always" if action == "all" else action


def filterwarnings(action, message="", category=None, module="", lineno=0, append=False):
    if not message and not module:
        simplefilter(action)


def resetwarnings():
    simplefilter("default")


class catch_warnings:
    def __init__(self, record=False, module=None, action=None, category=None):
        self._record = record
        self._new = action

    def __enter__(self):
        self._old = _action
        if self._new is not None:
            simplefilter(self._new)
        if self._record:
            _records.append([])
            return _records[-1]

    def __exit__(self, kind, value, trace):
        simplefilter(self._old)
        if self._record:
            _records.pop()
