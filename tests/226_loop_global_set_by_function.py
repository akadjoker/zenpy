# A top-level `for` over a name that a def declared `global` earlier in the file: the body reads the global, so a
# call that sets it is seen (bug 187). Expected values from CPython 3.
out = []


def f():
    global i
    i = 9


for i in range(3):
    f()
    out.append(i)
out.append(i)
assert out == [9, 9, 9, 9]

out = []


def bump():
    global k
    k += 100


for k in [1, 2, 3]:
    out.append(k)
    bump()
    out.append(k)
out.append(k)
assert out == [1, 101, 2, 102, 3, 103, 103]

out = []


def setab():
    global a, b
    a = -1
    b = -2


for a, b in [(1, 2), (3, 4)]:
    out.append((a, b))
    setab()
    out.append((a, b))
out.append((a, b))
assert out == [(1, 2), (-1, -2), (3, 4), (-1, -2), (-1, -2)]

out = []


def setz():
    global z
    z = "set"


for z in range(2):
    out.append(z)
    setz()
    out.append(z)
assert out == [0, "set", 1, "set"]

out = []
for z in range(2):
    out.append(z)
assert out == [0, 1] and z == 1

out = []


def read_n():
    global n
    return n


for n in range(3):
    out.append(read_n())
assert out == [0, 1, 2]

out = []


def reset_m():
    global m
    m = 0


for m in range(4):
    reset_m()
    if m == 0:
        out.append("reset")
    for q in range(2):
        pass
assert out == ["reset"] * 4 and m == 0

out = []


def reset_w():
    global w
    w = 50


for w in range(3):
    out.append(w)
    if w == 1:
        break
    reset_w()
assert out == [0, 1] and w == 1

out = []


# More names than the compiler keeps (64): the loop still sees the write.
def many():
    global n0, n1, n2, n3, n4, n5, n6, n7, n8, n9
    global n10, n11, n12, n13, n14, n15, n16, n17, n18, n19
    global n20, n21, n22, n23, n24, n25, n26, n27, n28, n29
    global n30, n31, n32, n33, n34, n35, n36, n37, n38, n39
    global n40, n41, n42, n43, n44, n45, n46, n47, n48, n49


def more():
    global n50, n51, n52, n53, n54, n55, n56, n57, n58, n59
    global n60, n61, n62, n63, n64, n65, n66, n67, n68, n69
    n69 = 7


for n69 in range(2):
    more()
    out.append(n69)
assert out == [7, 7]
print("ok")
