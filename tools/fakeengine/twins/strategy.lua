-- Twin of games/strategy.py for run_twins.py.
local floor, sqrt, max, min, abs, fmt = math.floor, math.sqrt, math.max, math.min, math.abs, string.format
local MAP, CELL, UNITS, SLICE = 400.0, 8.0, 2000, 30
local KINDS = {"soldier", "archer", "knight", "healer"}
local TYPES = {
    soldier = {40, 6, 2.0, 6.0, 0.8, 20},
    archer = {24, 5, 14.0, 5.0, 1.4, 30},
    knight = {90, 12, 2.2, 9.0, 1.1, 70},
    healer = {30, -6, 8.0, 5.5, 1.0, 50},
}

local STATS = {}
for _, name in ipairs(KINDS) do
    local t = TYPES[name]
    STATS[name] = {name = name, health = t[1], damage = t[2], reach = t[3], speed = t[4], reload = t[5], cost = t[6]}
end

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
function Random:uniform(a, b) return a + (b - a) * self:random() end

local function removeValue(list, value)
    for i = 1, #list do
        if list[i] == value then
            table.remove(list, i)
            return
        end
    end
end

local Unit = {}
Unit.__index = Unit
local function newUnit(ident, team, kind, x, y)
    local k = STATS[kind]
    return setmetatable({id = ident, team = team, kind = k, x = x, y = y, hp = k.health, cool = 0.0, target = nil,
                         goal = nil, cell = nil, squad = nil, kills = 0}, Unit)
end
function Unit:distance2(other)
    return (self.x - other.x) * (self.x - other.x) + (self.y - other.y) * (self.y - other.y)
end

