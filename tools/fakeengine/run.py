#!/usr/bin/env python3
# Runs the game scripts of prisma3d-games (read only) on the fake engine under CPython and zenpy and compares the
# state hashes. Host tool: CPython only. Run it under the memory limit of the task.
#   run.py [--games a,b] [--frames 3000] [--every 100] [--zen path] [--zbc] [--keep] [--detail frame] [--jobs 4]
import argparse, ast, concurrent.futures, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
GC_FACTOR = 2.0
CORPUS = os.environ.get("ZEN_GAME_CORPUS", "/media/projectos/projects/cpp/prisma3d-games")
# scripts left out of a game because CPython itself rejects them in a way zenpy does not report
SKIP = {("prisma-aranha", "espia"): "reads Heroi._estado, which never exists: AttributeError in CPython, None in zenpy (bugs.md 134)",
        ("prisma-tank", "_house_probe"): "reads the local `aim` before assigning it: UnboundLocalError in CPython, None in zenpy"}
ENGINE = ["p3d_values", "p3d_math", "p3d_constants", "p3d_nodes", "p3d_engine", "p3d_os", "p3d_json", "p3d_session"]


def engine_classes():
    src = open(os.path.join(HERE, "p3d_nodes.py")).read()
    return set(re.findall(r"^class (\w+)", src, re.M))


NODE_CLASSES = engine_classes()


def rewrite(src):
    for name in ("math", "os", "json"):
        src = re.sub(r"^(\s*)import %s\s*$" % name, r"\1import p3d_%s as %s" % (name, name), src, flags=re.M)
        src = re.sub(r"^(\s*)from %s import " % name, r"\1from p3d_%s import " % name, src, flags=re.M)
    return src


