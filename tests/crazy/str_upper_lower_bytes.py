s = "".join(chr(i) for i in range(128))
print(s.upper() == "".join(chr(i).upper() for i in range(128)), len(s.lower()))
