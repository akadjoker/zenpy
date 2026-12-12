# sys: argv, stdout, stderr and exit (SystemExit).
import sys
from sys import argv

assert len(sys.argv) >= 1 and sys.argv[0].endswith("229_sys.py") or sys.argv[0].endswith(".zbc")
assert argv is sys.argv
sys.stdout.write("one ")
print("two", file=sys.stdout)
print("to stderr", 1, file=sys.stderr)
sys.stderr.write("")
sys.stdout.flush()
sys.stderr.flush()
assert sys.stdout.write("") == 0


def code_of(*args):
    try:
        sys.exit(*args)
    except SystemExit as e:
        return e.code
    return "no exit"


assert code_of() is None
assert code_of(3) == 3
assert code_of("bye") == "bye"

ran = []
try:
    try:
        sys.exit(1)
    except Exception:
        ran.append("not an Exception")
    finally:
        ran.append("finally")
except SystemExit:
    ran.append("caught")
assert ran == ["finally", "caught"]

try:
    sys.stdout.write(5)
except TypeError as e:
    assert "argument must be str" in str(e)
print("ok")


def leave():
    try:
        sys.exit(0)
    finally:
        print("cleaned")


leave()
print("not reached")
