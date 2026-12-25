# Zen `unittest` Library Reference

Written in zen (`libzen/stdlib/unittest.py`), with the assertions, the messages and the report of Python 3.12.

```python
import unittest

class TestSum(unittest.TestCase):
    def setUp(self):
        self.items = [1, 2, 3]

    def test_sum(self):
        self.assertEqual(sum(self.items), 6)

    def test_error(self):
        with self.assertRaises(ValueError):
            int("x")

if __name__ == "__main__":
    unittest.main()
```

`zen test_sum.py` runs every test; `zen test_sum.py -v TestSum.test_sum` one of them, with its name. Options: `-v`, `-q`,
`-f` (stop at the first failure), `-k text`. The program ends with 1 when a test fails and with 5 when there is none.

| | |
|---|---|
| `TestCase` | `setUp`, `tearDown`, `setUpClass`, `tearDownClass`, `addCleanup`, `subTest`, `skipTest`, `fail`, `id`, `shortDescription` |
| Assertions | `assertEqual`, `NotEqual`, `True`, `False`, `Is`, `IsNot`, `IsNone`, `IsNotNone`, `In`, `NotIn`, `IsInstance`, `NotIsInstance`, `Less`, `LessEqual`, `Greater`, `GreaterEqual`, `AlmostEqual`, `NotAlmostEqual`, `Regex`, `NotRegex`, `CountEqual`, `ListEqual`, `TupleEqual`, `SetEqual`, `DictEqual`, `SequenceEqual`, `MultiLineEqual`, `Raises`, `RaisesRegex`, `Warns`, `WarnsRegex` |
| Decorators | `skip`, `skipIf`, `skipUnless`, `expectedFailure` |
| Runner | `main`, `TestSuite`, `TestLoader`, `defaultTestLoader`, `TestResult`, `TextTestResult`, `TextTestRunner` |

Differences:

- `main()` runs every subclass of `TestCase` that the program has made, in the order of their names: also one that an
  imported file defines and the program does not name.
- The message of two lists, strings or dicts that differ has no line by line comparison, and the report has no `^^^^` line.
- An error in `setUpModule` or `tearDownModule` ends the program.
- Not there: `assertLogs`, `addTypeEqualityFunc`, `IsolatedAsyncioTestCase`, `unittest.mock`, `discover`.
