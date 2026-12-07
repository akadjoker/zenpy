# fakeengine

The prisma3d game scripts (`prisma3d-games`, read only) run frame by frame on an engine written in pure Python, under
CPython and zenpy, and the state of every script object is hashed every N frames. The two must print the same.

```
python3 -I tools/fakeengine/run.py                       # 19 games, 3000 frames, hashes every 100
python3 -I tools/fakeengine/run.py --zbc --frames 200    # each script inlined into a main compiled to .zbc
python3 -I tools/fakeengine/run.py --zen bin/zen --frames 5 --every 5 --strict-only --timeout 2400   # GC stress
python3 -I tools/fakeengine/run.py --games prisma-fps --detail 100 --keep  # dump the state at frame 100
FAKEENGINE_TRACE=1 python3 -I tools/fakeengine/run.py --keep               # print each script error
```

Run it under the memory limit. Each case runs CPython, `zen --strict` and `zen`; the plain `zen` run (what the engine
uses) is only allowed to differ when CPython raised `KeyError`, `NameError` or `TypeError` in a script.

| file | what |
|------|------|
| `p3d_engine.py` | frame loop, input monkey, global functions, raycast world, state hashes |
| `hand_nodes.py` | the nodes with behaviour (tree, bodies, vehicles, areas, timers, animation) |
| `gen_api.py` | writes `p3d_nodes.py` and `p3d_constants.py` from prisma3d's `API.md` plus `hand_nodes.py` |
| `p3d_values.py`, `p3d_math.py`, `p3d_os.py`, `p3d_json.py` | values and the module names the scripts import |
| `run.py` | host side (CPython only): builds one main file per scene and compares |

Where zenpy differs from CPython by design, CPython is made to do as zenpy does (`math` domain errors give `nan`,
`format("%.1f", x)` works). Two scripts are left out (`SKIP` in `run.py`): CPython rejects them and zenpy does not.
