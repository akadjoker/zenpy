# Zen `fractions` Library Reference

`from fractions import Fraction`: Python's rational numbers, written in zen (`libzen/stdlib/fractions.py`), from integers, strings
(`"3/4"`, `"-1.25"`, `"1e3"`), floats and other fractions, with the arithmetic, the comparisons, `round`, `math.floor`,
`math.ceil` and `limit_denominator`.

The numerator and the denominator are 64-bit integers: past that an operation is an `OverflowError`, where Python goes on.
