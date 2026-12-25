# unittest: TestCase, suites and the text runner, with the texts of Python 3.12. See docs/zenpy_unittest.md.
import re
import sys
from time import perf_counter
from traceback import extract_tb, format_exception_only, format_list
from warnings import catch_warnings

_cases = []  # every subclass of TestCase, for main(): a script has no way to list the names of its module
_skipped = []  # (class, reason): a class takes no new attributes from another file


class SkipTest(Exception):
    pass


class _ShouldStop(Exception):
    pass


def _set_skip(thing, reason):
    if isinstance(thing, type):
        _skipped.append((thing, reason))
    else:
        thing.__unittest_skip__ = reason
    return thing


def _why_skipped(cls):
    for skipped, reason in _skipped:
        if issubclass(cls, skipped):
            return reason
    return None


def skip(reason=""):
    if callable(reason):
        return _set_skip(reason, "")
    return lambda thing: _set_skip(thing, reason)


def skipIf(condition, reason):
    return skip(reason) if condition else lambda thing: thing


def skipUnless(condition, reason):
    return skip(reason) if not condition else lambda thing: thing


def expectedFailure(function):
    function.__unittest_expecting_failure__ = True
    return function


def _class_name(cls):
    return getattr(cls, "__module__", "__main__") + "." + cls.__qualname__


def _error_text(error):
    out = []
    cause = error.__cause__
    if cause is not None:
        out = [_error_text(cause), "\nThe above exception was the direct cause of the following exception:\n\n"]
    # the lines of the test: not what called main(), nor those of this file
    frames, inside = [], False
    for f in extract_tb(error.__traceback__):
        if f.filename and f.filename.startswith("<zen>/unittest"):
            inside = True
        elif f.filename and inside:
            frames.append(f)
    if frames:
        out += ["Traceback (most recent call last):\n"] + format_list(frames)
    return "".join(out + format_exception_only(error))


def _name_of(function):
    try:
        return function.__name__
    except AttributeError:
        return repr(function)


class _Raises:
    def __init__(self, case, expected, pattern, msg):
        self.case = case
        self.expected = expected
        self.pattern = pattern
        self.msg = msg
        self.exception = None

    def _names(self):
        return repr(self.expected) if isinstance(self.expected, tuple) else self.expected.__name__

    def _call(self, args, kwargs):
        function = args[0]
        try:
            function(*args[1:], **kwargs)
        except self.expected as e:
            self._check(e)
            return
        self.case._fail(self.msg, self._names() + " not raised by " + _name_of(function))

    def _check(self, error):
        self.exception = error
        if self.pattern is not None and not re.search(self.pattern, str(error)):
            shown = self.pattern if isinstance(self.pattern, str) else self.pattern.pattern
            self.case._fail(self.msg, f'"{shown}" does not match "{error}"')

    def __enter__(self):
        return self

    def __exit__(self, kind, error, tb):
        if kind is None:
            self.case._fail(self.msg, self._names() + " not raised")
        if not issubclass(kind, self.expected):
            return False
        self._check(error)
        return True


class _Warns(_Raises):
    def __enter__(self):
        self._catch = catch_warnings(record=True, action="always")
        self.warnings = self._catch.__enter__()
        return self

    def __exit__(self, kind, error, tb):
        self._catch.__exit__(kind, error, tb)
        if kind is not None:
            return False
        found = [w.message for w in self.warnings if issubclass(w.category, self.expected)]
        if not found:
            self.case._fail(self.msg, self._names() + " not triggered")
        self.warning = found[0]
        for text in found:
            if self.pattern is None or re.search(self.pattern, str(text)):
                self.warning = text
        self._check(self.warning)
        return False


class _SubTest:
    def __init__(self, case, msg, params):
        self.case = case
        self.failureException = case.failureException
        parts = []
        if msg is not None:
            parts.append(f"[{msg}]")
        if params:
            parts.append("(" + ", ".join([f"{k}={v!r}" for k, v in params.items()]) + ")")
        self.text = " ".join(parts) or "(<subtest>)"

    def id(self):
        return self.case.id() + " " + self.text

    def shortDescription(self):
        return self.case.shortDescription()

    def __str__(self):
        return f"{self.case} {self.text}"

    def __enter__(self):
        return None

    def __exit__(self, kind, error, tb):
        if kind is None:
            return False
        if not issubclass(kind, Exception):
            return False
        case = self.case
        if issubclass(kind, SkipTest):
            case._result.addSkip(self, str(error))
            return True
        if issubclass(kind, _ShouldStop) or case._expecting:
            return False
        case._ok = False
        case._result.addSubTest(case, self, (kind, error, tb))
        if case._result.failfast:
            raise _ShouldStop()
        return True


