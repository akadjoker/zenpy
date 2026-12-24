# abc: a class with an @abstractmethod that nothing has written over makes no instances. The end of each class
# statement checks it (VM::seal_class), for the classes under ABC.


class ABC:
    def __abc__(self):
        pass


class ABCMeta:
    pass


def abstractmethod(function):
    return function  # the compiler marks the method when it reads the decorator
