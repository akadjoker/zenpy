#!/bin/bash
# Runs one program in a memory group of its own, outside the editor's: 1 GB (MEM=...), one core, 60 seconds (SECS=...).
exec systemd-run --user --scope -q -p MemoryMax="${MEM:-1G}" -p MemorySwapMax=0 -p CPUQuota=100% timeout "${SECS:-60}" nice -n 19 "$@"
