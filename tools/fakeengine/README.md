# fakeengine

The prisma3d game scripts (`prisma3d-games`, read only) run frame by frame on an engine written in pure Python, under
CPython and zenpy, and the state of every script object is hashed every N frames. The two must print the same.

```
python3 -I tools/fakeengine/run.py                       # 19 games, 3000 frames, hashes every 100
python3 -I tools/fakeengine/run.py --zbc --frames 200    # each script inlined into a main compiled to .zbc
ZEN_GC_STRESS_EVERY=211 python3 -I tools/fakeengine/run.py --zen bin/zen --frames 100 --every 20 --strict-only --timeout 3600   # GC stress
python3 -I tools/fakeengine/run.py --own                  # the 8 games of games/, 20000 frames
python3 -I tools/fakeengine/run.py --session times --jobs 1 [--own]          # time of every frame (zen only)
python3 -I tools/fakeengine/run.py --session long --own --games fighting,cards --frames 1000000 --every 50000 --strict-only --timeout 28000
python3 -I tools/fakeengine/twins/run_twins.py --frames 20000               # strategy and city against Lua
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
| `games/` | eight whole games on the fake engine, one `class Game(Node)` each |
| `p3d_session.py`, `chaos_script.py` | frame timing, and the chaos of a long session (bursts of nodes, script reload, errors, deep recursion) |
| `twins/` | two of the games in Lua, run without the engine, with a checksum of the end state on both sides |

Where zenpy differs from CPython by design, CPython is made to do as zenpy does (`math` domain errors give `nan`,
`format("%.1f", x)` works, `sum` of floats without compensation, `math.dist`, non-ASCII in `json.dumps`). Two scripts are left out (`SKIP` in `run.py`): CPython rejects them and zenpy does not.
