# argparse: command lines, with the messages and the help text of Python 3.12. See docs/zenpy_argparse.md.
import re
import sys
from os import getenv, path
from textwrap import fill, wrap

SUPPRESS = "==SUPPRESS=="
OPTIONAL = "?"
ZERO_OR_MORE = "*"
ONE_OR_MORE = "+"
PARSER = "A..."
REMAINDER = "..."


class ArgumentError(Exception):
    def __init__(self, argument, message):
        super().__init__(message)
        self.argument_name = _action_name(argument)
        self.message = message

    def __str__(self):
        if self.argument_name is None:
            return str(self.message)
        return "argument " + self.argument_name + ": " + str(self.message)


class ArgumentTypeError(Exception):
    pass


def _action_name(action):
    if action is None:
        return None
    if action.option_strings:
        return "/".join(action.option_strings)
    if action.metavar not in (None, SUPPRESS):
        return action.metavar
    if action.dest not in (None, SUPPRESS):
        return action.dest
    if action.choices:
        return "{" + ",".join([str(c) for c in action.choices]) + "}"
    return None


class Namespace:
    def __init__(self, **values):
        for name in values:
            setattr(self, name, values[name])

    def __repr__(self):
        return "Namespace(" + ", ".join([name + "=" + repr(value) for name, value in vars(self).items()]) + ")"

    def __eq__(self, other):
        return isinstance(other, Namespace) and vars(self) == vars(other)

    def __contains__(self, name):
        return hasattr(self, name)


def _new_namespace():
    # a class each time: the attributes of zen objects come in the order the class first saw them
    kind = Namespace

    class Namespace_(kind):
        pass

    return Namespace_()


def _name_of(thing):
    try:
        return thing.__name__
    except AttributeError:
        return repr(thing)


# ---------------------------------------------------------------- actions

class Action:
    def __init__(self, option_strings, dest, nargs=None, const=None, default=None, type=None, choices=None,
                 required=False, help=None, metavar=None):
        self.option_strings = option_strings
        self.dest = dest
        self.nargs = nargs
        self.const = const
        self.default = default
        self.type = type
        self.choices = choices
        self.required = required
        self.help = help
        self.metavar = metavar

    def format_usage(self):
        return self.option_strings[0]

    def __call__(self, parser, namespace, values, option_string=None):
        raise NotImplementedError(".__call__() not defined")


class _Store(Action):
    def __init__(self, option_strings, dest, nargs=None, const=None, **rest):
        if nargs == 0:
            raise ValueError("nargs for store actions must be != 0; if you have nothing to store, actions such as "
                             "store true or store const may be more appropriate")
        if const is not None and nargs != OPTIONAL:
            raise ValueError("nargs must be '?' to supply const")
        super().__init__(option_strings, dest, nargs=nargs, const=const, **rest)

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)


class _StoreConst(Action):
    def __init__(self, option_strings, dest, const=None, default=None, required=False, help=None, metavar=None):
        super().__init__(option_strings, dest, nargs=0, const=const, default=default, required=required, help=help,
                         metavar=metavar)

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, self.const)


class _StoreTrue(_StoreConst):
    def __init__(self, option_strings, dest, default=False, required=False, help=None):
        super().__init__(option_strings, dest, const=True, default=default, required=required, help=help)


class _StoreFalse(_StoreConst):
    def __init__(self, option_strings, dest, default=True, required=False, help=None):
        super().__init__(option_strings, dest, const=False, default=default, required=required, help=help)


def _copy_of(namespace, dest):
    items = getattr(namespace, dest, None)
    return [] if items is None else list(items)


class _Append(_Store):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, _copy_of(namespace, self.dest) + [values])


class _Extend(_Store):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, _copy_of(namespace, self.dest) + list(values))


class _AppendConst(_StoreConst):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, _copy_of(namespace, self.dest) + [self.const])


class _Count(_StoreConst):
    def __init__(self, option_strings, dest, default=None, required=False, help=None):
        super().__init__(option_strings, dest, default=default, required=required, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, (getattr(namespace, self.dest, None) or 0) + 1)


