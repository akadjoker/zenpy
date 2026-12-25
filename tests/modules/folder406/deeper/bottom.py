from .. import first, second
from ..second import two
from . import side


def total():
    from ..late import late
    return first.one + second.two + two, side.value, late
