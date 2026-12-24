import copy
a = [[1]]
b = copy.deepcopy(a); b[0][0] = 2
print(a)
