#!/bin/bash
# Checks C++ files for errors without building: compiler front end only, one file at a time, behind the machine's lock, in a memory group of its own.
#   tools/check_syntax.sh libzen/src/memory.cpp [...]     files that are not in the build yet use the flags of libzen/src/memory.cpp
#   TARGET=mingw tools/check_syntax.sh ...                or TARGET=wasm: the same with that compiler, for the code of another platform
cd "$(dirname "$0")/.." || exit 1
python3 - "$@" <<'P' || exit 1
import os, shlex, subprocess, sys
ref = "libzen/src/memory.cpp"
lines = subprocess.run(["ninja", "-C", "build-release", "-t", "compdb"], capture_output=True, text=True).stdout
import json
db = {os.path.realpath(os.path.join(e["directory"], e["file"])): e for e in json.loads(lines) if " -c " in e["command"] and "zen_debug.dir" not in e["command"]}  # zen_debug has another dispatch
bad = 0
for f in sys.argv[1:]:
    path = os.path.realpath(f)
    e = db.get(path) or db[os.path.realpath(ref)]
    a = shlex.split(e["command"]); out = []; skip = False
    for x in a:
        if skip: skip = False; continue
        if x in ("-o", "-MF", "-MT", "-MQ"): skip = True; continue
        if x in ("-c", "-MD", "-MMD") or x.startswith("-flto"): continue
        if os.path.realpath(os.path.join(e["directory"], x)) == os.path.realpath(os.path.join(e["directory"], e["file"])): continue
        out.append(x)
    target = os.environ.get("TARGET", "")
    if target:
        cxx = {"mingw": ["x86_64-w64-mingw32-g++"], "wasm": [os.path.expanduser("~/emsdk/upstream/emscripten/em++")]}[target]
        out = cxx + ["-std=c++17"] + [x for x in out[1:] if x[:2] in ("-I", "-D", "-W") and not x.startswith("-Wl")]
    cmd = [os.path.expanduser("~/.local/bin/build-turn"), "zenpy-check", "systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=1500M",
           "-p", "MemorySwapMax=0", "-p", "CPUQuota=100%"] + out + ["-Ilibzen/src", "-fsyntax-only", path]
    cmd[cmd.index("-Ilibzen/src")] = "-I" + os.path.realpath("libzen/src")
    r = subprocess.run(cmd, cwd=e["directory"])
    print(("ok   " if r.returncode == 0 else f"FAIL {r.returncode} ") + f, flush=True)
    bad += r.returncode != 0
sys.exit(bad != 0)
P
