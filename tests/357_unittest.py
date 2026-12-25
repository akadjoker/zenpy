# unittest: assertions and their texts, fixtures, skips, sub-tests, the runner. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import unittest
import warnings
from unittest import TestCase, skip

log = []

class Alpha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = 5
        log.append("up class")

    @classmethod
    def tearDownClass(cls):
        log.append("down class")

    def setUp(self):
        self.items = [1, 2]
        self.addCleanup(log.append, "cleanup " + self._testMethodName)

    def tearDown(self):
        log.append("tear " + self._testMethodName)

    def test_equal(self):
        """Two equal lists."""
        self.assertEqual(self.items, [1, 2])
        self.assertEqual(self.shared, 5)

    def test_bad(self):
        self.assertEqual(self.shared, 6, "numbers")

    def test_error(self):
        raise KeyError("x")

    def test_sub(self):
        for i in range(4):
            with self.subTest(i=i):
                self.assertNotEqual(i % 3, 0)
            with self.subTest("msg", i=i): pass

    def test_skip(self):
        self.skipTest("later")

    @skip("never")
    def test_never(self): pass

    @unittest.skipIf(True, "cond")
    def test_cond(self): pass

    @unittest.skipUnless(True, "cond")
    def test_cond2(self): pass

    @unittest.expectedFailure
    def test_expected(self): self.fail("yes")

    @unittest.expectedFailure
    def test_unexpected(self): pass

@unittest.skip("whole class")
class Beta(TestCase):
    def test_1(self): pass

def setUpModule():
    log.append("module up")

def tearDownModule():
    log.append("module down")