class TestCase:
    failureException = AssertionError
    longMessage = True
    maxDiff = 640

    def __init_subclass__(cls, **kwargs):
        _cases.append(cls)

    def __init__(self, methodName="runTest"):
        if methodName != "runTest" and not hasattr(self, methodName):
            raise ValueError(f"no such test method in {type(self)}: {methodName}")
        self._testMethodName = methodName
        self._cleanups = []
        self._result = None
        self._ok = True
        self._expecting = False

    def setUp(self):
        pass

    def tearDown(self):
        pass

    @classmethod
    def setUpClass(cls):
        pass

    @classmethod
    def tearDownClass(cls):
        pass

    def countTestCases(self):
        return 1

    def id(self):
        return _class_name(type(self)) + "." + self._testMethodName

    def shortDescription(self):
        doc = getattr(type(self), self._testMethodName).__doc__
        return doc.strip().split("\n")[0].strip() if doc else None

    def __str__(self):
        return f"{self._testMethodName} ({self.id()})"

    def __repr__(self):
        return f"<{_class_name(type(self))} testMethod={self._testMethodName}>"

    def addCleanup(self, function, /, *args, **kwargs):
        self._cleanups.append((function, args, kwargs))

    def doCleanups(self):
        while self._cleanups:
            function, args, kwargs = self._cleanups.pop()
            self._step(lambda: function(*args, **kwargs))
        return self._ok

    def _step(self, work):
        # one part of the test: the parts after it run, or not, by self._ok
        try:
            work()
            return
        except KeyboardInterrupt:
            raise
        except SkipTest as e:
            self._ok = False
            self._result.addSkip(self, str(e))
        except _ShouldStop:
            self._ok = False
        except BaseException as e:
            self._ok = False
            info = (type(e), e, e.__traceback__)
            if self._expecting:
                self._failed_as_expected = info
            elif isinstance(e, self.failureException):
                self._result.addFailure(self, info)
            else:
                self._result.addError(self, info)

    def run(self, result=None):
        if result is None:
            result = TestResult()
        result.startTest(self)
        method = getattr(self, self._testMethodName)
        function = getattr(type(self), self._testMethodName)  # a bound method does not show the attributes of its function
        reason = _why_skipped(type(self))
        if reason is None:
            reason = getattr(function, "__unittest_skip__", None)
        if reason is not None:
            result.addSkip(self, reason)
            result.stopTest(self)
            return result
        self._result = result
        self._ok = True
        self._failed_as_expected = None
        self._expecting = getattr(function, "__unittest_expecting_failure__", False)
        self._step(self.setUp)
        if self._ok:
            self._step(method)
            self._step(self.tearDown)
        self.doCleanups()
        if self._expecting:
            if self._failed_as_expected:
                result.addExpectedFailure(self, self._failed_as_expected)
            elif self._ok:
                result.addUnexpectedSuccess(self)
        elif self._ok:
            result.addSuccess(self)
        result.stopTest(self)
        return result

    def __call__(self, result=None):
        return self.run(result)

    def skipTest(self, reason):
        raise SkipTest(reason)

    def subTest(self, msg=None, **params):
        return _SubTest(self, msg, params)

    # ---- assertions

    def fail(self, msg=None):
        raise self.failureException(msg)

    def _fail(self, msg, standard):
        if msg is None:
            msg = standard
        elif self.longMessage:
            msg = f"{standard} : {msg}"
        raise self.failureException(msg)

    def assertTrue(self, expr, msg=None):
        if not expr:
            self._fail(msg, f"{expr!r} is not true")

    def assertFalse(self, expr, msg=None):
        if expr:
            self._fail(msg, f"{expr!r} is not false")

    def assertEqual(self, first, second, msg=None):
        if first == second:
            return
        if type(first) is type(second):
            if isinstance(first, (list, tuple)):
                self.assertSequenceEqual(first, second, msg, type(first))
            elif isinstance(first, set):
                self.assertSetEqual(first, second, msg)
        self._fail(msg, f"{first!r} != {second!r}")

    def assertNotEqual(self, first, second, msg=None):
        if not first != second:
            self._fail(msg, f"{first!r} == {second!r}")

    def assertSequenceEqual(self, seq1, seq2, msg=None, seq_type=None):
        if seq1 == seq2 or (seq_type is None and list(seq1) == list(seq2)):
            return
        name = seq_type.__name__ if seq_type is not None else "sequence"
        text = f"{name.capitalize()}s differ: {seq1!r} != {seq2!r}\n"
        len1, len2 = len(seq1), len(seq2)
        for i in range(min(len1, len2)):
            if seq1[i] != seq2[i]:
                text += f"\nFirst differing element {i}:\n{seq1[i]!r}\n{seq2[i]!r}\n"
                break
        if len1 != len2:
            which, more, less = ("First", seq1, len2) if len1 > len2 else ("Second", seq2, len1)
            text += (f"\n{which} {name} contains {len(more) - less} additional elements.\n"
                     f"First extra element {less}:\n{more[less]!r}\n")
        self._fail(msg, text[:-1])

    def assertListEqual(self, list1, list2, msg=None):
        self.assertSequenceEqual(list1, list2, msg, list)

    def assertTupleEqual(self, tuple1, tuple2, msg=None):
        self.assertSequenceEqual(tuple1, tuple2, msg, tuple)

    def assertDictEqual(self, d1, d2, msg=None):
        self.assertEqual(d1, d2, msg)

    def assertMultiLineEqual(self, first, second, msg=None):
        self.assertEqual(first, second, msg)

    def assertSetEqual(self, set1, set2, msg=None):
        if set1 == set2:
            return
        lines = []
        for which, other, extra in (("first", "second", set1 - set2), ("second", "first", set2 - set1)):
            if extra:
                lines.append(f"Items in the {which} set but not the {other}:")
                lines += [repr(item) for item in extra]
        self._fail(msg, "\n".join(lines))

    def assertCountEqual(self, first, second, msg=None):
        first, second = list(first), list(second)
        seen, lines = [], []
        for item in first + second:
            if item in seen:
                continue
            seen.append(item)
            n, m = first.count(item), second.count(item)
            if n != m:
                lines.append(f"First has {n}, Second has {m}:  {item!r}")
        if lines:
            self._fail(msg, "Element counts were not equal:\n" + "\n".join(lines))

    def assertIs(self, expr1, expr2, msg=None):
        if expr1 is not expr2:
            self._fail(msg, f"{expr1!r} is not {expr2!r}")

    def assertIsNot(self, expr1, expr2, msg=None):
        if expr1 is expr2:
            self._fail(msg, f"unexpectedly identical: {expr1!r}")

    def assertIsNone(self, obj, msg=None):
        if obj is not None:
            self._fail(msg, f"{obj!r} is not None")

    def assertIsNotNone(self, obj, msg=None):
        if obj is None:
            self._fail(msg, "unexpectedly None")

    def assertIn(self, member, container, msg=None):
        if member not in container:
            self._fail(msg, f"{member!r} not found in {container!r}")

    def assertNotIn(self, member, container, msg=None):
        if member in container:
            self._fail(msg, f"{member!r} unexpectedly found in {container!r}")

    def assertIsInstance(self, obj, cls, msg=None):
        if not isinstance(obj, cls):
            self._fail(msg, f"{obj!r} is not an instance of {cls!r}")

    def assertNotIsInstance(self, obj, cls, msg=None):
        if isinstance(obj, cls):
            self._fail(msg, f"{obj!r} is an instance of {cls!r}")

    def assertLess(self, a, b, msg=None):
        if not a < b:
            self._fail(msg, f"{a!r} not less than {b!r}")

    def assertLessEqual(self, a, b, msg=None):
        if not a <= b:
            self._fail(msg, f"{a!r} not less than or equal to {b!r}")

    def assertGreater(self, a, b, msg=None):
        if not a > b:
            self._fail(msg, f"{a!r} not greater than {b!r}")

    def assertGreaterEqual(self, a, b, msg=None):
        if not a >= b:
            self._fail(msg, f"{a!r} not greater than or equal to {b!r}")

    def _near(self, first, second, places, delta):
        # (they are as near as asked, "within ...", the difference)
        if delta is not None and places is not None:
            raise TypeError("specify delta or places not both")
        diff = abs(first - second)
        if delta is not None:
            return diff <= delta, f"{delta!r} delta", diff
        places = 7 if places is None else places
        return round(diff, places) == 0, f"{places!r} places", diff

    def assertAlmostEqual(self, first, second, places=None, msg=None, delta=None):
        if first == second:
            return
        near, within, diff = self._near(first, second, places, delta)
        if not near:
            self._fail(msg, f"{first!r} != {second!r} within {within} ({diff!r} difference)")

    def assertNotAlmostEqual(self, first, second, places=None, msg=None, delta=None):
        near, within, diff = self._near(first, second, places, delta)
        if first == second or near:
            text = f"{first!r} == {second!r} within {within}"
            self._fail(msg, text if delta is None else f"{text} ({diff!r} difference)")

    def assertRegex(self, text, expected_regex, msg=None):
        regex = re.compile(expected_regex) if isinstance(expected_regex, str) else expected_regex
        if not regex.search(text):
            self._fail(msg, f"Regex didn't match: {regex.pattern!r} not found in {text!r}")

    def assertNotRegex(self, text, unexpected_regex, msg=None):
        regex = re.compile(unexpected_regex) if isinstance(unexpected_regex, str) else unexpected_regex
        found = regex.search(text)
        if found:
            self._fail(msg, f"Regex matched: {found.group()!r} matches {regex.pattern!r} in {text!r}")

    def assertRaises(self, expected_exception, *args, **kwargs):
        return self._raises(expected_exception, None, args, kwargs)

    def assertRaisesRegex(self, expected_exception, expected_regex, *args, **kwargs):
        return self._raises(expected_exception, expected_regex, args, kwargs)

    def assertWarns(self, expected_warning, *args, **kwargs):
        return self._warns(expected_warning, None, args, kwargs)

    def assertWarnsRegex(self, expected_warning, expected_regex, *args, **kwargs):
        return self._warns(expected_warning, expected_regex, args, kwargs)

    def _warns(self, expected, pattern, args, kwargs):
        if not args:
            return _Warns(self, expected, pattern, kwargs.get("msg"))
        with _Warns(self, expected, pattern, None):
            args[0](*args[1:], **kwargs)
        return None

    def _raises(self, expected, pattern, args, kwargs):
        if args:
            _Raises(self, expected, pattern, None)._call(args, kwargs)
            return None
        return _Raises(self, expected, pattern, kwargs.get("msg"))


