#!/bin/sh
# ./reload.sh GAMEHOST [options]: the pong with paddle.py reloaded every 97 frames (v2, a syntax error, v1 in turn)
G=$1; shift
exec "$G" --input input.txt --reload-every 97:scripts/paddle.py=scripts/paddle_v2.py,scripts/paddle_bad.py,scripts/paddle.py \
    --digest-keys left,right,laps,stale,cb_ok,cb_stale,peek,pulse_native,pulse_v2,pulse_restart,combo_new "$@" . scenes/menu.scene
