-- Same kernels as bench.py, line by line. Each prints: name ms checksum

local function k_intloop(n)
  local s = 0
  for i = 0, n - 1 do
    s = (s + i * i) % 1000003
  end
  return s
end

local function k_mandel(size)
  local count = 0
  for py = 0, size - 1 do
    local ci = py * 2.0 / size - 1.0
    for px = 0, size - 1 do
      local cr = px * 3.0 / size - 2.0
      local zr, zi, it = 0.0, 0.0, 0
      while it < 50 and zr * zr + zi * zi < 4.0 do
        local t = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = t
        it = it + 1
      end
      count = count + it
    end
  end
  return count
end

local function k_dispatch(n)
  local code = {0, 1, 0, 2, 1, 3, 2, 0, 1, 4, 5}
  local pc, acc, x, steps = 1, 0, 0, 0
  while steps < n do
    local op = code[pc]
    pc = pc + 1
    if op == 0 then
      x = x + 1
    elseif op == 1 then
      acc = (acc + x) % 1000003
    elseif op == 2 then
      x = x * 3 % 1009
    elseif op == 3 then
      acc = acc ~ x
    elseif op == 4 then
      if acc > x then acc = acc - x else acc = acc + x end
    else
      pc = 1
    end
    steps = steps + 1
  end
  return acc
end

local V3 = {}
V3.__index = V3
local function v3(x, y, z) return setmetatable({x = x, y = y, z = z}, V3) end
V3.__add = function(a, o) return v3(a.x + o.x, a.y + o.y, a.z + o.z) end
V3.__sub = function(a, o) return v3(a.x - o.x, a.y - o.y, a.z - o.z) end
V3.__mul = function(a, k) return v3(a.x * k, a.y * k, a.z * k) end
function V3:dot(o) return self.x * o.x + self.y * o.y + self.z * o.z end

local function k_vec3(n)
  local p = v3(0.0, 0.0, 0.0)
  local v = v3(1.0, 0.5, 0.25)
  local g = v3(0.0, -0.01, 0.0)
  local e = 0.0
  for i = 0, n - 1 do
    v = v + g
    p = p + v * 0.01
    if p.y < 0.0 then v = v3(v.x, -v.y * 0.9, v.z) end
    e = e + v:dot(v)
  end
  return math.floor(e)
end

local function fib(n)
  if n < 2 then return n end
  return fib(n - 1) + fib(n - 2)
end

local function k_fib(n) return fib(n) end

local function k_sieve(n)
  local total = 0
  for rep = 0, 2 do
    local flags = {}
    for i = 0, n do flags[i] = true end
    local count = 0
    for i = 2, n do
      if flags[i] then
        count = count + 1
        local j = i * i
        while j <= n do
          flags[j] = false
          j = j + i
        end
      end
    end
    total = total + count
  end
  return total
end

local Shape = {}
Shape.__index = Shape
function Shape:area() return 0.0 end
local Rect = setmetatable({}, {__index = Shape})
Rect.__index = Rect
function Rect.new(w, h) return setmetatable({w = w, h = h}, Rect) end
function Rect:area() return self.w * self.h end
local Circle = setmetatable({}, {__index = Shape})
Circle.__index = Circle
function Circle.new(r) return setmetatable({r = r}, Circle) end
function Circle:area() return 3.14159 * self.r * self.r end
local Square = setmetatable({}, {__index = Rect})
Square.__index = Square
function Square.new(s) return setmetatable({w = s, h = s}, Square) end

local function k_poly(n)
  local shapes = {}
  for i = 0, 99 do
    if i % 3 == 0 then shapes[#shapes + 1] = Rect.new(i % 7 + 1, 2)
    elseif i % 3 == 1 then shapes[#shapes + 1] = Circle.new(i % 5 + 1)
    else shapes[#shapes + 1] = Square.new(i % 4 + 1) end
  end
  local t = 0.0
  for r = 0, n - 1 do
    for _, s in ipairs(shapes) do t = t + s:area() end
  end
  return math.floor(t)
end

local function k_strings(n)
  local parts = {}
  local total = 0
  for i = 0, n - 1 do
    local s = "item" .. tostring(i % 100)
    total = total + #s
    if i % 10 == 0 then parts[#parts + 1] = s end
  end
  local joined = table.concat(parts, ",")
  return total + #joined
end

local function k_listops(n)
  local xs = {}
  for i = 0, n - 1 do xs[#xs + 1] = (i * 7919) % 10007 end
  local s = 0
  for rep = 0, 4 do
    for i = 1, #xs do
      xs[i] = (xs[i] * 3 + rep) % 10007
      s = s + xs[i]
    end
  end
  return s % 1000003
end

local function run(name, f, arg)
  local t0 = os.clock()
  local r = f(arg)
  local ms = (os.clock() - t0) * 1000.0
  print(string.format("%-9s %8.1f %d", name, ms, r))
end

run("intloop", k_intloop, 3000000)
run("mandel", k_mandel, 250)
run("dispatch", k_dispatch, 3000000)
run("vec3", k_vec3, 500000)
run("fib", k_fib, 27)
run("sieve", k_sieve, 1000000)
run("poly", k_poly, 20000)
run("strings", k_strings, 500000)
run("listops", k_listops, 300000)
