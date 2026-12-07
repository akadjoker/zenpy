for fmt, args in [("%d %d", (1,)), ("%d", (1, 2)), ("%s %", (1,)), ("%z", (1,)), ("%(a)s", (1,)), ("%", ())]:
    try:
        print(repr(fmt % args))
    except (TypeError, ValueError, KeyError) as e:
        print(type(e).__name__)