class Game:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        sdir = os.path.join(path, "assets", "scripts")
        self.sources = {f[:-3]: open(os.path.join(sdir, f), encoding="utf-8").read() for f in sorted(os.listdir(sdir)) if f.endswith(".py")}
        self.trees = {m: ast.parse(s) for m, s in self.sources.items()}
        self.scripts = {}  # module -> (class name, engine base, class variables)
        for module in self.sources:
            picked = self.pick(module)
            if picked and (self.name, module) not in SKIP:
                self.scripts[module] = picked
        self.scenes = {}
        self.main = None
        project = os.path.join(path, "projecto.json")
        listed = []
        if os.path.exists(project):
            data = json.load(open(project, encoding="utf-8"))
            listed = data.get("scenes", [])
            self.main = data.get("activeScene")
        sroot = os.path.join(path, "scenes")
        if os.path.isdir(sroot):
            for folder, _, files in os.walk(sroot):
                for f in sorted(files):
                    if f.endswith(".json"):
                        listed.append(os.path.relpath(os.path.join(folder, f), path))
        for rel in listed:
            full = os.path.join(path, rel)
            if rel not in self.scenes and os.path.isfile(full):
                data = json.load(open(full, encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("root"), dict):
                    self.scenes[rel] = data["root"]
        if self.main not in self.scenes:
            self.main = next(iter(self.scenes), None)

    def class_info(self, module, name, seen=()):
        """(engine base, class variables) of a class of a script module, or None."""
        tree = self.trees.get(module)
        if tree is None or (module, name) in seen:
            return None
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == name:
                own = [t.id for s in node.body if isinstance(s, (ast.Assign, ast.AnnAssign))
                       for t in (s.targets if isinstance(s, ast.Assign) else [s.target]) if isinstance(t, ast.Name)]
                for base in node.bases:
                    base = ast.unparse(base)
                    if base in NODE_CLASSES:
                        return base, own
                    up = self.class_info(module, base, seen + ((module, name),))
                    if up:
                        return up[0], up[1] + own
                return None
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and any((a.asname or a.name) == name for a in node.names):
                return self.class_info(node.module, name, seen + ((module, name),))
        return None

    def pick(self, module):
        found = []
        for node in self.trees[module].body:
            if isinstance(node, ast.ClassDef):
                info = self.class_info(module, node.name)
                if info:
                    found.append((node.name, info[0], sorted(set(info[1]))))
        like = [f for f in found if f[0].lower() == module.replace("_", "").lower()]
        return (like or found or [None])[0]

    def attached(self, scene, seen=None):
        """modules a scene attaches, following scene instances"""
        out, seen = set(), seen or set()

        def walk(node):
            script = node.get("properties", {}).get("script", "")
            if script:
                out.add(os.path.basename(script)[:-3])
            source = node.get("instance", "")
            if source in self.scenes and source not in seen:
                seen.add(source)
                walk(self.scenes[source])
            for child in node.get("children", []):
                walk(child)

        walk(self.scenes[scene])
        return out

    def runs(self):
        """[(label, main scene, modules to add as extra nodes)]"""
        if self.main is None:
            return [("none", "", sorted(self.scripts))]
        plan, covered = [(self.main, set(self.attached(self.main)))], set(self.attached(self.main))
        rest = [s for s in self.scenes if s != self.main]
        while True:
            best = max(rest, key=lambda s: len((self.attached(s) & set(self.scripts)) - covered), default=None)
            if best is None or not (self.attached(best) & set(self.scripts)) - covered:
                break
            covered |= self.attached(best)
            plan.append((best, self.attached(best)))
            rest.remove(best)
        extra = sorted(set(self.scripts) - covered)
        return [(os.path.basename(s).split(".")[0], s, extra if i == 0 else []) for i, (s, _) in enumerate(plan)]

    def driver(self, main_scene, extra, frames, every, detail, inline=None, session="", with_gc=False, gc_floor=0):
        head = ["import p3d_math as math", "from p3d_constants import *", "from p3d_values import *",
                "from p3d_nodes import *", "from p3d_engine import *", "import p3d_json", "import p3d_constants",
                "import p3d_values", "import p3d_nodes", "import p3d_engine", "try:", "    import builtins",
                "    for m in [p3d_constants, p3d_values, p3d_nodes, p3d_engine]:", "        for n in dir(m):",
                "            if not n.startswith('__'):", "                setattr(builtins, n, getattr(m, n))",
                "    builtins.math = math", "except ImportError:", "    pass"]
        modules = sorted(self.scripts)
        head += ["import %s" % m for m in modules if m != inline]
        body = [rewrite(self.sources[inline])] if inline else []
        tail = ["SCRIPTS = {}", "SCRIPT_VARS = {}"]
        for m in modules:
            cls, base, variables = self.scripts[m]
            ref = cls if m == inline else "%s.%s" % (m, cls)
            for key in ("assets/scripts/%s.py" % m, "scripts/%s.py" % m):
                tail.append("SCRIPTS['%s'] = %s" % (key, ref))
                tail.append("SCRIPT_VARS['%s'] = %r" % (key, variables))
        tail.append("SCENES = p3d_json.parse(%r)" % json.dumps(self.scenes, separators=(",", ":")))
        items = [["assets/scripts/%s.py" % m, self.scripts[m][1], m] for m in extra]
        if os.environ.get("FAKEENGINE_TRACE"):
            tail.append("W.trace = True")
        game = "SCRIPTS, SCRIPT_VARS, SCENES, %r, %r" % (main_scene, items)
        if session == "times":
            tail.append("import p3d_session")
            if gc_floor or GC_FACTOR != 2.0:
                tail.append("gc_tune(%d, %r)" % ((gc_floor or 4) << 20, GC_FACTOR))
            tail.append("p3d_session.run_timed(%s, %d, %r)" % (game, frames, with_gc))
        elif session == "long":
            tail.append("import p3d_session")
            tail.append("def load_chaos(n):")
            for n in range(10):
                tail += ["    if n == %d:" % n, "        import chaos_v%d" % n, "        return chaos_v%d" % n]
            tail.append("p3d_session.run_long(%s, %d, %d, load_chaos)" % (game, frames, every))
        else:
            tail.append("run_game(%s, %d, %d, %d)" % (game, frames, every, detail))
        return "\n".join(head + body + tail) + "\n"

    def prepare(self, work):
        for name in ENGINE:
            os.symlink(os.path.join(HERE, name + ".py"), os.path.join(work, name + ".py"))
        for module, src in self.sources.items():
            with open(os.path.join(work, module + ".py"), "w", encoding="utf-8") as f:
                f.write(rewrite(src))


def execute(cmd, cwd, timeout):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0",
                                                              ASAN_OPTIONS="detect_leaks=0"))
    except subprocess.TimeoutExpired:
        return -9, "", "timeout after %ds" % timeout
    return r.returncode, r.stdout, r.stderr