local Grid = {}
Grid.__index = Grid
local function newGrid(size) return setmetatable({size = size, cells = {}}, Grid) end
function Grid:key(x, y) return floor(x // self.size) * 1000 + floor(y // self.size) end
function Grid:insert(unit)
    local k = self:key(unit.x, unit.y)
    unit.cell = k
    local bucket = self.cells[k]
    if bucket == nil then
        self.cells[k] = {unit}
    else
        bucket[#bucket + 1] = unit
    end
end
function Grid:remove(unit)
    local bucket = self.cells[unit.cell]
    removeValue(bucket, unit)
    if #bucket == 0 then self.cells[unit.cell] = nil end
end
function Grid:update(unit)
    local k = self:key(unit.x, unit.y)
    if k ~= unit.cell then
        self:remove(unit)
        self:insert(unit)
    end
end
local empty = {}
function Grid:nearest(unit, radius, wantEnemy)
    local best, bestD = nil, radius * radius
    local reach = floor(radius // self.size) + 1
    local cx, cy = floor(unit.x // self.size), floor(unit.y // self.size)
    for gx = cx - reach, cx + reach do
        for gy = cy - reach, cy + reach do
            for _, other in ipairs(self.cells[gx * 1000 + gy] or empty) do
                if (other.team ~= unit.team) ~= wantEnemy or other == unit or other.hp <= 0 then goto continue end
                if not wantEnemy and other.hp >= other.kind.health then goto continue end
                local d = unit:distance2(other)
                if d < bestD or (d == bestD and best ~= nil and other.id < best.id) then
                    best, bestD = other, d
                end
                ::continue::
            end
        end
    end
    return best
end

local Squad = {}
Squad.__index = Squad
local function newSquad(team, number, rally)
    return setmetatable({team = team, number = number, rally = rally, members = {}, order = "hold"}, Squad)
end
function Squad:centre()
    local n = #self.members
    if n == 0 then return self.rally end
    local sx, sy = 0, 0
    for _, u in ipairs(self.members) do sx = sx + u.x end
    for _, u in ipairs(self.members) do sy = sy + u.y end
    return {sx / n, sy / n}
end

local Base = {}
Base.__index = Base
local function newBase(team, x, y)
    return setmetatable({team = team, x = x, y = y, gold = 400, queue = {},
                         built = {soldier = 0, archer = 0, knight = 0, healer = 0}}, Base)
end
local WEIGHTS = {soldier = 5, archer = 3, knight = 2, healer = 1}
function Base:plan(rng, counts)
    local total = 0
    for _, v in pairs(counts) do total = total + v end
    if total == 0 then total = 1 end
    local scores = {}
    for _, k in ipairs(KINDS) do
        scores[#scores + 1] = {WEIGHTS[k] / 11.0 - (counts[k] or 0) / total + rng:random() * 0.1, k}
    end
    table.sort(scores, function(a, b)
        if a[1] ~= b[1] then return a[1] > b[1] end
        return a[2] > b[2]
    end)
    self.queue[#self.queue + 1] = scores[1][2]
end
function Base:produce()
    return coroutine.wrap(function()
        while #self.queue > 0 and self.gold >= STATS[self.queue[1]].cost do
            local name = table.remove(self.queue, 1)
            self.gold = self.gold - STATS[name].cost
            self.built[name] = self.built[name] + 1
            coroutine.yield(name)
        end
    end)
end

local Game = {}
Game.__index = Game

function Game:spawn(team, kind, x, y)
    self.next_id = self.next_id + 1
    local unit = newUnit(self.next_id, team, kind, x, y)
    local squad = nil
    for _, s in ipairs(self.squads) do
        if s.team == team and (squad == nil or #s.members < #squad.members
                               or (#s.members == #squad.members and s.number < squad.number)) then
            squad = s
        end
    end
    unit.squad = squad
    squad.members[#squad.members + 1] = unit
    self.units[#self.units + 1] = unit
    self.grid:insert(unit)
    return unit
end

function Game:ready()
    self.rng = newRandom(99)
    self.grid = newGrid(CELL)
    self.units = {}
    self.next_id = 0
    self.bases = {newBase(0, 40.0, MAP / 2), newBase(1, MAP - 40.0, MAP / 2)}
    self.squads = {}
    for team = 0, 1 do
        for n = 0, 7 do
            self.squads[#self.squads + 1] = newSquad(team, n, {self.bases[team + 1].x, 60.0 + n * 40.0})
        end
    end
    self.losses = {0, 0}
    self.events = {}
    self.wins = {0, 0}
    local order = {"soldier", "soldier", "archer", "knight", "soldier", "healer", "archer", "soldier"}
    for i = 0, UNITS - 1 do
        local team = i % 2
        local kind = order[i // 2 % 8 + 1]
        local base = self.bases[team + 1]
        local x = base.x + self.rng:uniform(-30, 30)
        local y = self.rng:uniform(20, MAP - 20)
        self:spawn(team, kind, x, y)
    end
end

function Game:command()
    local centres = {}
    for _, s in ipairs(self.squads) do
        if #s.members > 0 then
            local list = centres[1 - s.team]
            if list == nil then
                list = {}
                centres[1 - s.team] = list
            end
            list[#list + 1] = s:centre()
        end
    end
    for _, s in ipairs(self.squads) do
        local targets = centres[s.team]
        local c = s:centre()
        local cx, cy = c[1], c[2]
        local strength = 0
        for _, u in ipairs(s.members) do strength = strength + u.hp end
        if not targets or strength < 300 then
            s.order = "regroup"
            s.rally = {self.bases[s.team + 1].x, 40.0 + s.number * 45.0}
        else
            s.order = "attack"
            local best, bestD = nil, nil
            for _, p in ipairs(targets) do
                local d = (p[1] - cx) ^ 2 + (p[2] - cy) ^ 2
                if bestD == nil or d < bestD then best, bestD = p, d end
            end
            s.rally = best
        end
    end
end

function Game:think(unit)
    local stats = unit.kind
    if stats.damage < 0 then
        unit.target = self.grid:nearest(unit, 16.0, false)
    else
        unit.target = self.grid:nearest(unit, max(18.0, stats.reach), true)
    end
    if unit.target == nil then
        local jitter = (unit.id % 7 - 3) * 2.0
        unit.goal = {unit.squad.rally[1] + jitter, unit.squad.rally[2] + (unit.id % 11 - 5) * 1.5}
    else
        unit.goal = nil
    end
end

function Game:act(unit, dt)
    local stats = unit.kind
    unit.cool = unit.cool - dt
    local target = unit.target
    local dx, dy, d
    if target ~= nil then
        if target.hp <= 0 or (stats.damage < 0 and target.hp >= target.kind.health) then
            unit.target = nil
            return
        end
        dx, dy = target.x - unit.x, target.y - unit.y
        d = sqrt(dx * dx + dy * dy)
        if d <= stats.reach then
            if unit.cool <= 0 then
                unit.cool = stats.reload
                target.hp = min(target.kind.health, target.hp - stats.damage)
                if target.hp <= 0 then
                    unit.kills = unit.kills + 1
                    local base = self.bases[unit.team + 1]
                    base.gold = base.gold + target.kind.cost // 3
                end
            end
            return
        end
    elseif unit.goal ~= nil then
        dx, dy = unit.goal[1] - unit.x, unit.goal[2] - unit.y
        d = sqrt(dx * dx + dy * dy)
        if d < 1.0 then return end
    else
        return
    end
    local step = min(d, stats.speed * dt)
    unit.x = max(0.0, min(MAP, unit.x + dx / d * step))
    unit.y = max(0.0, min(MAP, unit.y + dy / d * step))
    self.grid:update(unit)
end

function Game:bury()
    local dead = {}
    for _, u in ipairs(self.units) do
        if u.hp <= 0 then dead[#dead + 1] = u end
    end
    if #dead == 0 then return end
    for _, u in ipairs(dead) do
        self.grid:remove(u)
        removeValue(u.squad.members, u)
        self.losses[u.team + 1] = self.losses[u.team + 1] + 1
    end
    local gone = {}
    for _, u in ipairs(dead) do gone[u.id] = true end
    local alive = {}
    for _, u in ipairs(self.units) do
        if not gone[u.id] then alive[#alive + 1] = u end
    end
    self.units = alive
end

local function total_of(counts)
    local n = 0
    for _, v in pairs(counts) do n = n + v end
    return n
end

function Game:economy(frame)
    local counts = {{}, {}}
    for _, u in ipairs(self.units) do
        local c = counts[u.team + 1]
        c[u.kind.name] = (c[u.kind.name] or 0) + 1
    end
    for _, base in ipairs(self.bases) do
        base.gold = base.gold + 150
        local alive = total_of(counts[base.team + 1])
        while #base.queue < 20 and alive + #base.queue < UNITS // 2 do
            base:plan(self.rng, counts[base.team + 1])
        end
        for name in base:produce() do
            local x = base.x + self.rng:uniform(-10, 10)
            local y = base.y + self.rng:uniform(-60, 60)
            self:spawn(base.team, name, x, y)
        end
    end
    local sizes = {total_of(counts[1]), total_of(counts[2])}
    if min(sizes[1], sizes[2]) < UNITS // 5 then
        local winner = sizes[1] > sizes[2] and 0 or 1
        self.wins[winner + 1] = self.wins[winner + 1] + 1
        self.events[#self.events + 1] = fmt("f%d: team %d wins %d to %d", frame, winner, sizes[winner + 1], sizes[2 - winner])
        while #self.events > 6 do table.remove(self.events, 1) end
        local loser = self.bases[2 - winner]
        local order = {"soldier", "archer", "knight"}
        for i = 0, UNITS // 4 - 1 do
            local x = loser.x + self.rng:uniform(-30, 30)
            local y = self.rng:uniform(20, MAP - 20)
            self:spawn(loser.team, order[i % 3 + 1], x, y)
        end
    end
end

function Game:report()
    local byKind, keys = {}, {}
    for _, u in ipairs(self.units) do
        local key = u.team .. u.kind.name
        local row = byKind[key]
        if row == nil then
            row = {team = u.team, name = u.kind.name, n = 0, hp = 0}
            byKind[key] = row
            keys[#keys + 1] = key
        end
        row.n = row.n + 1
        row.hp = row.hp + u.hp
    end
    table.sort(keys)
    local lines = {}
    for _, key in ipairs(keys) do
        local r = byKind[key]
        lines[#lines + 1] = fmt("%s:%-8s%5d hp %6.1f", string.sub("AB", r.team + 1, r.team + 1), r.name, r.n, r.hp / r.n)
    end
    local heroes = {}
    for i, u in ipairs(self.units) do heroes[i] = u end
    table.sort(heroes, function(a, b)
        if a.kills ~= b.kills then return a.kills > b.kills end
        return a.id < b.id
    end)
    local words = {}
    for i = 1, min(5, #heroes) do
        local u = heroes[i]
        words[#words + 1] = fmt("%s%d:%d", string.sub(u.kind.name, 1, 1), u.id, u.kills)
    end
    lines[#lines + 1] = "heroes " .. table.concat(words, " ")
    return lines
end

local function hud_text(x, y, text) end

function Game:process(frame, delta)
    if frame % 60 == 1 then self:command() end
    local units = self.units
    for i = frame % SLICE + 1, #units, SLICE do self:think(units[i]) end
    for i = frame % 8 + 1, #units, 8 do
        if units[i].hp > 0 then self:act(units[i], delta * 8) end
    end
    self:bury()
    if frame % 90 == 0 then self:economy(frame) end
    if frame % 100 == 0 then
        self.panel = self:report()
        for i, line in ipairs(self.panel) do hud_text(8, 8 + (i - 1) * 14, line) end
    end
    hud_text(8, 700, fmt("units %d losses %d/%d sel %d", #self.units, self.losses[1], self.losses[2], 0))
end

local frames = tonumber(arg[1]) or 2000
local game = setmetatable({}, Game)
game:ready()
for frame = 1, frames do game:process(frame, 1.0 / 60.0) end
local total = 0.0
for _, u in ipairs(game.units) do total = total + u.x + u.y * 3 + u.hp * 7 + u.id * 11 + u.kills end
print(fmt("check %.6f %d %d %d %d", total, #game.units, game.losses[1], game.losses[2], game.next_id))
