# optparse: command lines the old way, with the messages and the help text of Python 3.12. See docs/zenpy_optparse.md.
import sys
from os import getenv, path
from textwrap import fill, wrap

NO_DEFAULT = ("NO", "DEFAULT")
SUPPRESS_HELP = "SUPPRESSHELP"
SUPPRESS_USAGE = "SUPPRESSUSAGE"

_TYPED = ("store", "append", "callback")
_STORING = ("store", "store_const", "store_true", "store_false", "append", "append_const", "count")
_KINDS = {"int": "integer", "long": "integer", "float": "floating-point"}


class OptParseError(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg

    def __str__(self):
        return self.msg


class OptionError(OptParseError):
    def __init__(self, msg, option):
        super().__init__(msg)
        self.option_id = str(option)

    def __str__(self):
        return f"option {self.option_id}: {self.msg}" if self.option_id else self.msg


class OptionConflictError(OptionError):
    pass


class OptionValueError(OptParseError):
    pass


class BadOptionError(OptParseError):
    def __init__(self, opt_str):
        super().__init__("no such option: " + opt_str)
        self.opt_str = opt_str


class AmbiguousOptionError(BadOptionError):
    def __init__(self, opt_str, possibilities):
        super().__init__(opt_str)
        self.msg = f"ambiguous option: {opt_str} ({', '.join(possibilities)}?)"
        self.possibilities = possibilities


def _whole(text):
    low = text[:2].lower()
    if low == "0x":
        return int(text, 16)
    if low == "0b":
        return int(text[2:] or "0", 2)
    return int(text, 8 if text[:1] == "0" else 10)


def check_builtin(option, opt, value):
    try:
        return float(value) if option.type == "float" else _whole(value)
    except ValueError:
        raise OptionValueError(f"option {opt}: invalid {_KINDS[option.type]} value: {value!r}")


def check_choice(option, opt, value):
    if value in option.choices:
        return value
    raise OptionValueError(f"option {opt}: invalid choice: {value!r} (choose from {', '.join(map(repr, option.choices))})")


class Option:
    ACTIONS = _STORING + ("callback", "help", "version")
    TYPES = ("string", "int", "long", "float", "choice")
    TYPE_CHECKER = {"int": check_builtin, "long": check_builtin, "float": check_builtin, "choice": check_choice}

    def __init__(self, *opts, action=None, type=None, dest=None, default=NO_DEFAULT, nargs=None, const=None, choices=None,
                 callback=None, callback_args=None, callback_kwargs=None, help=None, metavar=None, **others):
        self._short_opts = []
        self._long_opts = []
        self.container = None
        opts = [opt for opt in opts if opt]
        if not opts:
            raise TypeError("at least one option string must be supplied")
        for opt in opts:
            if len(opt) < 2:
                raise OptionError(f"invalid option string {opt!r}: must be at least two characters long", self)
            if len(opt) == 2:
                if opt[0] != "-" or opt[1] == "-":
                    raise OptionError(f"invalid short option string {opt!r}: must be of the form -x, (x any non-dash char)",
                                      self)
                self._short_opts.append(opt)
            else:
                if opt[:2] != "--" or opt[2] == "-":
                    raise OptionError(f"invalid long option string {opt!r}: must start with --, followed by non-dash", self)
                self._long_opts.append(opt)
        if others:
            raise OptionError("invalid keyword arguments: " + ", ".join(sorted(others)), self)
        self.action = action = action or "store"
        self.dest = dest
        self.default = default
        self.const = const
        self.choices = choices
        self.callback = callback
        self.callback_args = callback_args
        self.callback_kwargs = callback_kwargs
        self.help = help
        self.metavar = metavar
        if action not in self.ACTIONS:
            raise OptionError(f"invalid action: {action!r}", self)
        if type is None:
            if action in ("store", "append"):
                type = "string" if choices is None else "choice"
        else:
            type = {str: "string", int: "int", float: "float", "str": "string"}.get(type, type)
            if type not in self.TYPES:
                raise OptionError(f"invalid option type: {type!r}", self)
            if action not in _TYPED:
                raise OptionError(f"must not supply a type for action {action!r}", self)
        self.type = type
        if type == "choice":
            if choices is None:
                raise OptionError("must supply a list of choices for type 'choice'", self)
            if not isinstance(choices, (tuple, list)):
                raise OptionError(f"choices must be a list of strings ('{choices.__class__.__name__}' supplied)", self)
        elif choices is not None:
            raise OptionError(f"must not supply choices for type {type!r}", self)
        if dest is None and (action in _STORING or type is not None):
            self.dest = self._long_opts[0][2:].replace("-", "_") if self._long_opts else self._short_opts[0][1]
        if const is not None and action not in ("store_const", "append_const"):
            raise OptionError(f"'const' must not be supplied for action {action!r}", self)
        if nargs is not None and action not in _TYPED:
            raise OptionError(f"'nargs' must not be supplied for action {action!r}", self)
        self.nargs = 1 if nargs is None and action in _TYPED else nargs
        if action == "callback":
            if not callable(callback):
                raise OptionError(f"callback not callable: {callback!r}", self)
        elif callback is not None:
            raise OptionError(f"callback supplied ({callback!r}) for non-callback option", self)

    def __str__(self):
        return "/".join(self._short_opts + self._long_opts)

    def __repr__(self):
        return f"<Option at {hex(id(self))}: {self}>"

    def takes_value(self):
        return self.type is not None

    def get_opt_string(self):
        return (self._long_opts or self._short_opts)[0]

    def check_value(self, opt, value):
        checker = self.TYPE_CHECKER.get(self.type)
        return value if checker is None else checker(self, opt, value)

    def process(self, opt, value, values, parser):
        if value is not None:
            value = self.check_value(opt, value) if self.nargs == 1 else tuple([self.check_value(opt, v) for v in value])
        return self.take_action(self.action, self.dest, opt, value, values, parser)

    def take_action(self, action, dest, opt, value, values, parser):
        if action == "store":
            setattr(values, dest, value)
        elif action == "store_const":
            setattr(values, dest, self.const)
        elif action == "store_true":
            setattr(values, dest, True)
        elif action == "store_false":
            setattr(values, dest, False)
        elif action == "append":
            values.ensure_value(dest, []).append(value)
        elif action == "append_const":
            values.ensure_value(dest, []).append(self.const)
        elif action == "count":
            setattr(values, dest, values.ensure_value(dest, 0) + 1)
        elif action == "callback":
            self.callback(self, opt, value, parser, *(self.callback_args or ()), **(self.callback_kwargs or {}))
        elif action == "help":
            parser.print_help()
            parser.exit()
        elif action == "version":
            parser.print_version()
            parser.exit()
        else:
            raise ValueError(f"unknown action {action!r}")
        return 1


make_option = Option


class Values:
    def __init__(self, defaults=None):
        for name, value in (defaults or {}).items():
            setattr(self, name, value)

    def __str__(self):
        return str(vars(self))

    def __repr__(self):
        return f"<Values at {hex(id(self))}: {self}>"

    def __eq__(self, other):
        return vars(self) == (vars(other) if isinstance(other, Values) else other)

    def ensure_value(self, attr, value):
        if getattr(self, attr, None) is None:
            setattr(self, attr, value)
        return getattr(self, attr)


def _new_values(defaults):
    # a class each time: the attributes of zen objects come in the order the class first saw them
    kind = Values

    class Values_(kind):
        pass

    return Values_(defaults)


class IndentedHelpFormatter:
    def __init__(self, indent_increment=2, max_help_position=24, width=None, short_first=1):
        if width is None:
            columns = getenv("COLUMNS") or ""
            width = (int(columns) if columns.isdigit() else 80) - 2
        self.parser = None
        self.indent_increment = indent_increment
        self.width = width
        self.max_help_position = min(max_help_position, max(width - 20, indent_increment * 2))
        self.help_position = self.max_help_position
        self.help_width = None
        self.current_indent = 0
        self.short_first = short_first
        self.default_tag = "%default"

    def set_parser(self, parser):
        self.parser = parser

    def indent(self):
        self.current_indent += self.indent_increment

    def dedent(self):
        self.current_indent -= self.indent_increment

    def format_usage(self, usage):
        return f"Usage: {usage}\n"

    def format_heading(self, heading):
        return " " * self.current_indent + heading + ":\n"

    def _format_text(self, text):
        margin = " " * self.current_indent
        return fill(text, max(self.width - self.current_indent, 11), initial_indent=margin, subsequent_indent=margin)

    def format_description(self, description):
        return self._format_text(description) + "\n" if description else ""

    def format_epilog(self, epilog):
        return "\n" + self._format_text(epilog) + "\n" if epilog else ""

    def expand_default(self, option):
        if self.parser is None or not self.default_tag:
            return option.help
        value = self.parser.defaults.get(option.dest)
        return option.help.replace(self.default_tag, "none" if value is None or value is NO_DEFAULT else str(value))

    def format_option_strings(self, option):
        shorts, longs = option._short_opts, option._long_opts
        if option.takes_value():
            metavar = option.metavar or option.dest.upper()
            shorts = [f"{opt} {metavar}" for opt in shorts]
            longs = [f"{opt}={metavar}" for opt in longs]
        return ", ".join(shorts + longs if self.short_first else longs + shorts)

    def format_option(self, option):
        opts = " " * self.current_indent + self.format_option_strings(option)
        if len(opts) > self.help_position - 2:
            opts += "\n"
            first = " " * self.help_position
        else:
            opts = opts.ljust(self.help_position)
            first = ""
        if not option.help:
            return opts if opts[-1] == "\n" else opts + "\n"
        lines = wrap(self.expand_default(option), self.help_width)
        out = [opts + first + lines[0] + "\n"]
        for line in lines[1:]:
            out.append(" " * self.help_position + line + "\n")
        return "".join(out)

    def store_option_strings(self, parser):
        longest = 0
        for owner, margin in [(parser, 1)] + [(group, 2) for group in parser.option_groups]:
            margin = self.current_indent + margin * self.indent_increment
            for option in owner.option_list:
                longest = max(longest, len(self.format_option_strings(option)) + margin)
        self.help_position = min(longest + 2, self.max_help_position)
        self.help_width = max(self.width - self.help_position, 11)


HelpFormatter = IndentedHelpFormatter


class OptionContainer:
    def __init__(self, option_class, conflict_handler, description):
        self.option_list = []
        self.option_class = option_class
        self.set_conflict_handler(conflict_handler)
        self.description = description

    def set_conflict_handler(self, handler):
        if handler not in ("error", "resolve"):
            raise ValueError(f"invalid conflict_resolution value {handler!r}")
        self.conflict_handler = handler

    def set_description(self, description):
        self.description = description

    def get_description(self):
        return self.description

    def add_option(self, *args, **kwargs):
        if isinstance(args[0], str):
            option = self.option_class(*args, **kwargs)
        elif len(args) == 1 and not kwargs:
            option = args[0]
            if not isinstance(option, Option):
                raise TypeError(f"not an Option instance: {option!r}")
        else:
            raise TypeError("invalid arguments")
        names = option._short_opts + option._long_opts
        taken = [opt for opt in names if opt in self._options]
        if taken and self.conflict_handler == "error":
            raise OptionConflictError("conflicting option string(s): " + ", ".join(taken), option)
        for opt in taken:
            old = self._options.pop(opt)
            (old._long_opts if opt.startswith("--") else old._short_opts).remove(opt)
            if not (old._short_opts or old._long_opts):
                old.container.option_list.remove(old)
        self.option_list.append(option)
        option.container = self
        for opt in names:
            self._options[opt] = option
        if option.dest is not None:
            if option.default is not NO_DEFAULT:
                self.defaults[option.dest] = option.default
            elif option.dest not in self.defaults:
                self.defaults[option.dest] = None
        return option

    def add_options(self, option_list):
        for option in option_list:
            self.add_option(option)

    def get_option(self, opt_str):
        return self._options.get(opt_str)

    def has_option(self, opt_str):
        return opt_str in self._options

    def remove_option(self, opt_str):
        option = self._options.get(opt_str)
        if option is None:
            raise ValueError(f"no such option {opt_str!r}")
        for opt in option._short_opts + option._long_opts:
            del self._options[opt]
        option.container.option_list.remove(option)

    def _options_help(self, formatter):
        return "".join([formatter.format_option(o) for o in self.option_list if o.help != SUPPRESS_HELP])

    def _own_help(self, formatter):
        out = []
        if self.description:
            out.append(formatter.format_description(self.get_description()))
        if self.option_list:
            out.append(self._options_help(formatter))
        return "\n".join(out)


class OptionGroup(OptionContainer):
    def __init__(self, parser, title, description=None):
        self.parser = parser
        self._options = parser._options
        self.defaults = parser.defaults
        super().__init__(parser.option_class, parser.conflict_handler, description)
        self.title = title

    def set_title(self, title):
        self.title = title

    def format_help(self, formatter):
        out = formatter.format_heading(self.title)
        formatter.indent()
        out += self._own_help(formatter)
        formatter.dedent()
        return out


class OptionParser(OptionContainer):
    standard_option_list = []

    def __init__(self, usage=None, option_list=None, option_class=Option, version=None, conflict_handler="error",
                 description=None, formatter=None, add_help_option=True, prog=None, epilog=None):
        self._options = {}
        self.defaults = {}
        self.option_groups = []
        super().__init__(option_class, conflict_handler, description)
        self.set_usage(usage)
        self.prog = prog
        self.version = version
        self.epilog = epilog
        self.allow_interspersed_args = True
        self.process_default_values = True
        self.formatter = IndentedHelpFormatter() if formatter is None else formatter
        self.formatter.set_parser(self)
        self.rargs = None
        self.largs = None
        self.values = None
        self.add_options(self.standard_option_list)
        self.add_options(option_list or [])
        if version:
            self.add_option("--version", action="version", help="show program's version number and exit")
        if add_help_option:
            self.add_option("-h", "--help", action="help", help="show this help message and exit")

    def set_usage(self, usage):
        if usage is None:
            usage = "%prog [options]"
        elif usage == SUPPRESS_USAGE:
            usage = None
        elif usage.lower().startswith("usage: "):
            usage = usage[7:]
        self.usage = usage

    def enable_interspersed_args(self):
        self.allow_interspersed_args = True

    def disable_interspersed_args(self):
        self.allow_interspersed_args = False

    def set_process_default_values(self, process):
        self.process_default_values = process

    def set_default(self, dest, value):
        self.defaults[dest] = value

    def set_defaults(self, **kwargs):
        self.defaults.update(kwargs)

    def get_default_values(self):
        defaults = dict(self.defaults)
        if self.process_default_values:
            for owner in [self] + self.option_groups:
                for option in owner.option_list:
                    value = defaults.get(option.dest)
                    if isinstance(value, str):
                        defaults[option.dest] = option.check_value(option.get_opt_string(), value)
        return _new_values(defaults)

    def add_option_group(self, *args, **kwargs):
        if isinstance(args[0], str):
            group = OptionGroup(self, *args, **kwargs)
        elif len(args) == 1 and not kwargs:
            group = args[0]
            if not isinstance(group, OptionGroup):
                raise TypeError(f"not an OptionGroup instance: {group!r}")
            if group.parser is not self:
                raise ValueError("invalid OptionGroup (wrong parser)")
        else:
            raise TypeError("invalid arguments")
        self.option_groups.append(group)
        return group

    def get_option_group(self, opt_str):
        option = self._options.get(opt_str)
        return option.container if option and option.container is not self else None

    def parse_args(self, args=None, values=None):
        rargs = list(sys.argv[1:] if args is None else args)
        if values is None:
            values = self.get_default_values()
        self.rargs = rargs
        self.largs = largs = []
        self.values = values
        try:
            self._process_args(largs, rargs, values)
        except (BadOptionError, OptionValueError) as e:
            self.error(str(e))
        return self.check_values(values, largs + rargs)

    def check_values(self, values, args):
        return (values, args)

    def _process_args(self, largs, rargs, values):
        while rargs:
            arg = rargs[0]
            if arg == "--":
                rargs.pop(0)
                return
            if arg[:2] == "--":
                self._process_long_opt(rargs, values)
            elif arg[:1] == "-" and len(arg) > 1:
                self._process_short_opts(rargs, values)
            elif self.allow_interspersed_args:
                largs.append(rargs.pop(0))
            else:
                return

    def _match_long_opt(self, opt):
        if opt in self._options:
            return opt
        near = sorted([name for name in self._options if name.startswith("--") and name.startswith(opt)])
        if len(near) == 1:
            return near[0]
        raise AmbiguousOptionError(opt, near) if near else BadOptionError(opt)

    def _take(self, option, opt, rargs):
        n = option.nargs
        if len(rargs) < n:
            self.error(f"{opt} option requires {n} argument{'' if n == 1 else 's'}")
        if n == 1:
            return rargs.pop(0)
        value = tuple(rargs[:n])
        del rargs[:n]
        return value

    def _process_long_opt(self, rargs, values):
        opt, equals, value = rargs.pop(0).partition("=")
        if equals:
            rargs.insert(0, value)
        opt = self._match_long_opt(opt)
        option = self._options[opt]
        value = None
        if option.takes_value():
            value = self._take(option, opt, rargs)
        elif equals:
            self.error(f"{opt} option does not take a value")
        option.process(opt, value, values, self)

    def _process_short_opts(self, rargs, values):
        arg = rargs.pop(0)
        for i in range(1, len(arg)):
            opt = "-" + arg[i]
            option = self._options.get(opt)
            if not option:
                raise BadOptionError(opt)
            if option.takes_value():
                if i + 1 < len(arg):
                    rargs.insert(0, arg[i + 1:])
                option.process(opt, self._take(option, opt, rargs), values, self)
                return
            option.process(opt, None, values, self)

    def get_prog_name(self):
        return path.basename(sys.argv[0]) if self.prog is None else self.prog

    def expand_prog_name(self, text):
        return text.replace("%prog", self.get_prog_name())

    def get_description(self):
        return self.expand_prog_name(self.description)

    def exit(self, status=0, msg=None):
        if msg:
            sys.stderr.write(msg)
        sys.exit(status)

    def error(self, msg):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.get_prog_name()}: error: {msg}\n")

    def get_usage(self):
        return self.formatter.format_usage(self.expand_prog_name(self.usage)) if self.usage else ""

    def print_usage(self, file=None):
        if self.usage:
            print(self.get_usage(), file=file)

    def get_version(self):
        return self.expand_prog_name(self.version) if self.version else ""

    def print_version(self, file=None):
        if self.version:
            print(self.get_version(), file=file)

    def format_option_help(self, formatter=None):
        formatter = formatter or self.formatter
        formatter.store_option_strings(self)
        out = [formatter.format_heading("Options")]
        formatter.indent()
        parts = [self._options_help(formatter)] if self.option_list else []
        parts += [group.format_help(formatter) for group in self.option_groups]
        formatter.dedent()
        return out[0] + "\n".join(parts)

    def format_epilog(self, formatter):
        return formatter.format_epilog(self.epilog)

    def format_help(self, formatter=None):
        formatter = formatter or self.formatter
        out = ""
        if self.usage:
            out = self.get_usage() + "\n"
        if self.description:
            out += formatter.format_description(self.get_description()) + "\n"
        return out + self.format_option_help(formatter) + self.format_epilog(formatter)

    def print_help(self, file=None):
        (sys.stdout if file is None else file).write(self.format_help())
