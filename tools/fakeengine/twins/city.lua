-- Twin of games/city.py for run_twins.py (no saving: Lua has no JSON of its own). Cells are one integer, x * 1000 + y,
-- which is how Lua is written; the grid keeps insertion order, as a Python dict does, because the game depends on it.
local floor, max, min, abs, fmt = math.floor, math.max, math.min, math.abs, string.format
local SIZE = 36
local DISTRICTS = {"São Bento", "Alfama", "Ribeira", "Boavista", "Graça", "Campanhã"}

local Random = {}
Random.__index = Random
local function newRandom(seed)
    local s = seed % 2147483647
    if s == 0 then s = 1 end
    return setmetatable({s = s}, Random)
end
function Random:random()
    self.s = (self.s * 48271) % 2147483647
    return (self.s - 1) / 2147483646
end
function Random:choice(xs) return xs[floor(self:random() * #xs) + 1] end

local OrderedMap = {}
OrderedMap.__index = OrderedMap
local function newMap() return setmetatable({keys = {}, map = {}, n = 0}, OrderedMap) end
function OrderedMap:set(k, v)
    if self.map[k] == nil then
        self.keys[#self.keys + 1] = k
        self.n = self.n + 1
    end
    self.map[k] = v
end
function OrderedMap:remove(k)
    local v = self.map[k]
    if v == nil then return nil end
    self.map[k] = nil
    self.n = self.n - 1
    for i = 1, #self.keys do
        if self.keys[i] == k then
            table.remove(self.keys, i)
            break
        end
    end
    return v
end
function OrderedMap:values()
    local keys, map, i = self.keys, self.map, 0
    return function()
        i = i + 1
        local k = keys[i]
        if k ~= nil then return map[k], k end
    end
end

local function class(parent, fields)
    local c = fields or {}
    c.__index = c
    if parent then setmetatable(c, {__index = parent}) end
    return c
end

local Building = class(nil, {kind = "empty", cost = 0, upkeep = 0, capacity = 0, pollution = 0, needs_road = true})
function Building.new(cls, x, y)
    return setmetatable({x = x, y = y, level = 1, people = 0, age = 0, fire = 0, power = false, water = false}, cls)
end
function Building:room() return self.capacity * self.level end
function Building:tick(city) self.age = self.age + 1 end

local Road = class(Building, {kind = "road", cost = 10, upkeep = 1, needs_road = false, road = true})
local Home = class(Building, {kind = "home", cost = 100, capacity = 8})
function Home:happiness(city)
    local score = 50
    score = score + (self.power and 15 or -25)
    score = score + (self.water and 15 or -20)
    score = score + 8 * min(2, city:count_near(self, "park", 4))
    score = score - city:pollution_at(self.x, self.y)
    score = score - city.tax_rate * 2
    if city:count_near(self, "shop", 6) ~= 0 then score = score + 10 end
    return max(0, min(100, score))
end
function Home:tick(city)
    Building.tick(self, city)
    local mood = self:happiness(city)
    if mood > 55 and self.people < self:room() and city.vacancies > 0 then
        self.people = self.people + 1
        city.vacancies = city.vacancies - 1
    elseif mood < 30 and self.people > 0 then
        self.people = self.people - 1
    end
    if self.people == self:room() and mood > 75 and self.level < 3 and self.age > 40 then
        self.level = self.level + 1
        self.age = 0
    end
end

local Shop = class(Building, {kind = "shop", cost = 150, capacity = 6, pollution = 3, shop = true})
function Shop:tick(city)
    Building.tick(self, city)
    local wanted = city.population // max(1, (city.totals.shop or 1) * 5)
    local target = self.power and min(self:room(), wanted) or 0
    if self.people < target then
        self.people = self.people + 1
    elseif self.people > target then
        self.people = self.people - 1
    end
end
local Factory = class(Shop, {kind = "factory", cost = 300, capacity = 20, pollution = 18})
local Park = class(Building, {kind = "park", cost = 60, upkeep = 3, pollution = -8})
local Plant = class(Building, {kind = "plant", cost = 900, upkeep = 40, pollution = 25, needs_road = false,
                              supplies = "power", output = 90, plant = true})
local Pump = class(Plant, {kind = "pump", cost = 500, upkeep = 20, pollution = 0, supplies = "water", output = 110})

local KINDS = {road = Road, home = Home, shop = Shop, factory = Factory, park = Park, plant = Plant, pump = Pump}

local City = class()
local function newCity(name)
    return setmetatable({name = name, grid = newMap(), money = 20000, tax_rate = 7, month = 0, population = 0,
                         vacancies = 0, totals = {}, smog = {}, ledger = {}, burned = {}}, City)
end

local function neighbours(x, y)
    return coroutine.wrap(function()
        if x + 1 < SIZE and x + 1 >= 0 and y >= 0 and y < SIZE then coroutine.yield(x + 1, y) end
        if x - 1 >= 0 and x - 1 < SIZE and y >= 0 and y < SIZE then coroutine.yield(x - 1, y) end
        if x >= 0 and x < SIZE and y + 1 < SIZE and y + 1 >= 0 then coroutine.yield(x, y + 1) end
        if x >= 0 and x < SIZE and y - 1 >= 0 and y - 1 < SIZE then coroutine.yield(x, y - 1) end
    end)
end

function City:at(x, y)
    if y < 0 or y >= SIZE then return nil end
    return self.grid.map[x * 1000 + y]
end

function City:place(kind, x, y, free)
    local cls = KINDS[kind]
    local key = x * 1000 + y
    if self.grid.map[key] or (not free and self.money < cls.cost) then return false end
    if cls.needs_road then
        local found = false
        for nx, ny in neighbours(x, y) do
            local other = self.grid.map[nx * 1000 + ny]
            if other and other.road then
                found = true
                break
            end
        end
        if not found then return false end
    end
    self.grid:set(key, cls:new(x, y))
    if not free then self.money = self.money - cls.cost end
    return true
end

function City:count_near(building, kind, radius)
    local found = 0
    for dx = -radius, radius do
        local span = radius - abs(dx)
        for dy = -span, span do
            local other = self:at(building.x + dx, building.y + dy)
            if other ~= nil and other.kind == kind then found = found + 1 end
        end
    end
    return found
end

function City:spread_services()
    for b in self.grid:values() do
        b.power = false
        b.water = false
    end
    local sources = {}
    for b in self.grid:values() do
        if b.plant then sources[#sources + 1] = b end
    end
    table.sort(sources, function(a, b)
        if a.y ~= b.y then return a.y < b.y end
        return a.x < b.x
    end)
    for _, source in ipairs(sources) do
        local service = source.supplies
        local left = source.output
        local queue = {source.x * 1000 + source.y}
        local seen = {[queue[1]] = true}
        local head = 1
        while head <= #queue and left > 0 do
            local cell = queue[head]
            local x, y = cell // 1000, cell % 1000
            head = head + 1
            for nx, ny in neighbours(x, y) do
                local key = nx * 1000 + ny
                local other = self.grid.map[key]
                if other ~= nil and not seen[key] then
                    seen[key] = true
                    if other.road then queue[#queue + 1] = key end
                    if not other[service] and left > 0 then
                        other[service] = true
                        if not other.road then left = left - 1 end
                    end
                end
            end
        end
    end
end

function City:spread_smog()
    local smog = {}
    for b in self.grid:values() do
        if b.pollution ~= 0 then
            for dx = -3, 3 do
                for dy = -3, 3 do
                    local d = max(abs(dx), abs(dy))
                    local amount = b.pollution // (d + 1)
                    if amount ~= 0 then
                        local key = (b.x + dx) * 100 + b.y + dy
                        smog[key] = (smog[key] or 0) + amount
                    end
                end
            end
        end
    end
    self.smog = smog
end

function City:pollution_at(x, y) return max(0, (self.smog[x * 100 + y] or 0) // 3) end

function City:month_end(rng)
    self.month = self.month + 1
    self.totals = {}
    for b in self.grid:values() do self.totals[b.kind] = (self.totals[b.kind] or 0) + 1 end
    self:spread_services()
    self:spread_smog()
    local jobs, population, openings = 0, 0, 0
    for b in self.grid:values() do
        if b.shop then jobs = jobs + b.people end
    end
    for b in self.grid:values() do
        if b.kind == "home" then population = population + b.people end
    end
    self.population = population
    for b in self.grid:values() do
        if b.shop then openings = openings + b:room() end
    end
    self.vacancies = max(3, openings - self.population // 2 + 5)
    local all = {}
    for b in self.grid:values() do all[#all + 1] = b end
    for _, b in ipairs(all) do b:tick(self) end
    local taxes = (self.population + jobs) * self.tax_rate // 4
    local upkeep = 0
    for b in self.grid:values() do upkeep = upkeep + b.upkeep end
    self.money = self.money + taxes - upkeep
    self.ledger[#self.ledger + 1] = {month = self.month, taxes = taxes, upkeep = upkeep, people = self.population,
                                     jobs = jobs, money = self.money}
    if #self.ledger > 24 then table.remove(self.ledger, 1) end
    self:burn(rng)
end

function City:burn(rng)
    local burning = {}
    for b in self.grid:values() do
        if b.fire > 0 then burning[#burning + 1] = b end
    end
    if rng:random() < 0.08 and self.grid.n > 0 then
        local keys = {}
        for i, k in ipairs(self.grid.keys) do keys[i] = k end
        table.sort(keys)
        local victim = self.grid.map[rng:choice(keys)]
        if victim.kind ~= "road" and victim.kind ~= "park" then victim.fire = 1 end
    end
    for _, b in ipairs(burning) do
        b.fire = b.fire + 1
        if rng:random() < 0.15 then
            local cells = {}
            for nx, ny in neighbours(b.x, b.y) do
                local other = self.grid.map[nx * 1000 + ny]
                if other and other.kind ~= "road" then cells[#cells + 1] = other end
            end
            if #cells > 0 then
                local other = rng:choice(cells)
                other.fire = max(other.fire, 1)
            end
        end
        if b.water and rng:random() < 0.5 then
            b.fire = 0
        elseif b.fire > 4 then
            self.burned[b.x * 1000 + b.y] = true
            self.grid:remove(b.x * 1000 + b.y)
        end
    end
end

local Game = class()

function Game:found_city()
    local name = DISTRICTS[self.founded % #DISTRICTS + 1]
    self.founded = self.founded + 1
    self.city = newCity(name .. " " .. self.founded)
    local middle = SIZE // 2
    for i = 4, SIZE - 5 do
        self.city:place("road", i, middle, true)
        self.city:place("road", middle, i, true)
    end
    self.city:place("plant", middle - 1, middle - 1, true)
    self.city:place("pump", middle + 1, middle + 1, true)
end

function Game:ready()
    self.rng = newRandom(808)
    self.founded = 0
    self.history = {}
    self.cursor = {SIZE // 2, SIZE // 2}
    self:found_city()
end

function Game:mayor()
    local city = self.city
    local totals = city.totals
    local homes = totals.home or 0
    local wishes = {}
    if homes < 6 or (city.population > homes * 5 and city.vacancies > 0) then wishes[#wishes + 1] = "home" end
    if (totals.shop or 0) * 6 < homes then wishes[#wishes + 1] = "shop" end
    if (totals.factory or 0) * 14 < homes then wishes[#wishes + 1] = "factory" end
    if (totals.park or 0) * 9 < homes then wishes[#wishes + 1] = "park" end
    local unpowered = 0
    for b in city.grid:values() do
        if b.kind == "home" and not b.power then unpowered = unpowered + 1 end
    end
    if unpowered > 8 and city.money > 2000 then wishes[#wishes + 1] = "plant" end
    wishes[#wishes + 1] = self.rng:choice({"road", "road", "home"})
    local roads = {}
    for b, key in city.grid:values() do
        if b.kind == "road" then roads[#roads + 1] = key end
    end
    for _, kind in ipairs(wishes) do
        for attempt = 1, 12 do
            local road = self.rng:choice(roads)
            local x, y = road // 1000, road % 1000
            local cells = {}
            for nx, ny in neighbours(x, y) do cells[#cells + 1] = {nx, ny} end
            local cell = self.rng:choice(cells)
            if kind == "road" then
                local bx, by = 2 * cell[1] - x, 2 * cell[2] - y
                local touching = 0
                for nx, ny in neighbours(cell[1], cell[2]) do
                    if city.grid.map[nx * 1000 + ny] then touching = touching + 1 end
                end
                if touching <= 1 then
                    if city:place(kind, cell[1], cell[2]) and bx >= 0 and bx < SIZE and by >= 0 and by < SIZE then
                        city:place(kind, bx, by)
                        break
                    end
                end
            elseif city:place(kind, cell[1], cell[2]) then
                break
            end
        end
    end
    if city.money < 0 then
        city.tax_rate = min(15, city.tax_rate + 1)
    elseif city.money > 30000 then
        city.tax_rate = max(3, city.tax_rate - 1)
    end
end

local GLYPH = {road = "+", home = "h", shop = "s", factory = "F", park = "p", plant = "P", pump = "W"}
function Game:picture()
    local rows = {}
    for y = 0, SIZE - 1 do
        local row = {}
        for x = 0, SIZE - 1 do
            local b = self.city.grid.map[x * 1000 + y]
            if b == nil then
                row[#row + 1] = self.city.burned[x * 1000 + y] and "x" or "."
            elseif b.fire ~= 0 then
                row[#row + 1] = "*"
            else
                row[#row + 1] = b.level > 1 and string.upper(GLYPH[b.kind]) or GLYPH[b.kind]
            end
        end
        rows[#rows + 1] = table.concat(row)
    end
    return rows
end

local function hud_text(x, y, text) end

local function commas(n)
    local s = tostring(abs(n))
    s = s:reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "")
    return (n < 0 and "-" or "") .. s
end

function Game:process(frame, delta)
    if frame % 10 == 0 then
        self.city:month_end(self.rng)
        self:mayor()
    end
    local city = self.city
    if city.month >= 600 or city.money < -3000 then
        self.history[#self.history + 1] = {city.name, city.month, city.population, city.money}
        table.sort(self.history, function(a, b)
            if a[3] ~= b[3] then return a[3] > b[3] end
            return a[1] < b[1]
        end)
        while #self.history > 8 do table.remove(self.history) end
        self:found_city()
        city = self.city
    end
    if frame % 100 == 0 then
        self.view = self:picture()
        for i = 1, #self.view, 2 do hud_text(600, 10 + (i // 2) * 12, self.view[i]) end
    end
    local last = city.ledger[#city.ledger] or {taxes = 0, upkeep = 0}
    hud_text(10, 10, fmt("%-16s m%4d pop %5d $%7s", city.name, city.month, city.population, commas(city.money)))
    hud_text(10, 26, fmt("tax %2d%% +%d -%d saves %d", city.tax_rate, last.taxes, last.upkeep, 0))
end

local frames = tonumber(arg[1]) or 2000
local game = setmetatable({}, Game)
game:ready()
for frame = 1, frames do game:process(frame, 1.0 / 60.0) end
local total, index = 0, 0
for b in game.city.grid:values() do
    index = index + 1
    total = total + index * (b.x * 37 + b.y + b.people * 3 + b.level * 5 + b.fire)
end
local c = game.city
print(fmt("check %d %d %d %d %d %d %d", total, c.month, c.population, c.money, c.tax_rate, game.founded, c.grid.n))