class _Help(Action):
    def __init__(self, option_strings, dest=SUPPRESS, default=SUPPRESS, help=None):
        super().__init__(option_strings, dest, nargs=0, default=default, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        parser.print_help()
        parser.exit()


class _Version(Action):
    def __init__(self, option_strings, dest=SUPPRESS, version=None, default=SUPPRESS,
                 help="show program's version number and exit"):
        super().__init__(option_strings, dest, nargs=0, default=default, help=help)
        self.version = version

    def __call__(self, parser, namespace, values, option_string=None):
        formatter = parser.formatter_class(prog=parser.prog)
        sys.stdout.write(formatter._text(parser.version if self.version is None else self.version))
        parser.exit()


class BooleanOptionalAction(Action):
    def __init__(self, option_strings, dest, default=None, required=False, help=None, **rest):
        names = []
        for name in option_strings:
            names.append(name)
            if name.startswith("--"):
                names.append("--no-" + name[2:])
        super().__init__(names, dest, nargs=0, default=default, required=required, help=help, **rest)

    def format_usage(self):
        return " | ".join(self.option_strings)

    def __call__(self, parser, namespace, values, option_string=None):
        if option_string in self.option_strings:
            setattr(namespace, self.dest, not option_string.startswith("--no-"))


class _SubParserHelp(Action):
    def __init__(self, name, aliases, help):
        text = name + " (" + ", ".join(aliases) + ")" if aliases else name
        super().__init__([], name, help=help, metavar=text)


class _SubParsers(Action):
    def __init__(self, option_strings, dest, prog=None, parser_class=None, required=False, help=None, metavar=None):
        self.parsers = {}
        self._helps = []
        self._prog = prog
        self._parser_class = parser_class
        super().__init__(option_strings, dest, nargs=PARSER, choices=self.parsers, required=required, help=help,
                         metavar=metavar)

    def add_parser(self, name, help=None, aliases=(), **options):
        if options.get("prog") is None:
            options["prog"] = self._prog + " " + name
        for word in [name] + list(aliases):
            if word in self.parsers:
                raise ArgumentError(self, "conflicting subparser: " + word)
        if help is not None:
            self._helps.append(_SubParserHelp(name, aliases, help))
        parser = self._parser_class(**options)
        for word in [name] + list(aliases):
            self.parsers[word] = parser
        return parser

    def __call__(self, parser, namespace, values, option_string=None):
        if self.dest != SUPPRESS:
            setattr(namespace, self.dest, values[0])
        found, extras = self.parsers[values[0]].parse_known_args(values[1:], None)
        for name, value in vars(found).items():
            setattr(namespace, name, value)
        if extras:
            parser._sub_extras.extend(extras)


class FileType:
    def __init__(self, mode="r", bufsize=-1, encoding=None, errors=None):
        self._mode = mode
        self._encoding = encoding

    def __call__(self, name):
        if name == "-":
            return sys.stdin if "r" in self._mode else sys.stdout
        try:
            return open(name, self._mode, encoding=self._encoding)
        except OSError as err:
            raise ArgumentTypeError("can't open '" + name + "': " + str(err))


_ACTIONS = {
    "store": _Store, "store_const": _StoreConst, "store_true": _StoreTrue, "store_false": _StoreFalse,
    "append": _Append, "append_const": _AppendConst, "extend": _Extend, "count": _Count,
    "help": _Help, "version": _Version,
}


# ---------------------------------------------------------------- help

class HelpFormatter:
    def __init__(self, prog, indent_increment=2, max_help_position=24, width=None):
        if width is None:
            columns = getenv("COLUMNS", "")
            width = (int(columns) if columns.isdigit() and int(columns) > 0 else 80) - 2
        self._prog = prog
        self._width = width
        self._step = indent_increment
        self._help_at = min(max_help_position, max(width - 20, indent_increment * 2))

    def _split_lines(self, text, width):
        return wrap(" ".join(text.split()), width)

    def _fill_text(self, text, width, indent):
        return fill(" ".join(text.split()), width, initial_indent=indent, subsequent_indent=indent)

    def _get_help_string(self, action):
        return action.help

    def _get_default_metavar_for_optional(self, action):
        return action.dest.upper()

    def _get_default_metavar_for_positional(self, action):
        return action.dest

    def _text(self, text, indent=0):
        if "%(prog)" in text:
            text = text % {"prog": self._prog}
        return self._fill_text(text, max(self._width - indent, 11), " " * indent) + "\n"

    def _metavars(self, action, count):
        shown = action.metavar
        if shown is None and action.choices is not None:
            shown = "{" + ",".join([str(c) for c in action.choices]) + "}"
        elif shown is None and action.option_strings:
            shown = self._get_default_metavar_for_optional(action)
        elif shown is None:
            shown = self._get_default_metavar_for_positional(action)
        return shown if isinstance(shown, tuple) else (shown,) * count

    def _format_args(self, action):
        nargs = action.nargs
        if nargs is None:
            return self._metavars(action, 1)[0]
        if nargs == OPTIONAL:
            return "[" + self._metavars(action, 1)[0] + "]"
        if nargs == ZERO_OR_MORE:
            names = self._metavars(action, 1)
            return "[" + names[0] + (" [" + names[1] + " ...]]" if len(names) == 2 else " ...]")
        if nargs == ONE_OR_MORE:
            names = self._metavars(action, 2)
            return names[0] + " [" + names[1] + " ...]"
        if nargs == REMAINDER:
            return "..."
        if nargs == PARSER:
            return self._metavars(action, 1)[0] + " ..."
        if nargs == SUPPRESS:
            return ""
        return " ".join(self._metavars(action, nargs))

    def _header(self, action):
        if not action.option_strings:
            return " ".join(self._metavars(action, 1))
        if action.nargs == 0:
            return ", ".join(action.option_strings)
        args = self._format_args(action)
        return ", ".join([name + " " + args for name in action.option_strings])

    # The pieces of the usage line that may go to different lines.
    def _usage_parts(self, actions, groups):
        parts = []
        i = 0
        while i < len(actions):
            action = actions[i]
            group = None
            for g in groups:
                if g._actions and g._actions[0] is action and _same(actions[i:i + len(g._actions)], g._actions):
                    group = g
            if group is None:
                if action.help != SUPPRESS:
                    parts.extend(_split_usage(self._usage_part(action, False)))
                i += 1
                continue
            i += len(group._actions)
            shown = [self._usage_part(a, True) for a in group._actions if a.help != SUPPRESS]
            text = " | ".join(shown)
            if not group.required:
                text = "[" + text + "]"
            elif len(shown) > 1:
                text = "(" + text + ")"
            if shown:
                parts.extend(_split_usage(text))
        return parts

    def _usage_part(self, action, grouped):
        if not action.option_strings:
            text = self._format_args(action)
            return text[1:-1] if grouped and text[:1] == "[" and text[-1:] == "]" else text
        if action.nargs == 0:
            text = action.format_usage()
        else:
            text = action.option_strings[0] + " " + self._format_args(action)
        return text if action.required or grouped else "[" + text + "]"

    def _usage(self, usage, actions, groups, prefix="usage: "):
        if usage is not None:
            return prefix + usage % {"prog": self._prog} + "\n"
        optionals = self._usage_parts([a for a in actions if a.option_strings], groups)
        positionals = self._usage_parts([a for a in actions if not a.option_strings], groups)
        line = " ".join([self._prog] + optionals + positionals)
        if len(prefix) + len(line) <= self._width:
            return prefix + line + "\n"
        if len(prefix) + len(self._prog) <= 0.75 * self._width:
            indent = " " * (len(prefix) + len(self._prog) + 1)
            first = optionals or positionals
            lines = self._usage_lines([self._prog] + first, indent, len(prefix))
            lines[0] = lines[0][len(indent):]
            if optionals:
                lines += self._usage_lines(positionals, indent, len(indent))
        else:
            indent = " " * len(prefix)
            lines = self._usage_lines(optionals + positionals, indent, len(indent))
            if len(lines) > 1:
                lines = self._usage_lines(optionals, indent, len(indent)) + self._usage_lines(positionals, indent, len(indent))
            lines = [self._prog] + lines
        return prefix + "\n".join(lines) + "\n"

    def _usage_lines(self, parts, indent, used):
        lines = []
        line = []
        used -= 1
        for part in parts:
            if line and used + 1 + len(part) > self._width:
                lines.append(indent + " ".join(line))
                line = []
                used = len(indent) - 1
            line.append(part)
            used += len(part) + 1
        if line:
            lines.append(indent + " ".join(line))
        return lines

    def _expand_help(self, action):
        words = {"prog": self._prog}
        for name, value in vars(action).items():
            if isinstance(value, str) and value == SUPPRESS:
                continue
            if name == "choices" and value is not None:
                value = ", ".join([str(c) for c in value])
            words[name] = _name_of(value) if callable(value) else value
        for name in ("default", "const", "type", "nargs", "metavar"):
            words.setdefault(name, None)
        return self._get_help_string(action) % words

    def _rows(self, action, indent):
        rows = [[action, indent]]
        if isinstance(action, _SubParsers):
            rows += [[sub, indent + self._step] for sub in action._helps]
        return rows

    def _action_help(self, action, indent, help_at):
        header = " " * indent + self._header(action)
        if not action.help or not action.help.strip():
            return header + "\n"
        lines = self._split_lines(self._expand_help(action), max(self._width - help_at, 11))
        if not lines:
            return header + "\n"
        text = header + "\n" + " " * help_at if len(header) > help_at - 2 else header.ljust(help_at)
        return text + ("\n" + " " * help_at).join(lines) + "\n"

    def _help(self, parser):
        sections = [self._usage(parser.usage, parser._actions, parser._exclusive)]
        if parser.description:
            sections.append(self._text(parser.description))
        groups = []
        longest = 0
        for group in parser._groups:
            rows = []
            for action in group._actions:
                if action.help != SUPPRESS:
                    rows += self._rows(action, self._step)
            for action, indent in rows:
                longest = max(longest, len(self._header(action)) + indent)
            groups.append([group, rows])
        help_at = min(longest + 2, self._help_at)
        for group, rows in groups:
            text = self._text(group.description, self._step) if group.description else ""
            if text and rows:
                text += "\n"
            for action, indent in rows:
                text += self._action_help(action, indent, help_at)
            if text:
                sections.append((group.title + ":\n" if group.title else "") + text)
        if parser.epilog:
            sections.append(self._text(parser.epilog))
        return "\n".join(sections)


class RawDescriptionHelpFormatter(HelpFormatter):
    def _fill_text(self, text, width, indent):
        return "\n".join([indent + line for line in text.splitlines()])


class RawTextHelpFormatter(RawDescriptionHelpFormatter):
    def _split_lines(self, text, width):
        return text.splitlines()


class ArgumentDefaultsHelpFormatter(HelpFormatter):
    def _get_help_string(self, action):
        text = action.help or ""
        if "%(default)" not in text and action.default != SUPPRESS:
            if action.option_strings or action.nargs in (OPTIONAL, ZERO_OR_MORE):
                text += " (default: %(default)s)"
        return text


class MetavarTypeHelpFormatter(HelpFormatter):
    def _get_default_metavar_for_optional(self, action):
        return action.type.__name__

    def _get_default_metavar_for_positional(self, action):
        return action.type.__name__


def _split_usage(text):
    return re.findall(r"\(.*?\)+(?=\s|$)|\[.*?\]+(?=\s|$)|\S+", text)


def _same(a, b):
    return len(a) == len(b) and all([a[i] is b[i] for i in range(len(a))])


# ---------------------------------------------------------------- parser

class _Group:
    def __init__(self, parser, title=None, description=None, exclusive=False, required=False, home=None):
        self._parser = parser
        self._home = home       # the group whose help shows the arguments of an exclusive one
        self._actions = []
        self.title = title
        self.description = description
        self.required = required
        self._is_exclusive = exclusive

    def add_argument(self, *names, **options):
        action = self._parser._make_action(names, options)
        if self._is_exclusive:
            if action.required:
                raise ValueError("mutually exclusive arguments must be optional")
            home = self._home or (self._parser._options if action.option_strings else self._parser._positionals)
            home._actions.append(action)
        self._actions.append(action)
        return action

    def add_mutually_exclusive_group(self, required=False):
        group = _Group(self._parser, exclusive=True, required=required, home=self)
        self._parser._exclusive.append(group)
        return group

    def add_argument_group(self, title=None, description=None):
        return self._parser.add_argument_group(title, description)

    def set_defaults(self, **values):
        self._parser.set_defaults(**values)


class ArgumentParser:
    def __init__(self, prog=None, usage=None, description=None, epilog=None, parents=(), formatter_class=HelpFormatter,
                 prefix_chars="-", fromfile_prefix_chars=None, argument_default=None, conflict_handler="error",
                 add_help=True, allow_abbrev=True, exit_on_error=True):
        self.prog = path.basename(sys.argv[0]) if prog is None else prog
        self.usage = usage
        self.description = description
        self.epilog = epilog
        self.formatter_class = formatter_class
        self.prefix_chars = prefix_chars
        self.fromfile_prefix_chars = fromfile_prefix_chars
        self.argument_default = argument_default
        self.conflict_handler = conflict_handler
        self.add_help = add_help
        self.allow_abbrev = allow_abbrev
        self.exit_on_error = exit_on_error
        self._actions = []
        self._by_name = {}
        self._defaults = {}
        self._exclusive = []
        self._sub_extras = []
        self._subparsers = None
        self._number_options = False
        self._positionals = _Group(self, "positional arguments")
        self._options = _Group(self, "options")
        self._groups = [self._positionals, self._options]
        if add_help:
            dash = "-" if "-" in prefix_chars else prefix_chars[0]
            self.add_argument(dash + "h", dash * 2 + "help", action="help", default=SUPPRESS,
                              help="show this help message and exit")
        for parent in parents:
            self._take_parent(parent)

    def _take_parent(self, parent):
        for group in parent._groups:
            mine = self._positionals if group is parent._positionals else self._options
            if group is not parent._positionals and group is not parent._options:
                mine = self.add_argument_group(group.title, group.description)
            for action in group._actions:
                self._register(action)
                mine._actions.append(action)
        self._exclusive.extend(parent._exclusive)
        self._defaults.update(parent._defaults)

    # --- what the program declares

    def add_argument(self, *names, **options):
        action = self._make_action(names, options)
        (self._options if action.option_strings else self._positionals)._actions.append(action)
        return action

    def add_argument_group(self, title=None, description=None):
        group = _Group(self, title, description)
        self._groups.append(group)
        return group

    def add_mutually_exclusive_group(self, required=False):
        group = _Group(self, exclusive=True, required=required)
        self._exclusive.append(group)
        return group

    def add_subparsers(self, title=None, description=None, prog=None, parser_class=None, action=None, dest=SUPPRESS,
                       required=False, help=None, metavar=None):
        if self._subparsers is not None:
            self.error("cannot have multiple subparser arguments")
        group = self._positionals
        if title is not None or description is not None:
            group = self.add_argument_group("subcommands" if title is None else title, description)
        if prog is None:
            before = [a for a in self._actions if not a.option_strings]
            prog = self.formatter_class(prog=self.prog)._usage(self.usage, before, self._exclusive, "").strip()
        self._subparsers = _SubParsers([], dest, prog=prog, parser_class=parser_class or type(self), required=required,
                                       help=help, metavar=metavar)
        self._register(self._subparsers)
        group._actions.append(self._subparsers)
        return self._subparsers

    def set_defaults(self, **values):
        self._defaults.update(values)
        for action in self._actions:
            if action.dest in values:
                action.default = values[action.dest]

    def get_default(self, dest):
        for action in self._actions:
            if action.dest == dest and action.default is not None:
                return action.default
        return self._defaults.get(dest)

    def _make_action(self, names, options):
        if not names or (len(names) == 1 and names[0][:1] not in self.prefix_chars):
            if names and "dest" in options:
                raise ValueError("dest supplied twice for positional argument")
            if "required" in options:
                raise TypeError("'required' is an invalid argument for positionals")
            dest = options.pop("dest") if "dest" in options else names[0] if names else None
            strings = []
            nargs = options.get("nargs")
            if nargs == SUPPRESS or nargs == REMAINDER:
                pass
            elif nargs not in (OPTIONAL, ZERO_OR_MORE):
                options["required"] = True
            elif nargs == ZERO_OR_MORE and "default" not in options:
                options["required"] = True
        else:
            strings = list(names)
            dest = options.pop("dest", None)
            for name in strings:
                if name[:1] not in self.prefix_chars:
                    raise ValueError("invalid option string " + repr(name) + ": must start with a character "
                                     + repr(self.prefix_chars))
            if dest is None:
                long = [s for s in strings if len(s) > 1 and s[1] in self.prefix_chars]
                dest = (long or strings)[0].lstrip(self.prefix_chars)
                if not dest:
                    raise ValueError("dest= is required for options like " + repr(strings[0]))
                dest = dest.replace("-", "_")
        if "default" not in options:
            if dest in self._defaults:
                options["default"] = self._defaults[dest]
            elif self.argument_default is not None:
                options["default"] = self.argument_default
        kind = options.pop("action", "store")
        if isinstance(kind, str):
            if kind not in _ACTIONS:
                raise ValueError("unknown action \"" + kind + "\"")
            kind = _ACTIONS[kind]
        convert = options.get("type")
        if convert is not None and not callable(convert):
            raise ValueError(repr(convert) + " is not callable")
        if kind in (_StoreConst, _StoreTrue, _StoreFalse, _AppendConst, _Count) and not strings:
            options.pop("required", None)
        action = kind(strings, dest, **options)
        self._register(action)
        return action

    def _register(self, action):
        taken = [name for name in action.option_strings if name in self._by_name]
        if taken and self.conflict_handler != "resolve":
            raise ArgumentError(action, "conflicting option string" + ("s: " if len(taken) > 1 else ": ") + ", ".join(taken))
        for name in taken:
            old = self._by_name[name]
            old.option_strings.remove(name)
            if not old.option_strings:
                self._actions.remove(old)
                for group in self._groups:
                    if old in group._actions:
                        group._actions.remove(old)
        for name in action.option_strings:
            self._by_name[name] = action
            if re.match(r"^-\d+$|^-\d*\.\d+$", name):
                self._number_options = True
        self._actions.append(action)

    # --- parsing

    def parse_args(self, args=None, namespace=None):
        namespace, extras = self.parse_known_args(args, namespace)
        if extras:
            message = "unrecognized arguments: " + " ".join(extras)
            if not self.exit_on_error:
                raise ArgumentError(None, message)
            self.error(message)
        return namespace

    def parse_known_args(self, args=None, namespace=None):
        args = list(sys.argv[1:] if args is None else args)
        if namespace is None:
            namespace = _new_namespace()
        for action in self._actions:
            if action.dest != SUPPRESS and not hasattr(namespace, action.dest):
                if not (isinstance(action.default, str) and action.default == SUPPRESS):
                    setattr(namespace, action.dest, action.default)
        for name in self._defaults:
            if not hasattr(namespace, name):
                setattr(namespace, name, self._defaults[name])
        self._sub_extras = []
        try:
            extras = _Run(self, self._read_files(args), namespace).run()
        except ArgumentError as err:
            if not self.exit_on_error:
                raise
            self.error(str(err))
        return namespace, extras + self._sub_extras

    def parse_intermixed_args(self, args=None, namespace=None):
        return self.parse_args(args, namespace)

    def _read_files(self, args):
        if self.fromfile_prefix_chars is None:
            return args
        out = []
        for arg in args:
            if not arg or arg[0] not in self.fromfile_prefix_chars:
                out.append(arg)
                continue
            try:
                with open(arg[1:]) as file:
                    lines = file.read().splitlines()
            except OSError as err:
                self.error(str(err))
            for line in lines:
                out.extend(self._read_files(self.convert_arg_line_to_args(line)))
        return out

    def convert_arg_line_to_args(self, line):
        return [line]

    # --- what the user sees

    def format_usage(self):
        return self.formatter_class(prog=self.prog)._usage(self.usage, self._actions, self._exclusive)

    def format_help(self):
        return self.formatter_class(prog=self.prog)._help(self)

    def print_usage(self, file=None):
        (file or sys.stdout).write(self.format_usage())

    def print_help(self, file=None):
        (file or sys.stdout).write(self.format_help())

    def exit(self, status=0, message=None):
        if message:
            sys.stderr.write(message)
        sys.exit(status)

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, self.prog + ": error: " + message + "\n")


