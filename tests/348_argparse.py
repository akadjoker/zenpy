# argparse: parsing, messages, usage and help. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import argparse


class Stopped(Exception):
    pass


class Parser(argparse.ArgumentParser):      # its messages come here instead of stderr
    def error(self, message):
        raise Stopped(self.format_usage() + "error: " + message)

    def exit(self, status=0, message=None):
        raise Stopped(f"exit {status}")

    def print_help(self, file=None):
        out(self.format_help())


def show(p, *lines):
    for line in lines:
        words = line if isinstance(line, list) else line.split()
        try:
            out(line, "->", p.parse_args(words))
        except Stopped as e:
            out(line, "->", e)


p = Parser(prog="tool", description="A tool that does   things with files and writes a lot of text so that the line wraps.", epilog="See the %(prog)s manual.")
p.add_argument("src", help="the source")
p.add_argument("dst", nargs="?", default="out", help="where to (default: %(default)s)")
p.add_argument("-n", "--count", type=int, default=3, metavar="N", help="how many")
p.add_argument("-f", "--force", action="store_true")
p.add_argument("--no-color", dest="color", action="store_false", help="plain")
p.add_argument("-l", "--level", choices=["low", "high"], default="low", help="the level, one of %(choices)s")
p.add_argument("-I", action="append", metavar="DIR", help="a folder; may be given many times, each time one more folder is searched for files")
p.add_argument("-v", "--verbose", action="count", default=0)
p.add_argument("--version", action="version", version="%(prog)s 1.2")
p.add_argument("--size", nargs=2, type=float, metavar=("W", "H"))
p.add_argument("--secret", help=argparse.SUPPRESS)
p.print_help()
show(p, "a", "a b -n 5 -f", "a -vvf -Ix -I y --size 1 2.5", "a --count=7 --level high --no-color", "a --level mid", "", "a b c", "-n x a",
     "a --size 1", "a -n", "a --lev high", "a --ver", "a --force=1", "a -fz", "a -vn4 b", "a -- -b", ["a", "-5"], "a --bogus x y")
p = Parser(prog="ex")
g = p.add_mutually_exclusive_group(required=True)
g.add_argument("--json", action="store_true")
g.add_argument("--xml", action="store_true")
g.add_argument("--out")
q = p.add_argument_group("extra", "Extra things")
q.add_argument("--deep", type=int, required=True, help="depth")
g = q.add_mutually_exclusive_group()
g.add_argument("-a", action="store_const", const=5, dest="z")
g.add_argument("-b", action="store_const", const=6, dest="z", help="six")
p.add_argument("files", nargs="*", type=str.upper)
p.print_help()
show(p, "--deep 1", "--json --deep 1 a b", "--json --xml --deep 1", "--out x --deep 4 -b", "--json", "--json --deep 1 -a -b")
p = Parser(prog="git", formatter_class=argparse.ArgumentDefaultsHelpFormatter)
p.add_argument("-C", default=".", help="folder")
s = p.add_subparsers(title="commands", dest="cmd", metavar="CMD", help="what to do")
a = s.add_parser("add", help="add files", aliases=["a"])
a.add_argument("path", nargs="+")
a.set_defaults(run="ADD")
c = s.add_parser("commit", help="commit", description="Commits.")
c.add_argument("-m", "--message", required=True, help="msg")
c.add_argument("--amend", action=argparse.BooleanOptionalAction, default=False, help="amend")
p.print_help()
c.print_help()
show(p, "add x y", "a x", "commit", "commit -m hi --no-amend", "-C /tmp commit -m x --amend", "push", "", "add", "add x --bad", "-h")
p = Parser(prog="r", formatter_class=argparse.RawDescriptionHelpFormatter, description="  one\n    two", argument_default=argparse.SUPPRESS)
p.add_argument("--x")
p.add_argument("cmd")
p.add_argument("rest", nargs=argparse.REMAINDER)
p.print_help()
show(p, "run --x 1 -y", "--x 2 go")
r, extra = Parser(prog="k").parse_known_args(["--foo", "1"]); out(r, extra)
class Up(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values.upper() + str(option_string))
p = Parser(prog="u")
p.add_argument("--up", action=Up)
p.add_argument("--e", action="extend", nargs="+", type=int)
def port(s):
    v = int(s)
    if v > 100:
        raise argparse.ArgumentTypeError(f"{v} is too big")
    return v
p.add_argument("--port", type=port, default="80")
show(p, "--up abc --e 1 2 --e 3 --port 7", "--port 700", "--port z", "")
out(argparse.Namespace(a=1) == argparse.Namespace(a=1), "a" in argparse.Namespace(a=1), vars(argparse.Namespace(b=2)))

