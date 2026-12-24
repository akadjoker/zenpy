def reg(c):
    print("registered", c.__name__)
    return c
@reg
class C:
    pass
