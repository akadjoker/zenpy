# Zen `statistics` Library Reference

Import with: `import statistics`

Written in zen (`libzen/stdlib/statistics.py`). Needs `math`.

| Function | Description |
|----------|-------------|
| `mean(data)`, `fmean(data, weights=None)` | arithmetic mean |
| `median`, `median_low`, `median_high` | middle value |
| `mode`, `multimode` | most common value(s) |
| `variance`, `stdev` | of a sample |
| `pvariance`, `pstdev` | of a whole population |
| `quantiles(data, n=4, method="exclusive")` | cut points; also `"inclusive"` |
| `StatisticsError` | subclass of `ValueError`, for too little data |

`mean`, `variance` and their roots keep exact sums, so floats give the digits CPython gives. A whole result from
whole numbers is an int (`mean([1, 3])` is `2`).

Differences: no `Fraction` or `Decimal`; a whole result past 2**63 is a float; ints past 2**53 are rounded to floats first; squares of values beyond about
1e150 (or below 1e-150) lose precision or raise `OverflowError`.

Not implemented: `geometric_mean`, `harmonic_mean`, `median_grouped`, `covariance`, `correlation`,
`linear_regression`, `NormalDist`, `kde`, and the `xbar` / `mu` arguments (`NotImplementedError`).
