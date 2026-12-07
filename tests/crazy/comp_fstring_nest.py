# expect: out|compile-error
x = 5
print(f"{f'{f"{x}"}'}")
