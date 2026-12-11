#!/bin/sh
# ./run.sh GAMEHOST [more options]: the shooter with its digest keys, from this folder
G=$1; shift
exec "$G" --input input.txt --digest-keys games,gameovers,score,wave,waves,kills,gdone,gerr,held,held_ran,held_end,held_err,aband,freed_in_emit,tail,cancel,sig,once,victim,late,late_wired,stale,stale_live,clash,shots,ship_hits,die_caught,pulse_caught,blink,failing,shipx "$@" . scenes/game.scene
