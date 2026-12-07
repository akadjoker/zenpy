# expect: out|compile-error
# zen allows a return at the top level of a file (it ends the module); CPython refuses it.
print(1)
return 5
print(2)