_cases.clear()


class TestSuite:
    def __init__(self, tests=()):
        self._tests = []
        self.addTests(tests)

    def __iter__(self):
        return iter(self._tests)

    def addTest(self, test):
        if not callable(test):
            raise TypeError(f"{test!r} is not callable")
        self._tests.append(test)

    def addTests(self, tests):
        for test in tests:
            self.addTest(test)

    def countTestCases(self):
        return sum([test.countTestCases() for test in self._tests])

    def run(self, result):
        self._run(result, [None, True])
        return result

    def __call__(self, result):
        return self.run(result)

    def _run(self, result, state, outer=True):
        # state: the class whose setUpClass ran last, and whether its tests can run
        for test in self._tests:
            if result.shouldStop:
                break
            if isinstance(test, TestSuite):
                test._run(result, state, False)
                continue
            if type(test) is not state[0]:
                self._leave(result, state)
                self._enter(result, state, type(test))
            if state[1]:
                test(result)
        if outer:
            self._leave(result, state)

    def _enter(self, result, state, cls):
        state[0], state[1] = cls, True
        if _why_skipped(cls) is None:
            state[1] = self._fixture(result, cls, "setUpClass")

    def _leave(self, result, state):
        cls = state[0]
        if cls is not None and state[1] and _why_skipped(cls) is None:
            self._fixture(result, cls, "tearDownClass")
        state[0] = None

    def _fixture(self, result, cls, name):
        try:
            getattr(cls, name)()
            return True
        except SkipTest as e:
            result.addSkip(_Fixture(name, cls), str(e))
        except Exception as e:
            result.addError(_Fixture(name, cls), (type(e), e, e.__traceback__))
        return False


