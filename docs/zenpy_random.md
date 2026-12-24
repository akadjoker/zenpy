# Zen `random` Library Reference

`import random` gives the same numbers as Python's `random` module for the same seed.
A host registers it like any other module: `vm.register_lib(&zen_lib_random)` (the `zen`
command line does it already; `-DZEN_MODULE_RANDOM=OFF` leaves it out of the build).

```python
import random

random.seed(7)
print(random.random(), random.randint(1, 6))

rng = random.Random(7)                 # a generator of its own
print(rng.uniform(0.0, 1.0), rng.choice(["a", "b", "c"]))

from random import randint, shuffle
```

`random.Random(seed)` makes a generator with its own state. The module-level functions
(`random.random()`, `random.randint()`, ...) are the methods of one generator made when the
module is imported, seeded from the operating system; every VM has its own, so two VMs in two
threads never share one.

## Seeds

| Seed | Meaning |
|------|---------|
| `None` or no seed | the operating system's entropy |
| `int`, `bool` | the absolute value, cut into 32-bit words, least significant first |
| `float` | the hash of the float |
| `str` | the text followed by its SHA-512, read as one big-endian integer, as above |

## Functions (also methods of `Random`)

| Function | Notes |
|----------|-------|
| `seed(a=None)` | |
| `random()` | float in [0, 1), 53 bits |
| `getrandbits(k)` | `k` up to 64 |
| `randrange(stop)`, `randrange(start, stop, step=1)` | integers only |
| `randint(a, b)` | both ends included |
| `uniform(a, b)` | |
| `choice(seq)` | a list, a string, a range, or an object with `__len__` and `__getitem__` |
| `shuffle(x)` | a list, in place |
| `sample(population, k)` | as `choice`; a set or a dict is a `TypeError` |
| `choices(population, weights=None, *, cum_weights=None, k=1)` | |
| `gauss(mu=0.0, sigma=1.0)`, `normalvariate(mu, sigma)` | |
| `triangular(low=0.0, high=1.0, mode=None)`, `expovariate(lambd=1.0)` | |
| `getstate()`, `setstate(state)` | Python's layout `(3, 624 words + index, gauss_next)`, with lists for the tuples; a state saved by CPython (for example through JSON) gives the same numbers here, and the other way round |

Errors are the usual ones: `ValueError: empty range in randrange(5, 5)`,
`IndexError: Cannot choose from an empty sequence`.

## Origin

The algorithm and its use are those of Python 3.12, read in:

- `Modules/_randommodule.c`: the Mersenne Twister (`init_genrand`, `init_by_array`,
  `genrand_uint32`), `random()` as `genrand_res53`, `getrandbits`, and `seed()` keying the
  generator from the absolute value of an integer in 32-bit words.
- `Lib/random.py`: `_randbelow_with_getrandbits`, `randrange`, `randint`, `choice`,
  `shuffle`, `sample` (the pool method for small populations, the set method for large
  ones), `choices`, `uniform`, `gauss`, `normalvariate`, `triangular`, `expovariate`, and the
  SHA-512 step for string seeds.
- `Python/pyhash.c` (`_Py_HashDouble`): the hash of a float seed.

`builtin_random.cpp` is checked against the interpreter itself: the same seeds give the same
sequences for every function above.

`math.random()` is a different thing: a Zen extension (a float in [0, 1), or in a range) that
the older scripts use. It does not follow Python and is not seeded.
