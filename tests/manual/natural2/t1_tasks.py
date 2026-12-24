#!/usr/bin/env python3
"""Command-line task tracker with JSON storage and undo."""
import json
import os
import sys
from datetime import date, timedelta

DB_FILE = "tasks_db.json"
PRIORITIES = {"low": 1, "medium": 2, "high": 3}


class TaskError(Exception):
    pass


class Random:
    def __init__(self, seed):
        self.state = seed

    def next(self, n):
        self.state = (self.state * 1103515245 + 12345) % (2 ** 31)
        return (self.state >> 16) % n


class Task:
    def __init__(self, tid, title, priority="medium", tags=None, done=False, due=None):
        self.tid = tid
        self.title = title
        self.priority = priority
        self.tags = tags or []
        self.done = done
        self.due = due

    def to_dict(self):
        return {
            "id": self.tid,
            "title": self.title,
            "priority": self.priority,
            "tags": self.tags,
            "done": self.done,
            "due": self.due,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(data["id"], data["title"], data["priority"],
                   list(data["tags"]), data["done"], data.get("due"))

    def __str__(self):
        mark = "x" if self.done else " "
        tags = ", ".join(sorted(self.tags)) if self.tags else "-"
        return f"[{mark}] #{self.tid:03d} {self.title:<20} {self.priority:>6} ({tags}) due={self.due}"


class Store:
    def __init__(self, path):
        self.path = path
        self.tasks = {}
        self.next_id = 1
        self.history = []
        if os.path.exists(path):
            self.load()

    def load(self):
        with open(self.path, "r") as f:
            data = json.load(f)
        self.next_id = data["next_id"]
        self.tasks = {t["id"]: Task.from_dict(t) for t in data["tasks"]}

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.snapshot(), f, indent=2, sort_keys=True)

    def snapshot(self):
        return {"next_id": self.next_id,
                "tasks": [t.to_dict() for _, t in sorted(self.tasks.items())]}

    def checkpoint(self):
        self.history.append(json.dumps(self.snapshot()))

    def undo(self):
        if not self.history:
            raise TaskError("nothing to undo")
        data = json.loads(self.history.pop())
        self.next_id = data["next_id"]
        self.tasks = {t["id"]: Task.from_dict(t) for t in data["tasks"]}
        self.save()

    def get(self, tid):
        try:
            if int(tid) not in self.tasks:
                raise KeyError(tid)
            return self.tasks[int(tid)]
        except KeyError:
            raise TaskError(f"no task with id {tid}") from None
        except ValueError as e:
            raise TaskError(f"bad id {tid!r}: {e}")

    def add(self, title, priority="medium", tags=(), due=None):
        if not title.strip():
            raise TaskError("empty title")
        if priority not in PRIORITIES:
            raise TaskError("unknown priority: %s (use %s)" % (priority, "/".join(PRIORITIES)))
        self.checkpoint()
        task = Task(self.next_id, title, priority, list(tags), due=due)
        self.tasks[task.tid] = task
        self.next_id += 1
        self.save()
        return task


def parse_args(args):
    positional = []
    options = {}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("--"):
            name, sep, value = arg[2:].partition("=")
            if not sep:
                if i + 1 < len(args) and not args[i + 1].startswith("--"):
                    value = args[i + 1]
                    i += 1
                else:
                    value = True
            options.setdefault(name, []).append(value)
        else:
            positional.append(arg)
        i += 1
    return positional, options


def cmd_add(store, pos, opts):
    title = " ".join(pos)
    priority = opts.get("priority", ["medium"])[-1]
    tags = opts.get("tag", [])
    due = None
    if "in" in opts:
        due = (date(2026, 3, 1) + timedelta(days=int(opts["in"][0]))).isoformat()
    task = store.add(title, priority, tags, due)
    print("added", task.tid, repr(task.title))