class _Fixture:
    failureException = None

    def __init__(self, name, cls):
        self.text = f"{name} ({_class_name(cls)})"

    def id(self):
        return self.text

    def shortDescription(self):
        return None

    def __str__(self):
        return self.text


class TestLoader:
    testMethodPrefix = "test"
    suiteClass = TestSuite

    def getTestCaseNames(self, testCaseClass):
        return sorted([n for n in dir(testCaseClass)
                       if n.startswith(self.testMethodPrefix) and callable(getattr(testCaseClass, n))])

    def loadTestsFromTestCase(self, testCaseClass):
        names = self.getTestCaseNames(testCaseClass)
        if not names and hasattr(testCaseClass, "runTest"):
            names = ["runTest"]
        return self.suiteClass([testCaseClass(n) for n in names])

    def loadTestsFromModule(self, module, pattern=None):
        classes = [getattr(module, name) for name in sorted(dir(module))]
        return self.suiteClass([self.loadTestsFromTestCase(c) for c in classes if c in _cases])

    def loadTestsFromNames(self, names, module=None):
        return self.suiteClass([self.loadTestsFromName(name, module) for name in names])

    def loadTestsFromName(self, name, module=None):
        parts = name.split(".")
        if parts[0] == "__main__":
            parts = parts[1:]
        for cls in _cases:
            if cls.__name__ == parts[0]:
                if len(parts) == 1:
                    return self.loadTestsFromTestCase(cls)
                return self.suiteClass([cls(parts[1])])
        raise AttributeError(f"module '__main__' has no attribute '{parts[0]}'")


