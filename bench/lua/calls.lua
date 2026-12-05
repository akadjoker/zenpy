-- function calls and recursion
local function fib(n)
  if n < 2 then return n end
  return fib(n - 1) + fib(n - 2)
end

local function add3(a, b, c)
  return a + b + c
end

local function ack(m, n)
  if m == 0 then return n + 1 end
  if n == 0 then return ack(m - 1, 1) end
  return ack(m - 1, ack(m, n - 1))
end

local function run()
  local f = fib(32)
  local s = 0
  for i = 0, 4999999 do
    s = add3(s, i, 1) % 1000003
  end
  local a = 0
  for _ = 1, 100 do
    a = a + ack(2, 200)
  end
  print(f, s, a)
end

run()
