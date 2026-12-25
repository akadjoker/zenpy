# optparse: options, errors, help. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import sys, optparse
from optparse import OptionParser, OptionGroup, OptionValueError, make_option, SUPPRESS_HELP, SUPPRESS_USAGE
class P(OptionParser):
    def exit(self, status=0, msg=None):
        if msg: out(msg)
        sys.exit(status)
    def print_usage(self, file=None):
        out(self.get_usage())
    def print_help(self, file=None):
        out(self.format_help())
    def print_version(self, file=None):
        out(self.get_version())
def tail(option, opt, value, parser, *more, **kw):
    out("callback", opt, value, more, kw, parser.rargs, parser.largs)
    setattr(parser.values, option.dest or "cb", value)
def make(**kw):
    p = P(usage="usage: %prog [options] FILE", version="%prog 1.2", description="What %prog does, in a text that is long enough to need more than one line of the terminal.", epilog="The end.", prog="tool", **kw)
    p.add_option("-f", "--file", dest="filename", help="write report to FILE [default: %default]", metavar="FILE", default="out.txt")
    p.add_option("-q", "--quiet", action="store_false", dest="verbose", default=True, help="don't print status messages to stdout, not even the ones that are very important to read")
    p.add_option("-n", type="int", help="number")
    p.add_option("--ratio", type="float", default="0.5", help="a ratio (%default)")
    p.add_option("-c", "--color", choices=["red", "green"], default="red")
    p.add_option("-v", action="count", default=0, help="more")
    p.add_option("-I", action="append", dest="include", help="folders")
    p.add_option("--two", nargs=2, type="int")
    p.add_option("--const", action="store_const", const=42)
    p.add_option("--ac", action="append_const", const="z", dest="acs")
    p.add_option("--a-very-long-option-name", help="its help")
    p.add_option("--hidden", help=SUPPRESS_HELP, action="store_true")
    p.add_option("--cb", action="callback", callback=tail, type="string", callback_args=(1,), callback_kwargs={"k": 2})
    p.add_option("-x", action="callback", callback=tail)
    g = OptionGroup(p, "Dangerous Options", "Caution: use these options at your own risk.")
    g.add_option("-g", action="store_true", help="Group option.")
    p.add_option_group(g)
    p.set_defaults(extra="e")
    return p
def run(p, args):
    try:
        o, a = p.parse_args(args)
        out(o, a)
    except SystemExit as e:
        out("exit", e.code)
for args in ([], ["a", "b"], ["-f", "x", "y"], ["-fx", "--file=z"], ["--fil", "q"], ["-qvv", "-n3"], ["-n", "0x1F"], ["-n", "010"], ["-n", "0b11"], ["-n", "z"], ["--ratio=x"], ["--ratio", "2"],
    ["-c", "blue"], ["-cgreen"], ["-I", "a", "-Ib"], ["--two", "1", "2", "3"], ["--two", "1"], ["--two=1", "q"], ["--const", "--ac", "--ac"], ["--const=3"], ["--hid"], ["--c"], ["--nope"], ["-z"], ["-f"],
    ["--cb", "v", "r"], ["-x", "r"], ["--", "-q"], ["a", "--", "-q"], ["-g"], ["-", "-q"], ["-h"], ["--help"], ["--version"], ["-qh"]):
    out("#", args); run(make(), args)
