-- allocation heavy: many short-lived small tables and a few long-lived ones
local function make(depth)
  if depth == 0 then
    return {}
  end
  return { make(depth - 1), make(depth - 1) }
end

local function check(t)
  if t[1] == nil then
    return 1
  end
  return 1 + check(t[1]) + check(t[2])
end

local function run()
  local long_lived = make(16)
  local total = 0
  for depth = 4, 16, 2 do
    local n = 1 << (16 - depth + 2)
    for _ = 1, n do
      total = total + check(make(depth))
    end
  end
  for i = 0, 299999 do
    local d = { id = i, name = "n" .. i, pos = { i, i + 1 } }
    total = total + d.pos[2] - d.id
  end
  print(total, check(long_lived))
end

run()
