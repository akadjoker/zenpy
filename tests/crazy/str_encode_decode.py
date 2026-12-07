# expect: out|AttributeError
b = "hé".encode("utf-8")
print(len(b), b.decode("utf-8") == "hé")
