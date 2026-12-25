# The exception classes of Python that nothing in the VM raises, and exit() / quit().
def outcome(kind):
    try:
        raise kind("text")
    except UnicodeError as e:
        return "unicode " + str(e)
    except ConnectionError as e:
        return "connection " + str(e)
    except OSError as e:
        return "os " + str(e)
    except (ArithmeticError, SyntaxError) as e:
        return "math or syntax " + type(e).__name__
    except ValueError as e:
        return "value " + str(e)
    except Warning as e:
        return "warning " + type(e).__name__
    except Exception as e:
        return "other " + repr(e)


assert outcome(UnicodeError) == "unicode text"
assert outcome(BrokenPipeError) == outcome(ConnectionResetError) == "connection text"
assert outcome(BlockingIOError) == "os text" and outcome(ValueError) == "value text"
assert outcome(FloatingPointError) == "math or syntax FloatingPointError"
assert outcome(IndentationError) == "math or syntax IndentationError"
assert outcome(DeprecationWarning) == "warning DeprecationWarning" and outcome(UserWarning) == "warning UserWarning"
assert outcome(SystemError) == "other SystemError('text')" and outcome(BufferError) == "other BufferError('text')"
assert issubclass(UnicodeDecodeError, ValueError) and issubclass(TabError, SyntaxError) and issubclass(ConnectionRefusedError, OSError)
assert issubclass(ResourceWarning, Warning) and not issubclass(Warning, OSError)


class LowDisk(UserWarning):
    pass


class Refused(ConnectionError):
    def __init__(self, host):
        super().__init__("refused by " + host)
        self.host = host


try:
    raise LowDisk("5 %")
except Warning as e:
    assert str(e) == "5 %" and e.args == ("5 %",)
try:
    raise Refused("here")
except OSError as e:
    assert (e.host, str(e), e.filename) == ("here", "refused by here", None)

codes = []
for leave in (exit, quit):
    try:
        leave(3)
    except SystemExit as e:
        codes.append(e.code)
try:
    exit()
except SystemExit as e:
    codes.append(e.code)
assert codes == [3, 3, None]
print("ok")
exit(0)
