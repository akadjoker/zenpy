# logging: levels, a logger tree, stream and file handlers, % style formats. See docs/zenpy_logging.md.

import time

try:
    import sys
except ImportError:
    sys = None          # a host that did not register sys: the default stream is print()

CRITICAL = 50
FATAL = 50
ERROR = 40
WARNING = 30
WARN = 30
INFO = 20
DEBUG = 10
NOTSET = 0

BASIC_FORMAT = "%(levelname)s:%(name)s:%(message)s"

_level_names = {50: "CRITICAL", 40: "ERROR", 30: "WARNING", 20: "INFO", 10: "DEBUG", 0: "NOTSET"}
_name_levels = {"CRITICAL": 50, "FATAL": 50, "ERROR": 40, "WARN": 30, "WARNING": 30, "INFO": 20,
                "DEBUG": 10, "NOTSET": 0}
_disabled_level = 0

_FIELDS = ["name", "levelno", "levelname", "msg", "args", "created", "msecs", "message", "asctime",
           "exc_info", "exc_text", "stack_info"]
_NOT_THERE = ["pathname", "filename", "module", "lineno", "funcName", "relativeCreated", "thread",
              "threadName", "process", "processName", "taskName"]


def getLevelName(level):
    if level in _level_names:
        return _level_names[level]
    if level in _name_levels:
        return _name_levels[level]
    return "Level " + str(level)


def addLevelName(level, levelName):
    _level_names[level] = levelName
    _name_levels[levelName] = level


def _check_level(level):
    if isinstance(level, int):
        return level
    if isinstance(level, str):
        if level not in _name_levels:
            raise ValueError("Unknown level: " + repr(level))
        return _name_levels[level]
    raise TypeError("Level not an integer or a valid string: " + repr(level))


class LogRecord:
    def __init__(self, name, level, msg, args, exc_info):
        self.name = name
        self.levelno = level
        self.levelname = getLevelName(level)
        self.msg = msg
        # one dict as the only argument is for "%(key)s"
        if len(args) == 1 and isinstance(args[0], dict) and args[0]:
            args = args[0]
        self.args = args
        now = time.time()
        self.created = now
        self.msecs = float(int((now - int(now)) * 1000))
        self.exc_info = exc_info
        self.exc_text = None
        self.stack_info = None

    def getMessage(self):
        msg = str(self.msg)
        if self.args:
            msg = msg % self.args
        return msg

    def __repr__(self):
        return "<LogRecord: " + self.name + ", " + str(self.levelno) + ', "' + str(self.msg) + '">'


# the names between "%(" and ")"
def _field_names(fmt):
    names = []
    i = fmt.find("%")
    while i >= 0:
        if fmt[i:i + 2] == "%%":
            i = fmt.find("%", i + 2)
            continue
        if fmt[i:i + 2] == "%(":
            end = fmt.find(")", i)
            if end > 0:
                names.append(fmt[i + 2:end])
        i = fmt.find("%", i + 1)
    return names


class Formatter:
    converter = time.localtime
    default_time_format = "%Y-%m-%d %H:%M:%S"
    default_msec_format = "%s,%03d"

    def __init__(self, fmt=None, datefmt=None, style="%", validate=True, defaults=None):
        if style != "%":
            if style == "{" or style == "$":
                raise ValueError("zen's logging has only the '%' style")
            raise ValueError("Style must be one of: %,{,$")
        if fmt is None:
            fmt = "%(message)s"
        names = _field_names(fmt)
        if validate and not names:
            raise ValueError("Invalid format '" + fmt + "' for '%' style")
        for name in names:
            if name in _NOT_THERE:
                raise ValueError("zen's logging does not have %(" + name + ")s: a script cannot"
                                 " see its file, line, function, thread or process")
        self._fmt = fmt
        self._names = names
        self.datefmt = datefmt
        self._defaults = defaults

    def usesTime(self):
        return "asctime" in self._names

    def formatTime(self, rec, datefmt=None):
        moment = self.converter(rec.created)
        if datefmt:
            return time.strftime(datefmt, moment)
        out = time.strftime(self.default_time_format, moment)
        if self.default_msec_format:
            out = self.default_msec_format % (out, rec.msecs)
        return out

    def formatException(self, exc_info):
        text = str(exc_info)
        if text == "":
            return type(exc_info).__name__
        return type(exc_info).__name__ + ": " + text

    def formatMessage(self, rec):
        values = {}
        if self._defaults:
            values.update(self._defaults)
        for name in self._names:
            if hasattr(rec, name):
                values[name] = getattr(rec, name)
            elif name not in values:
                raise ValueError("Formatting field not found in record: " + repr(name))
        return self._fmt % values

    def format(self, rec):
        rec.message = rec.getMessage()
        if self.usesTime():
            rec.asctime = self.formatTime(rec, self.datefmt)
        out = self.formatMessage(rec)
        if rec.exc_info is not None:
            if not rec.exc_text:
                rec.exc_text = self.formatException(rec.exc_info)
            if not out.endswith("\n"):
                out += "\n"
            out += rec.exc_text
        return out