p = make(); p.disable_interspersed_args(); run(p, ["-q", "a", "-g"])
out(p.get_option("-g"), p.has_option("--nope"), p.get_option_group("-g").title)
p.remove_option("-g"); run(p, ["-g"])
p = P(prog="t", option_list=[make_option("-a", "--all", action="store_true", dest="all", help="everything")]); p.print_help(); p.print_usage(); run(p, ["-a", "b"])
p = P(SUPPRESS_USAGE, add_help_option=False, formatter=optparse.IndentedHelpFormatter(max_help_position=50, width=100)); p.add_option("--some-long-option", help="h"); p.print_help()
p = P(prog="t", conflict_handler="resolve"); p.add_option("-h", dest="host", help="the host"); p.print_help(); run(p, ["-h", "me"]); run(p, ["--help"])
for bad in (lambda: p.add_option("x"), lambda: p.add_option("-xy"), lambda: p.add_option("-y", action="no"), lambda: p.add_option("-y", type="no"), lambda: p.add_option("-y", type="choice"), lambda: p.add_option("-y", nope=1),
    lambda: p.add_option("-y", action="store_true", type="int"), lambda: p.add_option("-y", action="callback"), lambda: p.add_option("-y", const=1), lambda: p.add_option("-y", action="store_true", nargs=1), lambda: OptionParser().add_option("-h")):
    try: bad(); out("ok")
    except Exception as e: out(type(e).__name__, e)
o, a = p.parse_args([]); out(o.host, a, o == {"host": None}, o.ensure_value("host", 3), str(o))
def check(option, opt, value, parser): raise OptionValueError("wrong")
p.add_option("-e", action="callback", callback=check, type=int); run(p, ["-e", "3"])