defaultTestLoader = TestLoader()


class TestResult:
    def __init__(self, stream=None, descriptions=None, verbosity=None):
        self.failfast = False
        self.failures = []
        self.errors = []
        self.testsRun = 0
        self.skipped = []
        self.expectedFailures = []
        self.unexpectedSuccesses = []
        self.shouldStop = False

    def startTest(self, test):
        self.testsRun += 1

    def stopTest(self, test):
        pass

    def startTestRun(self):
        pass

    def stopTestRun(self):
        pass

    def stop(self):
        self.shouldStop = True

    def _bad(self, where, test, err):
        where.append((test, _error_text(err[1])))
        if self.failfast:
            self.stop()

    def addError(self, test, err):
        self._bad(self.errors, test, err)

    def addFailure(self, test, err):
        self._bad(self.failures, test, err)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self._bad(self.failures if issubclass(err[0], test.failureException) else self.errors, subtest, err)

    def addSuccess(self, test):
        pass

    def addSkip(self, test, reason):
        self.skipped.append((test, reason))

    def addExpectedFailure(self, test, err):
        self.expectedFailures.append((test, _error_text(err[1])))

    def addUnexpectedSuccess(self, test):
        self.unexpectedSuccesses.append(test)
        if self.failfast:
            self.stop()

    def wasSuccessful(self):
        return not (self.failures or self.errors or self.unexpectedSuccesses)