_COUNTS = {None: "(-*A-*)", OPTIONAL: "(-*A?-*)", ZERO_OR_MORE: "(-*[A-]*)", ONE_OR_MORE: "(-*A[A-]*)",
           REMAINDER: "([-AO]*)", PARSER: "(-*A[-AO]*)", SUPPRESS: "(-*-*)"}
_EXPECTED = {None: "expected one argument", OPTIONAL: "expected at most one argument",
             ONE_OR_MORE: "expected at least one argument"}


# How many arguments an action takes, as a pattern over a string with one letter for each argument:
# O an option, A anything else, - for "--".
def _count_pattern(action):
    nargs = action.nargs
    pattern = _COUNTS[nargs] if nargs in _COUNTS else "(-*" + "-*".join(["A"] * nargs) + "-*)"
    if action.option_strings:
        pattern = pattern.replace("-*", "").replace("-", "")
    return pattern


# One reading of a command line.
class _Run:
    def __init__(self, parser, args, namespace):
        self.parser = parser
        self.args = args
        self.namespace = namespace
        self.extras = []
        self.seen = []
        self.given = []     # the seen ones that did not just get their default
        self.positionals = [a for a in parser._actions if not a.option_strings]
        self.options = {}   # position: [action, name, sep, value]
        kinds = []
        for i, arg in enumerate(args):
            if arg == "--":
                kinds.append("-" + "A" * (len(args) - i - 1))
                break
            option = self.option_of(arg)
            if option is not None:
                self.options[i] = option
            kinds.append("A" if option is None else "O")
        self.kinds = "".join(kinds)

    def option_of(self, arg):
        parser = self.parser
        chars = parser.prefix_chars
        if not arg or arg[0] not in chars:
            return None
        if arg in parser._by_name:
            return [parser._by_name[arg], arg, None, None]
        if len(arg) == 1:
            return None
        name, sep, value = arg.partition("=")
        if sep and name in parser._by_name:
            return [parser._by_name[name], name, sep, value]
        found = []
        if arg[1] in chars:
            if parser.allow_abbrev:
                for known in parser._by_name:
                    if known.startswith(name):
                        found.append([parser._by_name[known], known, sep or None, value if sep else None])
        else:
            for known in parser._by_name:
                if known == arg[:2]:
                    found.append([parser._by_name[known], known, "", arg[2:]])
                elif known.startswith(arg):
                    found.append([parser._by_name[known], known, None, None])
        if len(found) > 1:
            parser.error("ambiguous option: " + arg + " could match " + ", ".join([f[1] for f in found]))
        if found:
            return found[0]
        if re.match(r"^-\d+$|^-\d*\.\d+$", arg) and not parser._number_options:
            return None
        return None if " " in arg else [None, arg, None, None]

    def run(self):
        at = 0
        while True:
            left = [i for i in self.options if i >= at]
            if not left:
                break
            option = min(left)
            if at != option:
                end = self.take_positionals(at)
                if end > at:
                    at = end
                    continue
            if at not in self.options:
                self.extras.extend(self.args[at:option])
                at = option
            at = self.take_option(at)
        at = self.take_positionals(at)
        self.extras.extend(self.args[at:])
        self.check()
        return self.extras

    def count(self, action, kinds):
        match = re.match(_count_pattern(action), kinds)
        if match:
            return len(match.group(1))
        if action.nargs in _EXPECTED:
            raise ArgumentError(action, _EXPECTED[action.nargs])
        raise ArgumentError(action, "expected " + str(action.nargs) + (" argument" if action.nargs == 1 else " arguments"))

    def take_option(self, at):
        action, name, sep, value = self.options[at]
        todo = []
        end = at + 1
        while True:
            if action is None:
                self.extras.append(self.args[at])
                return end
            if value is None:
                end += self.count(action, self.kinds[end:])
                todo.append([action, self.args[at + 1:end], name])
                break
            count = self.count(action, "A")
            if count == 1:
                todo.append([action, [value], name])
                break
            # -xyz is -x -y -z when x takes nothing
            chars = self.parser.prefix_chars
            if count != 0 or name[1] in chars or value == "" or sep or value[0] in chars:
                raise ArgumentError(action, "ignored explicit argument " + repr(value))
            todo.append([action, [], name])
            name = name[0] + value[0]
            if name not in self.parser._by_name:
                self.extras.append(name[0] + value)
                break
            action = self.parser._by_name[name]
            value = value[1:]
            sep = ""
            if not value:
                sep = value = None
            elif value[0] == "=":
                sep = "="
                value = value[1:]
        for action, args, name in todo:
            self.take(action, args, name)
        return end

    def take_positionals(self, at):
        for n in range(len(self.positionals), 0, -1):
            now = self.positionals[:n]
            match = re.match("".join([_count_pattern(a) for a in now]), self.kinds[at:])
            if match:
                self.positionals = self.positionals[n:]
                for action, text in zip(now, match.groups()):
                    self.take(action, self.args[at:at + len(text)], None)
                    at += len(text)
                break
        return at

    def take(self, action, args, name):
        self.seen.append(action)
        values = self.values(action, args)
        if values is not action.default:
            self.given.append(action)
            for group in self.parser._exclusive:
                if action in group._actions:
                    for other in group._actions:
                        if other is not action and other in self.given:
                            raise ArgumentError(action, "not allowed with argument " + _action_name(other))
        if not (isinstance(values, str) and values == SUPPRESS):
            action(self.parser, self.namespace, values, name)

    def values(self, action, args):
        nargs = action.nargs
        if not action.option_strings and nargs not in (PARSER, REMAINDER) and "--" in args:
            args.remove("--")
        if not args and nargs == OPTIONAL:
            value = action.const if action.option_strings else action.default
            if isinstance(value, str):
                value = self.checked(action, self.convert(action, value))
            return value
        if not args and nargs == ZERO_OR_MORE and not action.option_strings:
            return args if action.default is None else action.default
        if nargs == SUPPRESS:
            return SUPPRESS
        if len(args) == 1 and (nargs is None or nargs == OPTIONAL):
            return self.checked(action, self.convert(action, args[0]))
        values = [self.convert(action, arg) for arg in args]
        if nargs == PARSER:
            self.checked(action, values[0])
        elif nargs != REMAINDER:
            for value in values:
                self.checked(action, value)
        return values

    def convert(self, action, text):
        convert = action.type
        if convert is None:
            return text
        try:
            return convert(text)
        except ArgumentTypeError as err:
            raise ArgumentError(action, str(err))
        except (TypeError, ValueError):
            raise ArgumentError(action, "invalid " + _name_of(convert) + " value: " + repr(text))

    def checked(self, action, value):
        if action.choices is not None and value not in action.choices:
            raise ArgumentError(action, "invalid choice: " + repr(value) + " (choose from "
                                + ", ".join([repr(c) for c in action.choices]) + ")")
        return value

    def check(self):
        missing = []
        for action in self.parser._actions:
            if action in self.seen:
                continue
            if action.required:
                missing.append(_action_name(action))
            elif isinstance(action.default, str) and getattr(self.namespace, action.dest, None) is action.default:
                setattr(self.namespace, action.dest, self.convert(action, action.default))
        if missing:
            self.parser.error("the following arguments are required: " + ", ".join([str(m) for m in missing]))
        for group in self.parser._exclusive:
            if group.required and not [a for a in group._actions if a in self.given]:
                names = [_action_name(a) for a in group._actions if a.help != SUPPRESS]
                self.parser.error("one of the arguments " + " ".join(names) + " is required")
