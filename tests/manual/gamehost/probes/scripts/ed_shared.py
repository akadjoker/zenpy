# imported by the editor (and by the game's ed_tool_v2.py); its top level has the game reload ed_tool.py, which
# imports this module in the game VM
first = 1
WHO = "shared"
try:
    ok = game_reload("scripts/ed_tool.py", "scripts/ed_tool_v2.py")
except NameError:
    ok = "game side"