def cmd_done(store, pos, opts):
    for tid in pos:
        task = store.get(tid)
        store.checkpoint()
        task.done = True
        store.save()
        print(f"done: {task.title!r}")


def cmd_rm(store, pos, opts):
    for tid in pos:
        task = store.get(tid)
        store.checkpoint()
        del store.tasks[task.tid]
        store.save()
        print("removed {} ({})".format(task.tid, task.title))


def cmd_list(store, pos, opts):
    tasks = list(store.tasks.values())
    if "open" in opts:
        tasks = [t for t in tasks if not t.done]
    if "tag" in opts:
        wanted = set(opts["tag"])
        tasks = [t for t in tasks if wanted & set(t.tags)]
    key = opts.get("sort", ["id"])[0]
    if key == "priority":
        tasks.sort(key=lambda t: (-PRIORITIES[t.priority], t.tid))
    elif key == "title":
        tasks.sort(key=lambda t: t.title.lower())
    else:
        tasks.sort(key=lambda t: t.tid)
    if not tasks:
        print("(no tasks)")
    for t in tasks:
        print(t)


def cmd_undo(store, pos, opts):
    store.undo()
    print("undone; now", len(store.tasks), "task(s)")


def cmd_stats(store, pos, opts):
    total = len(store.tasks)
    done = sum(1 for t in store.tasks.values() if t.done)
    by_priority = {}
    for t in store.tasks.values():
        by_priority[t.priority] = by_priority.get(t.priority, 0) + 1
    all_tags = sorted({tag for t in store.tasks.values() for tag in t.tags})
    ratio = done / total if total else 0.0
    print(f"total={total} done={done} ratio={ratio:.1%}")
    print("by priority:", dict(sorted(by_priority.items())))
    print("tags:", all_tags)
    longest = max(store.tasks.values(), key=lambda t: len(t.title), default=None)
    print("longest title:", longest.title if longest else None)


COMMANDS = {
    "add": cmd_add,
    "done": cmd_done,
    "rm": cmd_rm,
    "list": cmd_list,
    "undo": cmd_undo,
    "stats": cmd_stats,
}


def run(store, line):
    args = line.split()
    if not args:
        return
    name, *rest = args
    print(f"$ {line}")
    handler = COMMANDS.get(name)
    if handler is None:
        print("unknown command: {0}; known: {1}".format(name, ", ".join(sorted(COMMANDS))), file=sys.stdout)
        return
    pos, opts = parse_args(rest)
    try:
        handler(store, pos, opts)
    except TaskError as err:
        print("error:", err)
    except Exception as err:
        print(f"unexpected {type(err).__name__}: {err}")


def main(argv):
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    store = Store(DB_FILE)
    script = [
        "add write report --priority high --tag work --in 3",
        "add buy milk --priority=low --tag home --tag errand",
        "add fix bike --tag home",
        "add call Alice --priority urgent",
        "list --sort priority",
        "done 1 9",
        "done abc",
        "rm 2",
        "list",
        "undo",
        "list --open --sort title",
        "list --tag home",
        "stats",
        "fly away",
        "undo",
        "undo",
        "undo",
        "undo",
        "undo",
        "undo",
        "undo",
        "list",
        "add",
    ]
    for line in script:
        run(store, line)

    rng = Random(42)
    words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta"]
    for _ in range(25):
        title = " ".join(words[rng.next(len(words))] for _ in range(1 + rng.next(3)))
        prio = ["low", "medium", "high"][rng.next(3)]
        store.add(title, prio, tags=[words[rng.next(3)]], due=None)
    for tid in list(store.tasks)[::3]:
        store.tasks[tid].done = True
    store.save()
    reloaded = Store(DB_FILE)
    run(reloaded, "stats")
    run(reloaded, "list --open --sort priority")
    with open(DB_FILE) as f:
        text = f.read()
    print(len(text.splitlines()), "lines in db")
    for line in text.splitlines()[:12]:
        print(line.rstrip())
    os.remove(DB_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
