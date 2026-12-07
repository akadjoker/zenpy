# expect: RecursionError|TypeError
# zen has no __call__ on instances: TypeError
class A:
    def __call__(self):
        return self()
A()()
