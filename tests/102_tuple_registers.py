# A long list of tuples, or of tuples of tuples, must not run the function out
# of registers: each tuple used to keep its first element's temporary alive.
parts = []
for i in range(400):
    parts.append("(" + str(i) + ", (" + str(i) + ", " + str(i + 1) + "), [" + str(i) + ", (1, 2)])")
src = "[" + ", ".join(parts) + "]"
rows = eval(src)
assert len(rows) == 400
assert rows[399][0] == 399
assert rows[7][1][1] == 8
assert rows[7][2][1][1] == 2

def build():
    return eval(src)
assert len(build()) == 400

print("ok")
