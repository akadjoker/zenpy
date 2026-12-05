-- loops and arithmetic
local function run()
  local acc = 0
  local x = 0.0
  for i = 1, 20000000 do
    acc = (acc + i * 7 + (i // 3) % 11) % 1000003
    if i % 2 == 0 then
      x = x + 0.5
    else
      x = x - 0.25
    end
  end
  print(acc, math.floor(x))
end

run()
