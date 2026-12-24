# memory safety: must end with a zen runtime error, never UBSan/ASAN reports or a crash
s = "ab"
r = s.repeat(1073741825)
print(len(r))
