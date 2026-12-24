local P={} P.__index=P
local function new(x,y) return setmetatable({x=x,y=y},P) end
local t=0
for r=0,19 do local xs={} for i=0,199999 do xs[#xs+1]=new(i,r) end t=t+xs[r+1].x+#xs end
print(t)
