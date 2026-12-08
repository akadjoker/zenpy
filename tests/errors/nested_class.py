# expect: A class inside a class body is not supported; define it at module level.
class Outer:
    x = 1

    class Inner:
        y = 2
