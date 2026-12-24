"""Layered JSON configuration: defaults, files, environment and overrides, with checks."""
import copy
import json
import os
import shutil
import sys
import tempfile
from collections import ChainMap
from collections.abc import Mapping
from pathlib import Path

DEFAULTS = {
    "server": {"host": "localhost", "port": 8080, "tls": {"enabled": False, "versions": ["1.2", "1.3"]}},
    "paths": {"data": "./data", "cache": None},
    "users": ["admin"],
    "ratio": 0.5,
    "título": "Configuração",
}

SCHEMA = {
    "server.port": (int, lambda v: 0 < v < 65536),
    "server.host": (str, None),
    "server.tls.enabled": (bool, None),
    "ratio": ((int, float), lambda v: 0 <= v <= 1),
    "users": (list, lambda v: all(isinstance(u, str) for u in v)),
}


class ConfigError(ValueError):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__(f"{len(self.problems)} problem(s)")


def deep_merge(base, extra, path=()):
    """Merges `extra` into a copy of `base`; a list that starts with "+" is appended."""
    result = copy.deepcopy(base)
    for key, value in extra.items():
        here = path + (key,)
        old = result.get(key)
        if isinstance(value, Mapping) and isinstance(old, Mapping):
            result[key] = deep_merge(old, value, here)
        elif isinstance(value, list) and value[:1] == ["+"]:
            if not isinstance(old, list):
                raise ConfigError([f"{'.'.join(here)}: nothing to append to"])
            result[key] = old + value[1:]
        else:
            result[key] = copy.deepcopy(value)
    return result


def lookup(tree, dotted, default=...):
    node = tree
    for part in dotted.split("."):
        try:
            node = node[int(part)] if isinstance(node, list) else node[part]
        except (KeyError, IndexError, TypeError):
            if default is ...:
                raise KeyError(dotted) from None
            return default
    return node


def store(tree, dotted, value):
    *parents, last = dotted.split(".")
    for part in parents:
        tree = tree.setdefault(part, {})
    tree[last] = value


def flatten(tree, prefix=""):
    if isinstance(tree, dict):
        for key, value in tree.items():
            yield from flatten(value, f"{prefix}.{key}" if prefix else key)
    else:
        yield prefix, tree


def parse_override(text):
    key, sep, raw = text.partition("=")
    if not sep:
        raise ValueError(f"expected key=value, got {text!r}")
    try:
        return key.strip(), json.loads(raw)
    except json.JSONDecodeError:
        return key.strip(), raw


def from_environ(environ, prefix="APP_"):
    tree = {}
    for name in sorted(environ):
        if name.startswith(prefix):
            key, value = parse_override(name.removeprefix(prefix).lower().replace("__", ".") + "=" + environ[name])
            store(tree, key, value)
    return tree


def validate(tree):
    for dotted, (kind, check) in SCHEMA.items():
        value = lookup(tree, dotted, None)
        if value is None:
            yield f"{dotted}: missing"
        elif not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            names = " or ".join(k.__name__ for k in (kind if isinstance(kind, tuple) else (kind,)))
            yield f"{dotted}: expected {names}, got {type(value).__name__}"
        elif check and not check(value):
            yield f"{dotted}: bad value {value!r}"


def load(folder: Path, environ=os.environ, overrides=()):
    config = DEFAULTS
    for file in sorted(folder.glob("*.json")):
        try:
            layer = json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            raise ConfigError([f"{file.name}:{err.lineno}:{err.colno}: {err.msg}"]) from err
        print(f"  layer {file.stem} ({file.stat().st_size} bytes, {file.suffix})")
        config = deep_merge(config, layer)
    config = deep_merge(config, from_environ(environ))
    for text in overrides:
        store(config, *parse_override(text))
    problems = list(validate(config))
    if problems:
        raise ConfigError(problems)
    return config


def main():
    root = Path(tempfile.mkdtemp(prefix="conf-"))
    try:
        folder = root / "conf.d"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "10-site.json").write_text(json.dumps({"server": {"host": "example.org", "tls": {"enabled": True}}}, indent=2))
        with (folder / "20-users.json").open("w", encoding="utf-8") as out:
            json.dump({"users": ["+", "joão", "ana"], "paths": {"cache": "/var/cache"}}, out, ensure_ascii=False)
        (folder / "notes.txt").touch()
        print(sorted(p.name for p in folder.iterdir()), (folder / "nope").exists(), folder.is_dir())

        env = {"APP_SERVER__PORT": "9000", "HOME": "/root", "APP_RATIO": "1"}
        config = load(folder, env, ["paths.data=/srv", "server.tls.versions=[\"1.3\"]", "debug=true"])
        for key, value in flatten(config):
            print(f"{key:<22}{value!r}")
        print(lookup(config, "users.1"), lookup(config, "a.b", None), DEFAULTS["users"])
        print(json.dumps(config, sort_keys=True, separators=(",", ":"))[:96])
        print(json.dumps(config["server"], indent=4, sort_keys=True))
        view = ChainMap({"ratio": 0.9}, config)
        print(view["ratio"], view["debug"], len(view), "users" in view)

        for overrides in (["server.port=\"80\"", "ratio=7", "users=[1]"], ["server.port=true"], ["oops"]):
            try:
                load(folder, {}, overrides)
            except ConfigError as err:
                print(err, *err.problems, sep="\n   - ")
            except ValueError as err:
                print("ValueError:", err)
        (folder / "30-bad.json").write_text('{"a": 1,\n  "b": }')
        try:
            load(folder, {})
        except ConfigError as err:
            print(err.problems[0], type(err.__cause__).__name__)
        try:
            lookup(config, "x.y")
        except KeyError as err:
            print("KeyError", err)
        target = folder / ".." / "conf.d" / "10-site.json"
        print(target.resolve() == (folder / "10-site.json").resolve(), folder.joinpath("a", "b.tar.gz").suffixes, Path("a/b.txt").with_suffix(".md"), Path("a/b.txt").parent.as_posix())
    finally:
        shutil.rmtree(root)
    print(root.exists(), file=sys.stdout)


if __name__ == "__main__":
    main()
