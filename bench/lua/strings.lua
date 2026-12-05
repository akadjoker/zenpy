-- strings and concatenation
local function run()
  local check = 0
  for _ = 1, 16 do
    local parts = {}
    for i = 0, 49999 do
      parts[#parts + 1] = "item" .. (i % 1000) .. ";"
    end
    local s = table.concat(parts)
    local count = {}
    local nc = 0
    for w in s:gmatch("([^;]*);") do
      if count[w] then
        count[w] = count[w] + 1
      else
        count[w] = 1
        nc = nc + 1
      end
    end
    nc = nc + 1 -- the empty piece after the last separator, as split gives it
    local acc = ""
    for _ = 1, 20000 do
      acc = acc .. "x"
    end
    local up = s:upper()
    local _, n = up:gsub("ITEM7", "")
    local t = {}
    for i = 0, 29999 do
      t[#t + 1] = string.format("%d:%d", i, i * i % 97)
    end
    local j = table.concat(t, ",")
    local r = j:gsub(":", "=")
    local hits = 0
    for i = 1, #r - 3, 11 do
      if r:sub(i, i + 1) == "=1" then hits = hits + 1 end
    end
    check = (check * 7 + #s + nc + #acc + n + #j + hits + s:find("item999;", 1, true) - 1) % 1000000007
  end
  print(check)
end

run()