EXPECTED = r"""
usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]

A tool that does things with files and writes a lot of text so that the line
wraps.

positional arguments:
  src                   the source
  dst                   where to (default: out)

options:
  -h, --help            show this help message and exit
  -n N, --count N       how many
  -f, --force
  --no-color            plain
  -l {low,high}, --level {low,high}
                        the level, one of low, high
  -I DIR                a folder; may be given many times, each time one more
                        folder is searched for files
  -v, --verbose
  --version             show program's version number and exit
  --size W H

See the tool manual.

a -> Namespace(src='a', dst='out', count=3, force=False, color=True, level='low', I=None, verbose=0, size=None, secret=None)
a b -n 5 -f -> Namespace(src='a', dst='b', count=5, force=True, color=True, level='low', I=None, verbose=0, size=None, secret=None)
a -vvf -Ix -I y --size 1 2.5 -> Namespace(src='a', dst='out', count=3, force=True, color=True, level='low', I=['x', 'y'], verbose=2, size=[1.0, 2.5], secret=None)
a --count=7 --level high --no-color -> Namespace(src='a', dst='out', count=7, force=False, color=False, level='high', I=None, verbose=0, size=None, secret=None)
a --level mid -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: argument -l/--level: invalid choice: 'mid' (choose from 'low', 'high')
 -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: the following arguments are required: src
a b c -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: unrecognized arguments: c
-n x a -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: argument -n/--count: invalid int value: 'x'
a --size 1 -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: argument --size: expected 2 arguments
a -n -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: argument -n/--count: expected one argument
a --lev high -> Namespace(src='a', dst='out', count=3, force=False, color=True, level='high', I=None, verbose=0, size=None, secret=None)
a --ver -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: ambiguous option: --ver could match --verbose, --version
a --force=1 -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: argument -f/--force: ignored explicit argument '1'
a -fz -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: unrecognized arguments: -z
a -vn4 b -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: unrecognized arguments: b
a -- -b -> Namespace(src='a', dst='-b', count=3, force=False, color=True, level='low', I=None, verbose=0, size=None, secret=None)
['a', '-5'] -> Namespace(src='a', dst='-5', count=3, force=False, color=True, level='low', I=None, verbose=0, size=None, secret=None)
a --bogus x y -> usage: tool [-h] [-n N] [-f] [--no-color] [-l {low,high}] [-I DIR] [-v]
            [--version] [--size W H]
            src [dst]
error: unrecognized arguments: --bogus x y
usage: ex [-h] (--json | --xml | --out OUT) --deep DEEP [-a | -b] [files ...]

positional arguments:
  files

options:
  -h, --help   show this help message and exit
  --json
  --xml
  --out OUT

extra:
  Extra things

  --deep DEEP  depth
  -a
  -b           six

--deep 1 -> usage: ex [-h] (--json | --xml | --out OUT) --deep DEEP [-a | -b] [files ...]
error: one of the arguments --json --xml --out is required
--json --deep 1 a b -> Namespace(json=True, xml=False, out=None, deep=1, z=None, files=['A', 'B'])
--json --xml --deep 1 -> usage: ex [-h] (--json | --xml | --out OUT) --deep DEEP [-a | -b] [files ...]
error: argument --xml: not allowed with argument --json
--out x --deep 4 -b -> Namespace(json=False, xml=False, out='x', deep=4, z=6, files=[])
--json -> usage: ex [-h] (--json | --xml | --out OUT) --deep DEEP [-a | -b] [files ...]
error: the following arguments are required: --deep
--json --deep 1 -a -b -> usage: ex [-h] (--json | --xml | --out OUT) --deep DEEP [-a | -b] [files ...]
error: argument -b: not allowed with argument -a
usage: git [-h] [-C C] CMD ...

options:
  -h, --help  show this help message and exit
  -C C        folder (default: .)

commands:
  CMD         what to do
    add (a)   add files
    commit    commit

usage: git commit [-h] -m MESSAGE [--amend | --no-amend]

Commits.

options:
  -h, --help            show this help message and exit
  -m MESSAGE, --message MESSAGE
                        msg
  --amend, --no-amend   amend

add x y -> Namespace(C='.', cmd='add', path=['x', 'y'], run='ADD')
a x -> Namespace(C='.', cmd='a', path=['x'], run='ADD')
commit -> usage: git commit [-h] -m MESSAGE [--amend | --no-amend]
error: the following arguments are required: -m/--message
commit -m hi --no-amend -> Namespace(C='.', cmd='commit', message='hi', amend=False)
-C /tmp commit -m x --amend -> Namespace(C='/tmp', cmd='commit', message='x', amend=True)
push -> usage: git [-h] [-C C] CMD ...
error: argument CMD: invalid choice: 'push' (choose from 'add', 'a', 'commit')
 -> Namespace(C='.', cmd=None)
add -> usage: git add [-h] path [path ...]
error: the following arguments are required: path
add x --bad -> usage: git [-h] [-C C] CMD ...
error: unrecognized arguments: --bad
usage: git [-h] [-C C] CMD ...

options:
  -h, --help  show this help message and exit
  -C C        folder (default: .)

commands:
  CMD         what to do
    add (a)   add files
    commit    commit

-h -> exit 0
usage: r [-h] [--x X] cmd ...

  one
    two

positional arguments:
  cmd
  rest

options:
  -h, --help  show this help message and exit
  --x X

run --x 1 -y -> Namespace(cmd='run', rest=['--x', '1', '-y'])
--x 2 go -> Namespace(x='2', cmd='go', rest=[])
Namespace() ['--foo', '1']
--up abc --e 1 2 --e 3 --port 7 -> Namespace(up='ABC--up', e=[1, 2, 3], port=7)
--port 700 -> usage: u [-h] [--up UP] [--e E [E ...]] [--port PORT]
error: argument --port: 700 is too big
--port z -> usage: u [-h] [--up UP] [--e E [E ...]] [--port PORT]
error: argument --port: invalid port value: 'z'
 -> Namespace(up=None, e=None, port=80)
True True {'b': 2}
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
