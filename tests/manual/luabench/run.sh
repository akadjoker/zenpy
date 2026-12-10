#!/bin/bash
# zen (JIT on / off) vs Lua 5.4 on the same small kernels; prints ms per kernel and checks the checksums match
cd "$(dirname "$0")"
export LC_ALL=C
ulimit -v 4000000
Z=${1:-../../../build-jit/bin/zen}
lua bench.lua > /tmp/lb_lua.$$; $Z bench.py > /tmp/lb_on.$$; ZEN_JIT_OFF=1 $Z bench.py > /tmp/lb_off.$$
printf "%-9s %9s %9s %9s %8s\n" kernel lua zen_jit zen_off jit/lua
paste /tmp/lb_lua.$$ /tmp/lb_on.$$ /tmp/lb_off.$$ | awk '{ ok = ($3 == $6 && $3 == $9) ? "" : "  CHECKSUM DIFF";
  printf "%-9s %9.1f %9.1f %9.1f %7.2fx%s\n", $1, $2, $5, $8, $5 / $2, ok }'
rm -f /tmp/lb_*.$$