_default_formatter = Formatter()


class Handler:
    def __init__(self, level=NOTSET):
        self.level = _check_level(level)
        self.formatter = None

    def setLevel(self, level):
        self.level = _check_level(level)

    def setFormatter(self, fmt):
        self.formatter = fmt

    def format(self, rec):
        if self.formatter is None:
            return _default_formatter.format(rec)
        return self.formatter.format(rec)

    def handle(self, rec):
        if rec.levelno >= self.level:
            self.emit(rec)

    def emit(self, rec):
        raise NotImplementedError("emit must be implemented by Handler subclasses")

    def handleError(self, rec):
        _complain("--- Logging error ---\nMessage: " + repr(rec.msg))

    def flush(self):
        pass

    def close(self):
        pass


def _complain(text):
    if sys is None:
        print(text)
    else:
        print(text, file=sys.stderr)


class StreamHandler(Handler):
    def __init__(self, stream=None):
        super().__init__()
        if stream is None and sys is not None:
            stream = sys.stderr
        self.stream = stream
        self.terminator = "\n"

    def emit(self, rec):
        try:
            text = self.format(rec) + self.terminator
            if self.stream is None:
                print(text, end="")
            else:
                self.stream.write(text)
                self.flush()
        except (TypeError, ValueError, KeyError, AttributeError, OSError):
            self.handleError(rec)

    def flush(self):
        if self.stream is not None and hasattr(self.stream, "flush"):
            self.stream.flush()


# A zen file has no flush(), so the file is opened and closed around each record:
# what is logged can be read at once, as in CPython.
class FileHandler(StreamHandler):
    def __init__(self, filename, mode="a", encoding=None, delay=False):
        self.level = NOTSET
        self.formatter = None
        self.terminator = "\n"
        self.baseFilename = filename
        self.mode = mode
        self.stream = None
        self._opened = False
        self._closed = False
        if not delay:
            self._open()

    def _open(self):
        # the first open takes the mode; later ones must not cut the file again
        f = open(self.baseFilename, "a" if self._opened else self.mode)
        self._opened = True
        return f

    def emit(self, rec):
        # as CPython: a closed "w" handler does not open its file again
        if self._closed and self.mode == "w":
            return
        try:
            text = self.format(rec) + self.terminator
            f = self._open()
            f.write(text)
            f.close()
        except (TypeError, ValueError, KeyError, AttributeError, OSError):
            self.handleError(rec)

    def flush(self):
        pass

    def close(self):
        self._closed = True


class NullHandler(Handler):
    def handle(self, rec):
        pass

    def emit(self, rec):
        pass


class _StderrHandler(Handler):
    def emit(self, rec):
        _complain(rec.getMessage())


lastResort = _StderrHandler(WARNING)


class Logger:
    def __init__(self, name, level=NOTSET):
        self.name = name
        self.level = _check_level(level)
        self.parent = None
        self.propagate = True
        self.handlers = []
        self.disabled = False

    def setLevel(self, level):
        self.level = _check_level(level)

    def getEffectiveLevel(self):
        logger = self
        while logger is not None:
            if logger.level:
                return logger.level
            logger = logger.parent
        return NOTSET

    def isEnabledFor(self, level):
        if self.disabled or _disabled_level >= level:
            return False
        return level >= self.getEffectiveLevel()

    def getChild(self, suffix):
        if self.parent is not None:
            suffix = self.name + "." + suffix
        return getLogger(suffix)

    def addHandler(self, hdlr):
        if hdlr not in self.handlers:
            self.handlers.append(hdlr)

    def removeHandler(self, hdlr):
        if hdlr in self.handlers:
            self.handlers.remove(hdlr)

    def hasHandlers(self):
        logger = self
        while logger is not None:
            if logger.handlers:
                return True
            if not logger.propagate:
                break
            logger = logger.parent
        return False

    def _log(self, level, msg, args, options):
        exc_info = None
        extra = None
        for key in options:
            if key == "exc_info":
                exc_info = options[key]
                # True means "the exception being handled", which a script cannot ask for
                if not isinstance(exc_info, BaseException):
                    exc_info = None
            elif key == "extra":
                extra = options[key]
            elif key == "stack_info":
                if options[key]:
                    raise ValueError("zen's logging has no stack_info")
            elif key != "stacklevel":
                raise TypeError("Logger._log() got an unexpected keyword argument " + repr(key))
        rec = LogRecord(self.name, level, msg, args, exc_info)
        if extra is not None:
            for key in extra:
                if key in _FIELDS:
                    raise KeyError("Attempt to overwrite " + repr(key) + " in LogRecord")
                setattr(rec, key, extra[key])
        self.handle(rec)

    def handle(self, rec):
        if self.disabled:
            return
        logger = self
        found = 0
        while logger is not None:
            for hdlr in logger.handlers:
                found += 1
                hdlr.handle(rec)
            if not logger.propagate:
                break
            logger = logger.parent
        if found == 0 and lastResort is not None and rec.levelno >= lastResort.level:
            lastResort.handle(rec)

    def debug(self, msg, *args, **options):
        if self.isEnabledFor(DEBUG):
            self._log(DEBUG, msg, args, options)

    def info(self, msg, *args, **options):
        if self.isEnabledFor(INFO):
            self._log(INFO, msg, args, options)

    def warning(self, msg, *args, **options):
        if self.isEnabledFor(WARNING):
            self._log(WARNING, msg, args, options)

    def error(self, msg, *args, **options):
        if self.isEnabledFor(ERROR):
            self._log(ERROR, msg, args, options)

    def exception(self, msg, *args, **options):
        if self.isEnabledFor(ERROR):
            self._log(ERROR, msg, args, options)

    def critical(self, msg, *args, **options):
        if self.isEnabledFor(CRITICAL):
            self._log(CRITICAL, msg, args, options)

    def log(self, level, msg, *args, **options):
        if not isinstance(level, int):
            raise TypeError("level must be an integer")
        if self.isEnabledFor(level):
            self._log(level, msg, args, options)

    def __repr__(self):
        return "<Logger " + self.name + " (" + getLevelName(self.getEffectiveLevel()) + ")>"


