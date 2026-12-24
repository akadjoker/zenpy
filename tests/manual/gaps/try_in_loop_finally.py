r = []
for i in range(4):
    try:
        try:
            if i % 2: raise ValueError(i)
            r.append(i)
        finally:
            r.append("f")
    except ValueError as e:
        r.append("e" + str(e))
print(r)
