import statistics as st

sets = [[1, 2, 3, 4], [1, 3], [2, 2, 5], [0.1, 0.1, 0.1], [1.5, 2.5, 3.5, 10.25, -4.0], [True, False, True],
        [1e9 + 1, 1e9 + 2, 1e9 + 4], [10 ** 12, 10 ** 12 + 1], [1e100, 1.0, -1e100], [0.1 * i for i in range(30)]]
for d in sets:
    print(st.mean(d), st.fmean(d), st.median(d), st.median_low(d), st.median_high(d))
    print(st.variance(d), st.pvariance(d), st.stdev(d), st.pstdev(d))
    print(st.quantiles(d), st.quantiles(d, n=5, method="inclusive"))
    print(st.mode(d), st.multimode(d))
print(st.mean(iter([4, 5])), st.median("cab"), st.mode("aabbbc"), st.multimode("aabbc"), st.multimode([]))
print(st.fmean([1, 2, 3], weights=[3, 1, 1]))
for name in ["mean", "fmean", "median", "median_low", "median_high", "mode", "variance", "pvariance", "stdev", "pstdev"]:
    try:
        getattr(st, name)([])
    except st.StatisticsError as e:
        print(e)
for f in [lambda: st.variance([1]), lambda: st.stdev([1]), lambda: st.quantiles([1]), lambda: st.quantiles([1, 2], n=0)]:
    try:
        f()
    except ValueError as e:
        print(e)
print(st.pvariance([7]), st.pstdev([7]))
try:
    st.mean(["a"])
except TypeError:
    print("TypeError")
