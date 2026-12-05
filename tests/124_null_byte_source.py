# A NUL byte in a source file is an error, not the end of the file (bugs.md 72).
import os

path = "zz_null_byte_module.py"
f = open(path, "w")
f.write("x = 1\n" + chr(0) + "y = 2\n")
f.close()

f = open(path, "r")
print(len(f.read()))
f.close()

try:
    import zz_null_byte_module
    print("imported")
except Exception:
    print("rejected")

os.remove(path)
