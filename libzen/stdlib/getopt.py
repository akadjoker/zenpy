# getopt: command lines as in C. See docs/zenpy_small_modules.md.


class GetoptError(Exception):
    def __init__(self, msg, opt=""):
        super().__init__(msg, opt)
        self.msg = msg
        self.opt = opt

    def __str__(self):
        return self.msg


error = GetoptError


def _long(arg, longopts, args):
    name, has_value, value = arg.partition("=")
    found = [o for o in longopts if o.startswith(name)]
    if not found:
        raise GetoptError("option --" + name + " not recognized", name)
    if name in found:
        found = [name]
    elif name + "=" in found:
        found = [name + "="]
    if len(found) > 1:
        raise GetoptError("option --" + name + " not a unique prefix", name)
    name = found[0]
    if name.endswith("="):
        name = name[:-1]
        if not has_value:
            if not args:
                raise GetoptError("option --" + name + " requires argument", name)
            value = args.pop(0)
    elif has_value:
        raise GetoptError("option --" + name + " must not have an argument", name)
    return "--" + name, value


def _run(args, shortopts, longopts, mixed):
    longopts = [longopts] if isinstance(longopts, str) else list(longopts)
    args = list(args)
    options = []
    rest = []
    while args:
        arg = args.pop(0)
        if arg == "--":
            break
        if arg[:2] == "--":
            options.append(_long(arg[2:], longopts, args))
        elif arg[:1] == "-" and arg != "-":
            letters = arg[1:]
            while letters:
                c = letters[0]
                letters = letters[1:]
                at = shortopts.find(c)
                if at < 0 or c == ":":
                    raise GetoptError("option -" + c + " not recognized", c)
                value = ""
                if shortopts[at + 1:at + 2] == ":":
                    if not letters and not args:
                        raise GetoptError("option -" + c + " requires argument", c)
                    value = letters or args.pop(0)
                    letters = ""
                options.append(("-" + c, value))
        elif mixed:
            rest.append(arg)
        else:
            return options, [arg] + args
    return options, rest + args


def getopt(args, shortopts, longopts=()):
    return _run(args, shortopts, longopts, False)


def gnu_getopt(args, shortopts, longopts=()):
    return _run(args, shortopts, longopts, True)
