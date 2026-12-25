# A name of the program that is also the name of a module: importing the module, here or in another one, leaves it alone.
import sys
from mod422_shape import *
assert mod422_shape() == 1
from mod422_uses import other
assert mod422_shape() == 1 and other() == 2
assert "mod422_shape" in sys.modules and "mod422_uses" in sys.modules and "sys" in sys.modules
import mod422_uses
assert mod422_uses.mod422_shape() == 1 and mod422_shape() == 1
mod422_uses = 5
from mod422_uses import other
assert mod422_uses == 5 and other() == 2

def math():
    return "mine"
from math import floor
assert math() == "mine" and floor(2.5) == 2

import mod422_shape as other_name # the module itself, whatever the name is bound to
assert other_name.mod422_shape() == 1 and mod422_shape() == 1
json = {"a": 1}
import json
assert json.dumps([1]) == "[1]"
from os import path
try:
    os
    assert False
except NameError:
    pass
import os.path
assert os.path.join("a", "b") == "a/b" or os.name == "nt"
print("ok")