EXPECTED = r"""
# []
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['a', 'b']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['a', 'b']
# ['-f', 'x', 'y']
{'filename': 'x', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['y']
# ['-fx', '--file=z']
{'filename': 'z', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['--fil', 'q']
{'filename': 'q', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-qvv', '-n3']
{'filename': 'out.txt', 'verbose': False, 'n': 3, 'ratio': 0.5, 'color': 'red', 'v': 2, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-n', '0x1F']
{'filename': 'out.txt', 'verbose': True, 'n': 31, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-n', '010']
{'filename': 'out.txt', 'verbose': True, 'n': 8, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-n', '0b11']
{'filename': 'out.txt', 'verbose': True, 'n': 3, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-n', 'z']
Usage: tool [options] FILE

tool: error: option -n: invalid integer value: 'z'

exit 2
# ['--ratio=x']
Usage: tool [options] FILE

tool: error: option --ratio: invalid floating-point value: 'x'

exit 2
# ['--ratio', '2']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 2.0, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-c', 'blue']
Usage: tool [options] FILE

tool: error: option -c: invalid choice: 'blue' (choose from 'red', 'green')

exit 2
# ['-cgreen']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'green', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['-I', 'a', '-Ib']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': ['a', 'b'], 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['--two', '1', '2', '3']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': (1, 2), 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['3']
# ['--two', '1']
Usage: tool [options] FILE

tool: error: --two option requires 2 arguments

exit 2
# ['--two=1', 'q']
Usage: tool [options] FILE

tool: error: option --two: invalid integer value: 'q'

exit 2
# ['--const', '--ac', '--ac']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': 42, 'acs': ['z', 'z'], 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} []
# ['--const=3']
Usage: tool [options] FILE

tool: error: --const option does not take a value

exit 2
# ['--hid']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': True, 'cb': None, 'g': None, 'extra': 'e'} []
# ['--c']
Usage: tool [options] FILE

tool: error: ambiguous option: --c (--cb, --color, --const?)

exit 2
# ['--nope']
Usage: tool [options] FILE

tool: error: no such option: --nope

exit 2
# ['-z']
Usage: tool [options] FILE

tool: error: no such option: -z

exit 2
# ['-f']
Usage: tool [options] FILE

tool: error: -f option requires 1 argument

exit 2
# ['--cb', 'v', 'r']
callback --cb v (1,) {'k': 2} ['r'] []
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': 'v', 'g': None, 'extra': 'e'} ['r']
# ['-x', 'r']
callback -x None () {} ['r'] []
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['r']
# ['--', '-q']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['-q']
# ['a', '--', '-q']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['a', '-q']
# ['-g']
{'filename': 'out.txt', 'verbose': True, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': True, 'extra': 'e'} []
# ['-', '-q']
{'filename': 'out.txt', 'verbose': False, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['-']
# ['-h']
Usage: tool [options] FILE

What tool does, in a text that is long enough to need more than one line of
the terminal.

Options:
  --version             show program's version number and exit
  -h, --help            show this help message and exit
  -f FILE, --file=FILE  write report to FILE [default: out.txt]
  -q, --quiet           don't print status messages to stdout, not even the
                        ones that are very important to read
  -n N                  number
  --ratio=RATIO         a ratio (0.5)
  -c COLOR, --color=COLOR
  -v                    more
  -I INCLUDE            folders
  --two=TWO             
  --const               
  --ac                  
  --a-very-long-option-name=A_VERY_LONG_OPTION_NAME
                        its help
  --cb=CB               
  -x                    

  Dangerous Options:
    Caution: use these options at your own risk.

    -g                  Group option.

The end.

exit 0
# ['--help']
Usage: tool [options] FILE

What tool does, in a text that is long enough to need more than one line of
the terminal.

Options:
  --version             show program's version number and exit
  -h, --help            show this help message and exit
  -f FILE, --file=FILE  write report to FILE [default: out.txt]
  -q, --quiet           don't print status messages to stdout, not even the
                        ones that are very important to read
  -n N                  number
  --ratio=RATIO         a ratio (0.5)
  -c COLOR, --color=COLOR
  -v                    more
  -I INCLUDE            folders
  --two=TWO             
  --const               
  --ac                  
  --a-very-long-option-name=A_VERY_LONG_OPTION_NAME
                        its help
  --cb=CB               
  -x                    

  Dangerous Options:
    Caution: use these options at your own risk.

    -g                  Group option.

The end.

exit 0
# ['--version']
tool 1.2
exit 0
# ['-qh']
Usage: tool [options] FILE

What tool does, in a text that is long enough to need more than one line of
the terminal.

Options:
  --version             show program's version number and exit
  -h, --help            show this help message and exit
  -f FILE, --file=FILE  write report to FILE [default: out.txt]
  -q, --quiet           don't print status messages to stdout, not even the
                        ones that are very important to read
  -n N                  number
  --ratio=RATIO         a ratio (0.5)
  -c COLOR, --color=COLOR
  -v                    more
  -I INCLUDE            folders
  --two=TWO             
  --const               
  --ac                  
  --a-very-long-option-name=A_VERY_LONG_OPTION_NAME
                        its help
  --cb=CB               
  -x                    

  Dangerous Options:
    Caution: use these options at your own risk.

    -g                  Group option.

The end.

exit 0
{'filename': 'out.txt', 'verbose': False, 'n': None, 'ratio': 0.5, 'color': 'red', 'v': 0, 'include': None, 'two': None, 'const': None, 'acs': None, 'a_very_long_option_name': None, 'hidden': None, 'cb': None, 'g': None, 'extra': 'e'} ['a', '-g']
-g False Dangerous Options
Usage: tool [options] FILE

tool: error: no such option: -g

exit 2
Usage: t [options]

Options:
  -a, --all   everything
  -h, --help  show this help message and exit

Usage: t [options]

{'all': True} ['b']
Options:
  --some-long-option=SOME_LONG_OPTION  h

Usage: t [options]

Options:
  --help   show this help message and exit
  -h HOST  the host

{'host': 'me'} []
Usage: t [options]

Options:
  --help   show this help message and exit
  -h HOST  the host

exit 0
OptionError invalid option string 'x': must be at least two characters long
OptionError invalid long option string '-xy': must start with --, followed by non-dash
OptionError option -y: invalid action: 'no'
OptionError option -y: invalid option type: 'no'
OptionError option -y: must supply a list of choices for type 'choice'
OptionError option -y: invalid keyword arguments: nope
OptionError option -y: must not supply a type for action 'store_true'
OptionError option -y: callback not callable: None
OptionError option -y: 'const' must not be supplied for action 'store'
OptionError option -y: 'nargs' must not be supplied for action 'store_true'
OptionConflictError option -h: conflicting option string(s): -h
None [] True 3 {'host': 3}
Usage: t [options]

t: error: wrong

exit 2
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
