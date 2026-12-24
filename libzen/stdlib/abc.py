# abc: the names an abstract class is written with. Nothing stops an instance of a class with abstract methods.


class ABC:
    pass


class ABCMeta:
    pass


def abstractmethod(function):
    return function
