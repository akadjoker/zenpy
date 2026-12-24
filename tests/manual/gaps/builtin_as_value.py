f = len
print(f("ab"), list(map(len, ["a"])), list(map(abs, [-1])), list(map(str, [1])), list(map(float, ["1"])), list(map(bool, [0])), sorted([[2], [1]], key=min))
