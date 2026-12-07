# __eq__ and __hash__ that raise inside dict, set and list operations, with no call in the try body before them:
# the exception has to be catchable there.
class A:
    def __eq__(self, o):
        raise KeyError("boom")
    def __hash__(self):
        raise KeyError("h")
a = A()
b = A()
lst = [b]
try:
    found = a in lst
except KeyError:
    print("in list")
st = {1}
try:
    found = a in st
except KeyError:
    print("in set")
d = {1: 2}
try:
    found = a in d
except KeyError:
    print("in dict")
try:
    d[a] = 1
except KeyError:
    print("store")
try:
    del d[a]
except KeyError:
    print("del")
try:
    x = d[a]
except KeyError:
    print("load")
try:
    st.add(a)
except KeyError:
    print("set add")
try:
    x = {a}
except KeyError:
    print("set literal")
try:
    x = {a: 1}
except KeyError:
    print("dict literal")
try:
    lst.remove(a)
except KeyError:
    print("remove")
try:
    lst.count(a)
except KeyError:
    print("count")
try:
    lst.index(a)
except KeyError:
    print("index")
try:
    found = lst == [a]
except KeyError:
    print("list eq")
print("end")
