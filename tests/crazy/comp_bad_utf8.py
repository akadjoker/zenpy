# expect: out|compile-error
# Bytes that are not UTF-8 inside a string: zen strings are bytes (2), CPython refuses the file.
x = "ÿþ"
print(len(x))
print("Ã")
