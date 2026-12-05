-- closures: creating them, calling them, shared captured state
local function make_counter(step)
  local n = 0
  return function()
    n = n + step
    return n
  end
end

local function compose(f, g)
  return function(x) return f(g(x)) end
end

local function apply(xs, f)
  local out = {}
  for _, x in ipairs(xs) do
    out[#out + 1] = f(x)
  end
  return out
end

local function run()
  local total = 0
  for i = 0, 499999 do
    local c = make_counter(i % 7 + 1)
    c()
    c()
    total = (total + c()) % 1000003
  end
  local counters = {}
  for i = 0, 9 do
    counters[i + 1] = make_counter(i)
  end
  for i = 0, 3999999 do
    total = (total + counters[i % 10 + 1]()) % 1000003
  end
  local base = {}
  for i = 0, 999 do
    base[#base + 1] = i
  end
  for k = 0, 999 do
    local f = compose(function(x) return x + k end, function(x) return x * 3 end)
    local ys = apply(base, f)
    total = (total + ys[k + 1] + ys[#ys]) % 1000003
  end
  print(total)
end

run()
