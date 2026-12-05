-- list and dict work
local function run()
  local seed = 1
  local total = 0
  local check = 0
  for _ = 1, 10 do
    local xs = {}
    for i = 1, 150000 do
      seed = (seed * 1103515245 + 12345) % 2147483648
      xs[#xs + 1] = seed // 65536
    end
    local d = {}
    local nd = 0
    for _, v in ipairs(xs) do
      local c = d[v]
      if c then
        d[v] = c + 1
      else
        d[v] = 1
        nd = nd + 1
      end
    end
    for k = 0, 32767 do
      local c = d[k]
      if c then total = (total + c * k) % 1000000007 end
    end
    local names = {}
    local nn = 0
    for i = 1, 150000, 7 do
      local key = "k" .. (xs[i] % 500)
      if not names[key] then nn = nn + 1 end
      names[key] = i - 1
    end
    table.sort(xs)
    local stack = {}
    for _, v in ipairs(xs) do
      stack[#stack + 1] = v
    end
    while #stack > 0 do
      check = (check * 31 + table.remove(stack)) % 1000000007
    end
    check = (check + nd + nn + xs[1] + xs[#xs]) % 1000000007
  end
  print(total, check)
end

run()