class TextTestResult(TestResult):
    def __init__(self, stream, descriptions, verbosity):
        super().__init__()
        self.stream = stream
        self.descriptions = descriptions
        self.showAll = verbosity > 1
        self.dots = verbosity == 1
        self._newline = True

    def getDescription(self, test):
        doc = test.shortDescription()
        return f"{test}\n{doc}" if self.descriptions and doc else str(test)

    def startTest(self, test):
        super().startTest(test)
        if self.showAll:
            self.stream.write(self.getDescription(test) + " ... ")
            self._newline = False

    def _status(self, test, mark, word):
        if self.dots:
            self.stream.write(mark)
        elif self.showAll:
            sub = isinstance(test, _SubTest)
            if sub or self._newline:
                if not self._newline:
                    self.stream.write("\n")
                self.stream.write(("  " if sub else "") + self.getDescription(test) + " ... ")
            self.stream.write(word + "\n")
            self._newline = True

    def addSuccess(self, test):
        self._status(test, ".", "ok")

    def addError(self, test, err):
        super().addError(test, err)
        self._status(test, "E", "ERROR")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._status(test, "F", "FAIL")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            failed = issubclass(err[0], test.failureException)
            self._status(subtest, "F" if failed else "E", "FAIL" if failed else "ERROR")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._status(test, "s", f"skipped {reason!r}")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._status(test, "x", "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._status(test, "u", "unexpected success")

    def printErrors(self):
        out = "\n" if self.dots or self.showAll else ""
        for flavour, bad in (("ERROR", self.errors), ("FAIL", self.failures)):
            for test, text in bad:
                out += "=" * 70 + f"\n{flavour}: {self.getDescription(test)}\n" + "-" * 70 + f"\n{text}\n"
        if self.unexpectedSuccesses:
            out += "=" * 70 + "\n"
            for test in self.unexpectedSuccesses:
                out += f"UNEXPECTED SUCCESS: {self.getDescription(test)}\n"
        self.stream.write(out)


class TextTestRunner:
    resultclass = TextTestResult

    def __init__(self, stream=None, descriptions=True, verbosity=1, failfast=False, buffer=False, resultclass=None,
                 warnings=None):
        self.stream = sys.stderr if stream is None else stream
        self.descriptions = descriptions
        self.verbosity = verbosity
        self.failfast = failfast
        if resultclass is not None:
            self.resultclass = resultclass

    def _makeResult(self):
        return self.resultclass(self.stream, self.descriptions, self.verbosity)

    def run(self, test):
        result = self._makeResult()
        result.failfast = self.failfast
        start = perf_counter()
        result.startTestRun()
        module = sys.modules["__main__"]
        for name in ("setUpModule", "", "tearDownModule"):
            if not name:
                test(result)
            elif hasattr(module, name):
                getattr(module, name)()
        result.stopTestRun()
        took = perf_counter() - start
        result.printErrors()
        n = result.testsRun
        notes = [f"{name}={len(bad)}" for name, bad in (
            ("failures", result.failures), ("errors", result.errors), ("skipped", result.skipped),
            ("expected failures", result.expectedFailures), ("unexpected successes", result.unexpectedSuccesses)) if bad]
        if not result.wasSuccessful():
            word = "FAILED"
        elif n == 0 and not result.skipped:
            word = "NO TESTS RAN"
        else:
            word = "OK"
        self.stream.write("-" * 70 + f"\nRan {n} test{'' if n == 1 else 's'} in {took:.3f}s\n\n" + word
                          + (f" ({', '.join(notes)})" if notes else "") + "\n")
        self.stream.flush()
        return result


class TestProgram:
    def __init__(self, module="__main__", defaultTest=None, argv=None, testRunner=None, testLoader=defaultTestLoader,
                 exit=True, verbosity=1, failfast=None, catchbreak=None, buffer=None, warnings=None):
        names, patterns = [], []
        args = list(sys.argv[1:] if argv is None else argv[1:])
        while args:
            arg = args.pop(0)
            if arg in ("-v", "--verbose"):
                verbosity = 2
            elif arg in ("-q", "--quiet"):
                verbosity = 0
            elif arg in ("-f", "--failfast"):
                failfast = True
            elif arg in ("-b", "--buffer", "-c", "--catch"):
                pass
            elif arg == "-k" and args:
                patterns.append(args.pop(0))
            elif arg.startswith("-"):
                sys.stderr.write(f"{sys.argv[0]}: error: unrecognized arguments: {arg}\n")
                sys.exit(2)
            else:
                names.append(arg)
        if not names and defaultTest is not None:
            names = [defaultTest] if isinstance(defaultTest, str) else list(defaultTest)
        if names:
            suite = testLoader.loadTestsFromNames(names)
        elif isinstance(module, str) or module is None:
            classes = sorted(_cases, key=lambda c: c.__name__)
            suite = testLoader.suiteClass([testLoader.loadTestsFromTestCase(c) for c in classes])
        else:
            suite = testLoader.loadTestsFromModule(module)
        if patterns:
            suite = TestSuite([t for t in _flat(suite) if any([p.strip("*") in t.id() for p in patterns])])
        runner = TextTestRunner if testRunner is None else testRunner
        if isinstance(runner, type):
            runner = runner(verbosity=verbosity, failfast=bool(failfast))
        self.result = runner.run(suite)
        if exit:
            if self.result.testsRun == 0 and not self.result.skipped:
                sys.exit(5)
            sys.exit(0 if self.result.wasSuccessful() else 1)


main = TestProgram


def _flat(suite):
    out = []
    for test in suite:
        out += _flat(test) if isinstance(test, TestSuite) else [test]
    return out