class RootLogger(Logger):
    def __repr__(self):
        return "<RootLogger root (" + getLevelName(self.getEffectiveLevel()) + ")>"


root = RootLogger("root", WARNING)
_loggers = {}


def _parent_of(name):
    i = name.rfind(".")
    while i > 0:
        name = name[:i]
        if name in _loggers:
            return _loggers[name]
        i = name.rfind(".")
    return root


def getLogger(name=None):
    if name is not None and not isinstance(name, str):
        raise TypeError("A logger name must be a string")
    if not name or name == "root":
        return root
    if name in _loggers:
        return _loggers[name]
    logger = Logger(name)
    _loggers[name] = logger
    logger.parent = _parent_of(name)
    prefix = name + "."
    for other in _loggers:
        if other.startswith(prefix):
            _loggers[other].parent = _parent_of(other)
    return logger


def basicConfig(**options):
    known = ["force", "level", "format", "datefmt", "style", "filename", "filemode", "stream",
             "handlers", "encoding", "errors"]
    if options.get("force", False):
        for hdlr in list(root.handlers):
            root.removeHandler(hdlr)
            hdlr.close()
    if root.handlers:
        return
    unknown = [k for k in options if k not in known]
    if unknown:
        raise ValueError("Unrecognised argument(s): " + ", ".join(unknown))
    handlers = options.get("handlers", None)
    if handlers is None:
        if "stream" in options and "filename" in options:
            raise ValueError("'stream' and 'filename' should not be specified together")
    elif "stream" in options or "filename" in options:
        raise ValueError("'stream' or 'filename' should not be specified together with 'handlers'")
    # before a file is opened, so that a bad format leaves nothing behind
    formatter = Formatter(options.get("format", BASIC_FORMAT), options.get("datefmt", None),
                          options.get("style", "%"))
    if handlers is None:
        filename = options.get("filename", None)
        if filename:
            handlers = [FileHandler(filename, options.get("filemode", "a"))]
        else:
            handlers = [StreamHandler(options.get("stream", None))]
    for hdlr in handlers:
        if hdlr.formatter is None:
            hdlr.setFormatter(formatter)
        root.addHandler(hdlr)
    level = options.get("level", None)
    if level is not None:
        root.setLevel(level)


def disable(level=CRITICAL):
    global _disabled_level
    _disabled_level = _check_level(level)


def shutdown():
    handlers = list(root.handlers)
    for name in _loggers:
        handlers = handlers + _loggers[name].handlers
    for hdlr in handlers:
        hdlr.flush()
        hdlr.close()


def _root():
    if not root.handlers:
        basicConfig()
    return root


def debug(msg, *args, **options):
    _root().debug(msg, *args, **options)


def info(msg, *args, **options):
    _root().info(msg, *args, **options)


def warning(msg, *args, **options):
    _root().warning(msg, *args, **options)


def error(msg, *args, **options):
    _root().error(msg, *args, **options)


def exception(msg, *args, **options):
    _root().exception(msg, *args, **options)


def critical(msg, *args, **options):
    _root().critical(msg, *args, **options)


def log(level, msg, *args, **options):
    _root().log(level, msg, *args, **options)
