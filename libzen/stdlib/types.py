# types: SimpleNamespace, and names of builtin types for isinstance(). See docs/zenpy_small_modules.md.
FunctionType = "function"
LambdaType = "function"
BuiltinFunctionType = "function"
MethodType = "function"
GeneratorType = "generator"
NoneType = "NoneType"


class SimpleNamespace:
    def __init__(self, **values):
        for name in values:
            setattr(self, name, values[name])

    def __repr__(self):
        return "namespace(" + ", ".join([name + "=" + repr(value) for name, value in vars(self).items()]) + ")"

    def __eq__(self, other):
        return isinstance(other, SimpleNamespace) and vars(self) == vars(other)