def normalised(text):
    """what differs between the two interpreters without being a difference: object reprs, and UnboundLocalError,
    which zenpy does not have (bugs.md, left by design)"""
    text = re.sub(r"^[TM] .*\n", "", text, flags=re.M)
    text = re.sub(r"<(?:\w+\.)*(\w+) object at 0x[0-9a-f]+>", r"<\1 object>", text)
    return re.sub(r"^(E .* )UnboundLocalError$", r"\1AttributeError", text, flags=re.M)


def first_difference(a, b):
    x, y = a.splitlines(), b.splitlines()
    for i in range(max(len(x), len(y))):
        if i >= len(x) or i >= len(y) or x[i] != y[i]:
            return "line %d\n      cpython: %s\n      zen:     %s" % (i + 1, x[i][:200] if i < len(x) else "<end>",
                                                                     y[i][:200] if i < len(y) else "<end>")
    return "same"


def lenient_excuse(out_py):
    """without --strict, a missing key reads as None, an unknown name too, and `1 + 'a'` goes on"""
    return re.search(r"^E .* (KeyError|NameError|TypeError)$", out_py, re.M) is not None


def compare(game, work, label, text, args, zbc):
    main = "main_%s.py" % label
    with open(os.path.join(work, main), "w", encoding="utf-8") as f:
        f.write(text)
    rc_py, out_py, err_py = execute([sys.executable, main], work, args.timeout)
    target = main
    if zbc:
        target = main + ".zbc"
        rc, _, err = execute([args.zen, "--dump", target, main], work, args.timeout)
        if rc != 0:
            return {"label": label, "bad": "--dump failed: " + err[:600], "py": out_py}
    bad = ""
    if rc_py != 0:
        bad = "cpython rc=%d: %s" % (rc_py, err_py.strip()[-700:])
    # the comparison is against --strict; the plain run, which is what the engine uses, may only leave it
    # where a script already raised an error that the plain mode does not raise
    for strict in (["--strict"],) if args.strict_only else (["--strict"], []):
        if bad or (not strict and lenient_excuse(out_py)):
            break
        rc_zen, out_zen, err_zen = execute([args.zen] + strict + [target], work, args.timeout)
        mode = "zen " + " ".join(strict)
        if rc_zen != 0:
            bad = "%s rc=%d: %s" % (mode, rc_zen, (err_zen or out_zen).strip()[-900:])
        elif normalised(out_py) != normalised(out_zen):
            bad = "%s differs at %s" % (mode, first_difference(normalised(out_py), normalised(out_zen)))
        if args.session == "long" and strict:
            print("\n".join("    %s %s" % (game.name, line) for line in out_zen.splitlines() if line.startswith(("M ", "K "))),
                  flush=True)
    return {"label": label, "bad": bad, "py": out_py}


