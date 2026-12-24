class S(list):
    def top(self): return self[-1]
s = S([1, 2])
print(s.top(), len(s))
