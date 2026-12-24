#!/usr/bin/env python3
# What a zen binary weighs and what it costs to start. Used by the job "size" of cloud_check.yml.
#   size_report.py <name> <zen> <build folder>      measures, writes size-<name>.json and prints the largest objects and symbols
#   size_report.py --table size-*.json              one table of all; the first file is the base, the second the reference for the objects
import glob, json, os, re, subprocess, sys, tempfile, time

SCRIPTS = {"empty": "", "import": "import functools, datetime\n"}
SECTIONS = [".text", ".rodata", ".eh_frame", ".eh_frame_hdr", ".gcc_except_table", ".rela.dyn", ".data.rel.ro", ".dynsym", ".dynstr", ".gnu.hash"]


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace")


def sections(path):
    found = {}
    for line in run("readelf", "-SW", path).stdout.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+\S+\s+\S+\s+(\S+)", line)
        if m and m.group(2) != "NOBITS":
            name = re.sub(r"^\.(text|rodata|gcc_except_table|data\.rel\.ro)\..*", r".\1", m.group(1))
            found[name] = found.get(name, 0) + int(m.group(3), 16)
    return found


def measure(name, zen, build):
    out = {"name": name}
    stripped = tempfile.mktemp()
    run("strip", "-o", stripped, zen)
    out["stripped"] = os.path.getsize(stripped)
    out["sections"] = sections(stripped)
    out["objects"] = {}
    for obj in glob.glob(build + "/**/*.o", recursive=True):
        s = sections(obj)
        if "zen_static.dir" in obj or "/zen.dir/" in obj:
            out["objects"][os.path.basename(obj)[:-2]] = [s.get(".text", 0), sum(v for k, v in s.items() if k.startswith((".rodata", ".data"))),
                                                         s.get(".eh_frame", 0) + s.get(".gcc_except_table", 0)]
    out["symbols"] = []
    for line in run("nm", "-CS", "--size-sort", "-r", zen).stdout.splitlines()[:60]:
        parts = line.split(None, 3)
        out["symbols"].append([int(parts[1], 16), parts[3]])
    out["libraries"] = re.findall(r"NEEDED.*\[(.*?)\]", run("readelf", "-d", zen).stdout)
    out["start"] = {}
    for key, text in SCRIPTS.items():
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(text)
        if run(zen, f.name).returncode != 0:
            continue
        r = run("valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null", zen, f.name)
        m = re.search(r"I\s+refs:\s+([\d,]+)", r.stderr)
        times = []
        for _ in range(300):
            t = time.perf_counter()
            subprocess.run([zen, f.name], stdout=subprocess.DEVNULL)
            times.append(time.perf_counter() - t)
        times.sort()
        out["start"][key] = [int(m.group(1).replace(",", "")) if m else 0, times[len(times) // 10] * 1000]
    json.dump(out, open("size-%s.json" % name, "w"))
    print("stripped", out["stripped"], out["libraries"], out["start"])
    for size, symbol in out["symbols"]:
        print("%8d  %s" % (size, symbol[:150]))


def table(files):
    legs = [json.load(open(f)) for f in sorted(files)]
    base = legs[0]["stripped"]
    print("%-20s %9s %7s | %8s %8s %8s %8s %8s | %12s %6s | %12s %6s" % (
        "", "stripped", "vs base", ".text", ".rodata", "unwind", "relocs", "symbols", "instr empty", "ms", "instr import", "ms"))
    for leg in legs:
        s = leg["sections"]
        g = lambda *names: sum(s.get(n, 0) for n in names)
        start = leg["start"]
        print("%-20s %9d %+6.1f%% | %8d %8d %8d %8d %8d | %12d %6.2f | %12d %6.2f" % (
            leg["name"], leg["stripped"], (leg["stripped"] / base - 1) * 100, g(".text"), g(".rodata"),
            g(".eh_frame", ".eh_frame_hdr", ".gcc_except_table"), g(".rela.dyn", ".data.rel.ro"), g(".dynsym", ".dynstr", ".gnu.hash"),
            *start.get("empty", [0, 0]), *start.get("import", [0, 0])))
    names = sorted(set(n for leg in legs for n in leg["objects"]), key=lambda n: -sum(legs[1]["objects"].get(n, [0])))
    print("\ntext + data + unwind of each object file\n%-26s" % "", " ".join("%9s" % leg["name"][:9] for leg in legs))
    for n in names:
        print("%-26s" % n, " ".join("%9d" % sum(leg["objects"].get(n, [0])) for leg in legs))
    print("\nparts in %s\n%-26s %9s %9s %9s" % (legs[1]["name"], "", "text", "data", "unwind"))
    for n in names:
        print("%-26s %9d %9d %9d" % (n, *legs[1]["objects"].get(n, [0, 0, 0])))


if sys.argv[1] == "--table":
    table(sys.argv[2:])
else:
    measure(*sys.argv[1:4])