class Gamma(TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("no class")
    def test_1(self): pass

class Texts(TestCase):
    def check(self, f, *a, **k):
        try:
            f(*a, **k)
        except AssertionError as e:
            out(f.__name__, "|", e)
        else:
            out(f.__name__, "ok")
    def test_texts(self):
        c = self.check
        c(self.assertEqual, 1, 2)
        c(self.assertEqual, 1, 2, "why")
        c(self.assertEqual, 1, 1.0)
        c(self.assertEqual, 1, "1")
        c(self.assertNotEqual, 1, 1)
        c(self.assertTrue, [])
        c(self.assertTrue, 0, "zero")
        c(self.assertFalse, "a")
        c(self.assertIs, 1, 2)
        c(self.assertIsNot, None, None)
        c(self.assertIsNone, 3)
        c(self.assertIsNotNone, None)
        c(self.assertIn, 3, [1])
        c(self.assertIn, 1, [1])
        c(self.assertNotIn, "a", "abc")
        c(self.assertIsInstance, 3, str)
        c(self.assertIsInstance, 3, (str, int))
        c(self.assertNotIsInstance, 3, int)
        c(self.assertLess, 2, 1)
        c(self.assertLessEqual, 2, 1)
        c(self.assertGreater, 1, 1)
        c(self.assertGreaterEqual, 0, 1)
        c(self.assertAlmostEqual, 1.0, 1.00000001)
        c(self.assertAlmostEqual, 1.0, 1.1)
        c(self.assertAlmostEqual, 1.0, 1.1, places=1)
        c(self.assertAlmostEqual, 1.0, 1.5, delta=0.25)
        c(self.assertAlmostEqual, 1.0, 1.5, delta=0.5)
        c(self.assertNotAlmostEqual, 1.0, 1.0)
        c(self.assertNotAlmostEqual, 1.0, 1.5, delta=0.5)
        c(self.assertNotAlmostEqual, 1.0, 1.5)
        c(self.assertRegex, "hello", r"l+o$")
        c(self.assertRegex, "hello", r"^x")
        c(self.assertNotRegex, "hello", r"l+")
        c(self.assertCountEqual, [1, 2, 2], [2, 1, 2])
        c(self.assertCountEqual, [1, 2, 2], [2, 1])
        c(self.assertSetEqual, {1, 2}, {2, 3})
        c(self.assertRaises, ValueError, int, "3")
        c(self.assertRaises, ValueError, int, "x")
        c(self.assertRaises, (ValueError, KeyError), int, "x")
        c(self.assertRaisesRegex, ValueError, "invalid", int, "x")
        c(self.assertRaisesRegex, ValueError, "zzz", lambda: float("x"))
        c(self.fail, "said")
        c(self.fail)
        with self.assertRaises(ZeroDivisionError) as cm:
            1 // 0
        out(type(cm.exception).__name__)
        try:
            with self.assertRaises(ValueError):
                pass
        except AssertionError as e:
            out(e)
        try:
            with self.assertRaises(ValueError):
                {}["k"]
        except KeyError as e:
            out("passes", e)
        for a, b in (([1, 2], [1, 3]), ((1,), (1, 2, 3)), ([5, 6, 7], [5])):
            try:
                self.assertEqual(a, b)
            except AssertionError as e:
                out(str(e).split("\n\n- ")[0])
        with self.assertWarns(UserWarning) as cm:
            warnings.warn("old thing")
        out(cm.warning, type(cm.warning).__name__)
        with self.assertWarnsRegex(DeprecationWarning, "f[0-9]"):
            warnings.warn("other")
            warnings.warn("f1", DeprecationWarning)
        self.assertWarns(UserWarning, warnings.warn, "x")
        for kind, pattern in ((DeprecationWarning, None), (UserWarning, "^z")):
            try:
                with self.assertWarnsRegex(kind, pattern) if pattern else self.assertWarns(kind):
                    warnings.warn("abc")
            except AssertionError as e:
                out(e)
        self.assertListEqual([1], [1]); self.assertDictEqual({1: 2}, {1: 2}); self.assertTupleEqual((), ())
        self.assertMultiLineEqual("a", "a"); self.assertSequenceEqual([1], (1,))
        out(self.id(), self, repr(self), self.shortDescription())

class Stream:
    def __init__(self): self.parts = []
    def write(self, t): self.parts.append(t)
    def flush(self): pass


for v in (0, 1, 2):
    stream = Stream()
    r = unittest.main(argv=["x"], exit=False, testRunner=unittest.TextTestRunner(stream, verbosity=v)).result
    for line in "".join(stream.parts).split("\n"):
        if line and not line.startswith(" ") and not line.startswith("Traceback"):
            out(line.split(" in 0.")[0])
    out(r.testsRun, len(r.errors), len(r.failures), r.wasSuccessful())
out(log)
s = unittest.TestSuite()
s.addTest(Alpha("test_equal"))
s.addTests(unittest.TestLoader().loadTestsFromTestCase(Alpha))
out(s.countTestCases(), unittest.defaultTestLoader.getTestCaseNames(Alpha))
for args in (["Alpha.test_equal", "Texts"], ["-k", "never", "-k", "equal"], ["Alpha.test_bad"], ["-k", "nothing"]):
    stream = Stream()
    try:
        unittest.main(argv=["x"] + args, testRunner=unittest.TextTestRunner(stream, verbosity=2, descriptions=False))
    except SystemExit as e:
        out(args, e.code, "".join(stream.parts).split("Traceback")[0].split(" in 0.")[0])

EXPECTED = r"""
assertEqual | 1 != 2
assertEqual | 1 != 2 : why
assertEqual ok
assertEqual | 1 != '1'
assertNotEqual | 1 == 1
assertTrue | [] is not true
assertTrue | 0 is not true : zero
assertFalse | 'a' is not false
assertIs | 1 is not 2
assertIsNot | unexpectedly identical: None
assertIsNone | 3 is not None
assertIsNotNone | unexpectedly None
assertIn | 3 not found in [1]
assertIn ok
assertNotIn | 'a' unexpectedly found in 'abc'
assertIsInstance | 3 is not an instance of <class 'str'>
assertIsInstance ok
assertNotIsInstance | 3 is an instance of <class 'int'>
assertLess | 2 not less than 1
assertLessEqual | 2 not less than or equal to 1
assertGreater | 1 not greater than 1
assertGreaterEqual | 0 not greater than or equal to 1
assertAlmostEqual ok
assertAlmostEqual | 1.0 != 1.1 within 7 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.1 within 1 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.5 within 0.25 delta (0.5 difference)
assertAlmostEqual ok
assertNotAlmostEqual | 1.0 == 1.0 within 7 places
assertNotAlmostEqual | 1.0 == 1.5 within 0.5 delta (0.5 difference)
assertNotAlmostEqual ok
assertRegex ok
assertRegex | Regex didn't match: '^x' not found in 'hello'
assertNotRegex | Regex matched: 'll' matches 'l+' in 'hello'
assertCountEqual ok
assertCountEqual | Element counts were not equal:
First has 2, Second has 1:  2
assertSetEqual | Items in the first set but not the second:
1
Items in the second set but not the first:
3
assertRaises | ValueError not raised by int
assertRaises ok
assertRaises ok
assertRaisesRegex ok
assertRaisesRegex | "zzz" does not match "could not convert string to float: 'x'"
fail | said
fail | None
ZeroDivisionError
ValueError not raised
passes 'k'
Lists differ: [1, 2] != [1, 3]

First differing element 1:
2
3
Tuples differ: (1,) != (1, 2, 3)

Second tuple contains 2 additional elements.
First extra element 1:
2
Lists differ: [5, 6, 7] != [5]

First list contains 2 additional elements.
First extra element 1:
6
old thing UserWarning
DeprecationWarning not triggered
"^z" does not match "abc"
__main__.Texts.test_texts test_texts (__main__.Texts.test_texts) <__main__.Texts testMethod=test_texts> None
======================================================================
ERROR: test_error (__main__.Alpha.test_error)
----------------------------------------------------------------------
KeyError: 'x'
======================================================================
ERROR: setUpClass (__main__.Gamma)
----------------------------------------------------------------------
RuntimeError: no class
======================================================================
FAIL: test_bad (__main__.Alpha.test_bad)
----------------------------------------------------------------------
AssertionError: 5 != 6 : numbers
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=0)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=3)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
UNEXPECTED SUCCESS: test_unexpected (__main__.Alpha.test_unexpected)
----------------------------------------------------------------------
Ran 12 tests
FAILED (failures=3, errors=2, skipped=4, expected failures=1, unexpected successes=1)
12 2 3 False
assertEqual | 1 != 2
assertEqual | 1 != 2 : why
assertEqual ok
assertEqual | 1 != '1'
assertNotEqual | 1 == 1
assertTrue | [] is not true
assertTrue | 0 is not true : zero
assertFalse | 'a' is not false
assertIs | 1 is not 2
assertIsNot | unexpectedly identical: None
assertIsNone | 3 is not None
assertIsNotNone | unexpectedly None
assertIn | 3 not found in [1]
assertIn ok
assertNotIn | 'a' unexpectedly found in 'abc'
assertIsInstance | 3 is not an instance of <class 'str'>
assertIsInstance ok
assertNotIsInstance | 3 is an instance of <class 'int'>
assertLess | 2 not less than 1
assertLessEqual | 2 not less than or equal to 1
assertGreater | 1 not greater than 1
assertGreaterEqual | 0 not greater than or equal to 1
assertAlmostEqual ok
assertAlmostEqual | 1.0 != 1.1 within 7 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.1 within 1 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.5 within 0.25 delta (0.5 difference)
assertAlmostEqual ok
assertNotAlmostEqual | 1.0 == 1.0 within 7 places
assertNotAlmostEqual | 1.0 == 1.5 within 0.5 delta (0.5 difference)
assertNotAlmostEqual ok
assertRegex ok
assertRegex | Regex didn't match: '^x' not found in 'hello'
assertNotRegex | Regex matched: 'll' matches 'l+' in 'hello'
assertCountEqual ok
assertCountEqual | Element counts were not equal:
First has 2, Second has 1:  2
assertSetEqual | Items in the first set but not the second:
1
Items in the second set but not the first:
3
assertRaises | ValueError not raised by int
assertRaises ok
assertRaises ok
assertRaisesRegex ok
assertRaisesRegex | "zzz" does not match "could not convert string to float: 'x'"
fail | said
fail | None
ZeroDivisionError
ValueError not raised
passes 'k'
Lists differ: [1, 2] != [1, 3]

First differing element 1:
2
3
Tuples differ: (1,) != (1, 2, 3)

Second tuple contains 2 additional elements.
First extra element 1:
2
Lists differ: [5, 6, 7] != [5]

First list contains 2 additional elements.
First extra element 1:
6
old thing UserWarning
DeprecationWarning not triggered
"^z" does not match "abc"
__main__.Texts.test_texts test_texts (__main__.Texts.test_texts) <__main__.Texts testMethod=test_texts> None
Fs..ExssFFusE.
======================================================================
ERROR: test_error (__main__.Alpha.test_error)
----------------------------------------------------------------------
KeyError: 'x'
======================================================================
ERROR: setUpClass (__main__.Gamma)
----------------------------------------------------------------------
RuntimeError: no class
======================================================================
FAIL: test_bad (__main__.Alpha.test_bad)
----------------------------------------------------------------------
AssertionError: 5 != 6 : numbers
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=0)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=3)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
UNEXPECTED SUCCESS: test_unexpected (__main__.Alpha.test_unexpected)
----------------------------------------------------------------------
Ran 12 tests
FAILED (failures=3, errors=2, skipped=4, expected failures=1, unexpected successes=1)
12 2 3 False
assertEqual | 1 != 2
assertEqual | 1 != 2 : why
assertEqual ok
assertEqual | 1 != '1'
assertNotEqual | 1 == 1
assertTrue | [] is not true
assertTrue | 0 is not true : zero
assertFalse | 'a' is not false
assertIs | 1 is not 2
assertIsNot | unexpectedly identical: None
assertIsNone | 3 is not None
assertIsNotNone | unexpectedly None
assertIn | 3 not found in [1]
assertIn ok
assertNotIn | 'a' unexpectedly found in 'abc'
assertIsInstance | 3 is not an instance of <class 'str'>
assertIsInstance ok
assertNotIsInstance | 3 is an instance of <class 'int'>
assertLess | 2 not less than 1
assertLessEqual | 2 not less than or equal to 1
assertGreater | 1 not greater than 1
assertGreaterEqual | 0 not greater than or equal to 1
assertAlmostEqual ok
assertAlmostEqual | 1.0 != 1.1 within 7 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.1 within 1 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.5 within 0.25 delta (0.5 difference)
assertAlmostEqual ok
assertNotAlmostEqual | 1.0 == 1.0 within 7 places
assertNotAlmostEqual | 1.0 == 1.5 within 0.5 delta (0.5 difference)
assertNotAlmostEqual ok
assertRegex ok
assertRegex | Regex didn't match: '^x' not found in 'hello'
assertNotRegex | Regex matched: 'll' matches 'l+' in 'hello'
assertCountEqual ok
assertCountEqual | Element counts were not equal:
First has 2, Second has 1:  2
assertSetEqual | Items in the first set but not the second:
1
Items in the second set but not the first:
3
assertRaises | ValueError not raised by int
assertRaises ok
assertRaises ok
assertRaisesRegex ok
assertRaisesRegex | "zzz" does not match "could not convert string to float: 'x'"
fail | said
fail | None
ZeroDivisionError
ValueError not raised
passes 'k'
Lists differ: [1, 2] != [1, 3]

First differing element 1:
2
3
Tuples differ: (1,) != (1, 2, 3)

Second tuple contains 2 additional elements.
First extra element 1:
2
Lists differ: [5, 6, 7] != [5]

First list contains 2 additional elements.
First extra element 1:
6
old thing UserWarning
DeprecationWarning not triggered
"^z" does not match "abc"
__main__.Texts.test_texts test_texts (__main__.Texts.test_texts) <__main__.Texts testMethod=test_texts> None
test_bad (__main__.Alpha.test_bad) ... FAIL
test_cond (__main__.Alpha.test_cond) ... skipped 'cond'
test_cond2 (__main__.Alpha.test_cond2) ... ok
test_equal (__main__.Alpha.test_equal)
Two equal lists. ... ok
test_error (__main__.Alpha.test_error) ... ERROR
test_expected (__main__.Alpha.test_expected) ... expected failure
test_never (__main__.Alpha.test_never) ... skipped 'never'
test_skip (__main__.Alpha.test_skip) ... skipped 'later'
test_sub (__main__.Alpha.test_sub) ... 
test_unexpected (__main__.Alpha.test_unexpected) ... unexpected success
test_1 (__main__.Beta.test_1) ... skipped 'whole class'
setUpClass (__main__.Gamma) ... ERROR
test_texts (__main__.Texts.test_texts) ... ok
======================================================================
ERROR: test_error (__main__.Alpha.test_error)
----------------------------------------------------------------------
KeyError: 'x'
======================================================================
ERROR: setUpClass (__main__.Gamma)
----------------------------------------------------------------------
RuntimeError: no class
======================================================================
FAIL: test_bad (__main__.Alpha.test_bad)
----------------------------------------------------------------------
AssertionError: 5 != 6 : numbers
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=0)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
FAIL: test_sub (__main__.Alpha.test_sub) (i=3)
----------------------------------------------------------------------
AssertionError: 0 == 0
======================================================================
UNEXPECTED SUCCESS: test_unexpected (__main__.Alpha.test_unexpected)
----------------------------------------------------------------------
Ran 12 tests
FAILED (failures=3, errors=2, skipped=4, expected failures=1, unexpected successes=1)
12 2 3 False
['module up', 'up class', 'tear test_bad', 'cleanup test_bad', 'tear test_cond2', 'cleanup test_cond2', 'tear test_equal', 'cleanup test_equal', 'tear test_error', 'cleanup test_error', 'tear test_expected', 'cleanup test_expected', 'tear test_skip', 'cleanup test_skip', 'tear test_sub', 'cleanup test_sub', 'tear test_unexpected', 'cleanup test_unexpected', 'down class', 'module down', 'module up', 'up class', 'tear test_bad', 'cleanup test_bad', 'tear test_cond2', 'cleanup test_cond2', 'tear test_equal', 'cleanup test_equal', 'tear test_error', 'cleanup test_error', 'tear test_expected', 'cleanup test_expected', 'tear test_skip', 'cleanup test_skip', 'tear test_sub', 'cleanup test_sub', 'tear test_unexpected', 'cleanup test_unexpected', 'down class', 'module down', 'module up', 'up class', 'tear test_bad', 'cleanup test_bad', 'tear test_cond2', 'cleanup test_cond2', 'tear test_equal', 'cleanup test_equal', 'tear test_error', 'cleanup test_error', 'tear test_expected', 'cleanup test_expected', 'tear test_skip', 'cleanup test_skip', 'tear test_sub', 'cleanup test_sub', 'tear test_unexpected', 'cleanup test_unexpected', 'down class', 'module down']
11 ['test_bad', 'test_cond', 'test_cond2', 'test_equal', 'test_error', 'test_expected', 'test_never', 'test_skip', 'test_sub', 'test_unexpected']
assertEqual | 1 != 2
assertEqual | 1 != 2 : why
assertEqual ok
assertEqual | 1 != '1'
assertNotEqual | 1 == 1
assertTrue | [] is not true
assertTrue | 0 is not true : zero
assertFalse | 'a' is not false
assertIs | 1 is not 2
assertIsNot | unexpectedly identical: None
assertIsNone | 3 is not None
assertIsNotNone | unexpectedly None
assertIn | 3 not found in [1]
assertIn ok
assertNotIn | 'a' unexpectedly found in 'abc'
assertIsInstance | 3 is not an instance of <class 'str'>
assertIsInstance ok
assertNotIsInstance | 3 is an instance of <class 'int'>
assertLess | 2 not less than 1
assertLessEqual | 2 not less than or equal to 1
assertGreater | 1 not greater than 1
assertGreaterEqual | 0 not greater than or equal to 1
assertAlmostEqual ok
assertAlmostEqual | 1.0 != 1.1 within 7 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.1 within 1 places (0.10000000000000009 difference)
assertAlmostEqual | 1.0 != 1.5 within 0.25 delta (0.5 difference)
assertAlmostEqual ok
assertNotAlmostEqual | 1.0 == 1.0 within 7 places
assertNotAlmostEqual | 1.0 == 1.5 within 0.5 delta (0.5 difference)
assertNotAlmostEqual ok
assertRegex ok
assertRegex | Regex didn't match: '^x' not found in 'hello'
assertNotRegex | Regex matched: 'll' matches 'l+' in 'hello'
assertCountEqual ok
assertCountEqual | Element counts were not equal:
First has 2, Second has 1:  2
assertSetEqual | Items in the first set but not the second:
1
Items in the second set but not the first:
3
assertRaises | ValueError not raised by int
assertRaises ok
assertRaises ok
assertRaisesRegex ok
assertRaisesRegex | "zzz" does not match "could not convert string to float: 'x'"
fail | said
fail | None
ZeroDivisionError
ValueError not raised
passes 'k'
Lists differ: [1, 2] != [1, 3]

First differing element 1:
2
3
Tuples differ: (1,) != (1, 2, 3)

Second tuple contains 2 additional elements.
First extra element 1:
2
Lists differ: [5, 6, 7] != [5]

First list contains 2 additional elements.
First extra element 1:
6
old thing UserWarning
DeprecationWarning not triggered
"^z" does not match "abc"
__main__.Texts.test_texts test_texts (__main__.Texts.test_texts) <__main__.Texts testMethod=test_texts> None
['Alpha.test_equal', 'Texts'] 0 test_equal (__main__.Alpha.test_equal) ... ok
test_texts (__main__.Texts.test_texts) ... ok

----------------------------------------------------------------------
Ran 2 tests
['-k', 'never', '-k', 'equal'] 0 test_equal (__main__.Alpha.test_equal) ... ok
test_never (__main__.Alpha.test_never) ... skipped 'never'

----------------------------------------------------------------------
Ran 2 tests
['Alpha.test_bad'] 1 test_bad (__main__.Alpha.test_bad) ... FAIL

======================================================================
FAIL: test_bad (__main__.Alpha.test_bad)
----------------------------------------------------------------------

['-k', 'nothing'] 5 
----------------------------------------------------------------------
Ran 0 tests
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
