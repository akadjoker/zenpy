# An imported file and the text of eval may have CR LF line ends, as the main script may.
import os, shutil, sys, tempfile

folder = tempfile.mkdtemp()
path = os.path.join(folder, "crlf405.py")
lines = ['"""a', "b", '"""', "", "from __future__ import annotations", "", "def f(x):", "    return (x +", "        1)", "", 'text = """one', 'two"""', "x = 1", ""]
with open(path, "w", newline="") as file:
    file.write("\r\n".join(lines))
with open(path, newline="") as file:
    print(file.read().count("\r"))
sys.path.insert(0, folder)
import crlf405

print(crlf405.x, crlf405.f(2), repr(crlf405.text), repr(crlf405.__doc__))
print(eval("(1 +\r\n 2)"), repr(eval('"""a\r\nb"""')))
shutil.rmtree(folder)
sys.path.remove(folder)