def frame_times(game, work, label, scene, extra, args):
    """median, p99 and worst frame after the warm-up, and which of the stutters ran the collector. A frame does the
    same work every run, so the smaller of two timings drops what the machine did in the middle of one of them"""
    out = {}
    for run, with_gc in enumerate((False, False, True)):
        main = "main_%s_%d.py" % (label, run)
        with open(os.path.join(work, main), "w", encoding="utf-8") as f:
            f.write(game.driver(scene, extra, args.frames, args.every, 0, session="times", with_gc=with_gc, gc_floor=args.gc_floor))
        rc, text, err = execute([args.zen, main], work, args.timeout)
        if rc != 0:
            return {"label": label, "bad": "zen rc=%d: %s" % (rc, (err or text).strip()[-600:]), "py": ""}
        for line in text.splitlines():
            key, _, rest = line.partition(" ")
            if key == "TIMES" and run == 1:
                out["TIMES0"] = [min(a, int(b)) for a, b in zip(out["TIMES0"], rest.split())]
            elif key in ("TIMES", "MARKS", "HEAP"):
                out[key + str(int(with_gc))] = [int(v) for v in rest.split()]
    warm = min(max(100, args.frames // 20), args.frames // 2)
    times = out["TIMES0"][warm:]
    marks = out["MARKS1"][warm:]
    order = sorted(times)
    median = order[len(order) // 2]
    slow = [i for i, t in enumerate(times) if t > 3 * median]
    budget = sum(1 for t in times if t > 16667)
    # the marking run allocates for its own counting, so its collections fall on other frames: attribute within it
    marked = out["TIMES1"][warm:]
    middle = sorted(marked)[len(marked) // 2]
    slow_marked = [i for i, t in enumerate(marked) if t > 3 * middle]
    collected = [t for t, m in zip(marked, marks) if m]
    most = max(marks) if marks else 0
    worst = max(range(len(times)), key=lambda i: times[i])
    row = ("median %8.3f  p99 %8.3f  worst %8.3f ms  over 16.7 ms %5d  stutters %5d | marking run: %5d stutters, %5d with GC;"
           " GC frames %5d (median %8.3f ms, up to %3d collections in one)  worst at %6d  heap %6d kB" % (
               median / 1000, order[len(order) * 99 // 100] / 1000, order[-1] / 1000, budget, len(slow),
               len(slow_marked), sum(1 for i in slow_marked if marks[i]), len(collected),
               sorted(collected)[len(collected) // 2] / 1000 if collected else 0.0, most, worst + warm,
               out["HEAP1"][0] // 1024))
    return {"label": label, "bad": "", "py": "", "row": row, "slow": [i + warm for i in slow],
            "times": out["TIMES0"], "marked": out["TIMES1"], "marks": out["MARKS1"]}


class OwnGame(Game):
    """one of games/*.py: a `class Game(Node)` alone in a scene"""

    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)[:-3]
        self.sources = {self.name: open(path, encoding="utf-8").read()}
        self.trees = {m: ast.parse(s) for m, s in self.sources.items()}
        base, variables = self.class_info(self.name, "Game")
        self.scripts = {self.name: ("Game", base, sorted(set(variables)))}
        script = "assets/scripts/%s.py" % self.name
        self.main = "main"
        self.scenes = {"main": {"class": "Node", "name": "Root", "children": [
            {"class": base, "name": "Game", "properties": {"script": script}}]}}


def run_one(path, args):
    game = OwnGame(path) if args.own else Game(path)
    work = tempfile.mkdtemp(prefix="fakeengine_%s_" % game.name)
    game.prepare(work)
    results = []
    if args.session == "times":
        for label, scene, extra in game.runs():
            results.append(frame_times(game, work, label, scene, extra, args))
    elif args.session == "long":
        source = open(os.path.join(HERE, "chaos_script.py"), encoding="utf-8").read()
        for n in range(10):
            with open(os.path.join(work, "chaos_v%d.py" % n), "w", encoding="utf-8") as f:
                f.write(source)
        for label, scene, extra in game.runs():
            text = game.driver(scene, extra, args.frames, args.every, 0, session="long")
            results.append(compare(game, work, label, text, args, False))
    elif args.zbc:
        main_scene = game.main or ""
        for module in sorted(game.scripts):
            text = game.driver(main_scene, [module], args.frames, args.every, args.detail, inline=module)
            results.append(compare(game, work, "zbc_" + module, text, args, True))
    else:
        for label, scene, extra in game.runs():
            text = game.driver(scene, extra, args.frames, args.every, args.detail)
            results.append(compare(game, work, label, text, args, False))
    if args.keep or any(r["bad"] for r in results):
        kept = work
    else:
        shutil.rmtree(work)
        kept = ""
    return game, results, kept


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="")
    ap.add_argument("--own", action="store_true", help="the games in games/ (20000 frames, hashes every 1000)")
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--every", type=int, default=0)
    ap.add_argument("--detail", type=int, default=0)
    ap.add_argument("--zen", default=os.path.join(ROOT, "build_release", "bin", "zen"))
    ap.add_argument("--zbc", action="store_true")
    ap.add_argument("--strict-only", action="store_true", help="skip the plain zen run (for the slow GC stress build)")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--gc-floor", type=int, default=0, help="with --session times: gc_tune() to this many MB first")
    ap.add_argument("--gc-factor", type=float, default=2.0, help="with --session times: the next collection at live * this")
    ap.add_argument("--session", choices=["times", "long"], default="", help="section 3: frame times, or long runs with chaos")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--errors", action="store_true", help="list the script errors CPython itself raised")
    args = ap.parse_args()
    args.zen = os.path.abspath(args.zen)
    global GC_FACTOR
    GC_FACTOR = args.gc_factor
    args.frames = args.frames or (20000 if args.own else 3000)
    args.every = args.every or (1000 if args.own else 100)
    paths = [os.path.join(CORPUS, g) for g in sorted(os.listdir(CORPUS))
             if os.path.isdir(os.path.join(CORPUS, g, "assets", "scripts"))
             and any(f.endswith(".py") for f in os.listdir(os.path.join(CORPUS, g, "assets", "scripts")))]
    if args.own:
        paths = [os.path.join(HERE, "games", f) for f in sorted(os.listdir(os.path.join(HERE, "games"))) if f.endswith(".py")]
    if args.games:
        paths = [p for p in paths if os.path.basename(p).replace(".py", "") in args.games.split(",")]
    total = failed = scripts = scripted = 0
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for game, results, kept in pool.map(lambda p: run_one(p, args), paths):
            bad = [r for r in results if r["bad"]]
            classes = {line.split()[3] for r in results for line in r["py"].splitlines() if line.startswith("S ")}
            errors = sorted({" ".join(line.split()[2:]) for r in results for line in r["py"].splitlines() if line.startswith("E ")})
            total += len(results)
            failed += len(bad)
            scripts += len(game.sources)
            scripted += len(game.scripts)
            print("%-20s scripts %2d (classes run %2d/%2d)  runs %2d  script errors %3d  %s" % (
                game.name, len(game.sources), len(classes), len(game.scripts), len(results), len(errors),
                "ok" if not bad else "FAIL %d  (%s)" % (len(bad), kept)), flush=True)
            for r in results:
                if r.get("row"):
                    print("    %-14s %s" % (r["label"], r["row"]), flush=True)
                    if args.keep:
                        name = os.path.join(kept, "frames_%s.txt" % r["label"])
                        with open(name, "w", encoding="utf-8") as f:
                            f.write("".join("%d %d %d %d\n" % (i, *row)
                                            for i, row in enumerate(zip(r["times"], r["marked"], r["marks"]))))
            for r in bad[:4]:
                print("    %s: %s" % (r["label"], r["bad"]), flush=True)
            if args.errors:
                for e in errors:
                    print("    cpython: " + e)
    print("fakeengine: %d games, %d scripts (%d with a node class), %d runs, %d failed" % (len(paths), scripts, scripted, total, failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
