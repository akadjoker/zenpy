# Zen `itertools` Library Reference

Import with: `import itertools`

Written in zen (`libzen/stdlib/itertools.py`) with generators, so everything is lazy.

| Group | Functions |
|-------|-----------|
| endless | `count(start=0, step=1)`, `cycle(it)`, `repeat(x, times=None)` |
| over one input | `accumulate(it, func=None, initial=None)`, `batched(it, n)`, `compress(data, selectors)`, `dropwhile(pred, it)`, `filterfalse(pred, it)`, `groupby(it, key=None)`, `islice(it, stop)` / `islice(it, start, stop[, step])`, `pairwise(it)`, `starmap(f, it)`, `takewhile(pred, it)`, `tee(it, n=2)` |
| several inputs | `chain(*its)`, `chain.from_iterable(its)`, `zip_longest(*its, fillvalue=None)` |
| combinatorics | `product(*its, repeat=1)`, `permutations(it, r=None)`, `combinations(it, r)`, `combinations_with_replacement(it, r)` |

Where Python gives tuples (a `product` row, a `pairwise` pair, the result of `tee`), zen gives lists.

**Do not feed an endless or a lazy iterator to zen's own `map`, `filter`, `zip` or `enumerate` used as a value.** They
read all of their input at once, so `map(f, count())` runs out of memory and `zip(count(), xs)` outside a `for` does
not end. A `for` over `zip(...)` or `enumerate(...)` is lazy. Use `starmap`, `takewhile`, `islice` or a generator.

Other differences: a generator has no finalizer and stops at zen's limits (see `zenpy_python_compat.md`); counters are
64-bit; `chain(...)` is an object around a generator; strings are read byte by byte, as everywhere in zen.

Not implemented: the `strict` argument of `batched` (Python 3.13), pickling and `copy` of iterators.
