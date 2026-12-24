# J62 A10: an exception class whose __init__ never calls super().__init__ still has its args and its text.
class CodeError(Exception):
    def __init__(self, code, detail="none"):
        self.code = code
        self.detail = detail


class Plain(ValueError):
    pass


class Loud(Exception):
    def __init__(self, text):
        super().__init__(text.upper())


try:
    raise CodeError(7, "disk")
except CodeError as e:
    print(str(e), len(e.args), e.args[0], e.args[1], e.code)

try:
    raise CodeError("only")
except CodeError as e:
    print(str(e), e.detail)

try:
    raise Plain("bad", 3)
except ValueError as e:
    print(e, len(e.args))

try:
    raise Loud("quiet")
except Loud as e:
    print(e, e.args[0])

try:
    raise Plain
except ValueError as e:
    print(repr(str(e)), len(e.args))

e = CodeError("made")
print(str(e), repr(e))
e.args = ("other",)
print(str(e))
