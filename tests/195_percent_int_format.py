# printf-style % of integers follows Python, not C: a sign and magnitude for negative %x/%o/%X/%u,
# '#' gives 0x/0X/0o (also for 0), '0' pads even with a precision.
assert "%x|%X|%o|%08x|%#x" % (-255, -255, -255, -255, -255) == "-ff|-FF|-377|-00000ff|-0xff"
assert "%#x|%#o|%#o|%u|%x|%o|%X" % (0, 8, 0, -3, 0, 0, 3735928559) == "0x0|0o10|0o0|-3|0|0|DEADBEEF"
assert "%08.3x|%-8.3x|%+x|% x|%#08x|%#-8o|%#X" % (255, 255, 255, 255, 255, 8, 0) == \
    "000000ff|0ff     |+ff| ff|0x0000ff|0o10    |0X0"
assert "[%5x][%-5x][%05o][%+#x][% #o][%.0x][%3.5X]" % (10, 10, 10, 10, -10, 0, 48879) == \
    "[    a][a    ][00012][+0xa][-0o12][0][0BEEF]"
assert "[%d][%5d][%-5d|][%05d][%+d][% d][%.3d][%i][%08.3d]" % (-7, 42, 42, -42, 5, 5, -5, 9, 7) == \
    "[-7][   42][42   |][-0042][+5][ 5][-005][9][00000007]"
assert "%d%%" % 50 == "50%" and "%x" % (1 << 62) == "4000000000000000"
print("ok")
