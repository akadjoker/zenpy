def f():
    try:
        return 1, 2
    finally:
        pass
print(f()[0])
