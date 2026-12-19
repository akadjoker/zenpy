# TheAlgorithms/Python as a gap hunt for zen

Source: https://github.com/TheAlgorithms/Python (MIT), cloned at
`/media/projectos/projects/cpp/engines/TheAlgorithms-Python` (commit 9059f70, 1608 `.py` files, outside this repo).

`run.py` runs each file under CPython and under `build-release/bin/zen`, one at a time (nice 19, 2 GB cap,
10 s timeout), and writes one TSV line per file: `RESULT  file  first error line`.

| RESULT | meaning |
|---|---|
| SKIP_REF | CPython itself failed (numpy, network, input, timeout): not usable as reference |
| SAME | same stdout and exit class |
| DIFF_OUT | both ran, stdout differs: **silent wrong value, worst class** |
| ZEN_FAIL | CPython ok, zen failed: the first error line is the gap |
| ZEN_TIMEOUT | zen slower than 10 s where CPython was not |

`--stubs` puts a do-nothing `doctest.py` and an empty `__future__.py` next to each file while it runs (CPython and zen alike).
Most files only define functions and run `doctest.testmod()` under `__main__`, so a plain run mostly shows
parse errors, missing modules and import problems. The next step is a second pass that also calls the
functions with the doctest examples (extracted with CPython, expected values from the docstrings).

Other sources, if this one runs dry:
- Rosetta Code Python tasks (many small programs with printed output)
- "Problem Solving with Algorithms and Data Structures using Python" (Miller/Ranum, free online book)
- `/media/projectos/projects/languages/pocketpy/tests` (89 files) and `.../benchmarks`
- CPython `Lib/test` is not installed here (only `/usr/lib/python3.12/test/__init__.py`)
