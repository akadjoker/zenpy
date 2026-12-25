# dataclasses under another name, KW_ONLY, functools.total_ordering under another name
import dataclasses as dc
import functools as ft
from dataclasses import dataclass, KW_ONLY


@dc.dataclass
class A:
    xs: list = dc.field(default_factory=list)
    n: int = dc.field(default=3)


print(A(), A([1]), A().xs is A().xs)


@dataclass
class B:
    a: int
    _: KW_ONLY
    b: int = 2


print(B(1, b=5), B(1))
try:
    B(1, 2)
except TypeError:
    print("TypeError")


@dc.dataclass(frozen=True)
class D:
    a: int
    _: dc.KW_ONLY
    b: int


print(D(1, b=2) == D(1, b=2))


@ft.total_ordering
class T:
    def __init__(self, v):
        self.v = v

    def __eq__(self, o):
        return self.v == o.v

    def __lt__(self, o):
        return self.v < o.v


print(T(1) >= T(0), T(1) <= T(0), T(2) > T(1))
