--!strict
-- Created by CC4VI Converter. Puts the garments in the wardrobe of Jason and Lucia.
-- The game's own garments do not change: every item is new.

type Garment = { item: number, name: string, place: number }
type Place = { who: number, section: number, branch: number, list: number, templates: { number } }

local GARMENTS: { Garment } = {
--GARMENTS--
}
-- One section per kind of garment. Templates: game garments of the same layer; the first one gives its
-- record, and any the character owns gives the slot.
local PLACES: { Place } = {
--PLACES--
}
local TITLE = "--TITLE--"

local EVERY = 1.0 -- seconds between attempts
local ATTEMPTS = 180

local registered: { [number]: boolean } = {}
local given: { [number]: boolean } = {}
local notices: { [string]: boolean } = {}
local first: { [number]: number } = {} -- section -> garment that opened it
local clock, attempts, last_who = 0.0, 0, 0

local function note(text: string)
    if not notices[text] then
        notices[text] = true
        vise.log("Sims CC: " .. text)
    end
end

local function call(name: string, signature: string, ...: any): any
    local good, result = pcall(vise.native.call, name, signature, ...)
    if not good then
        note(name .. " failed: " .. tostring(result))
        return nil
    end
    return result
end

local function bytes_of(text: string): buffer
    local b = buffer.create(#text + 1)
    buffer.writestring(b, 0, text)
    return b
end

local function in_play(): boolean
    if not vise.native.available() then
        return false
    end
    local good, ped = pcall(vise.native.call, "PLAYER::PLAYER_PED_ID", "->h")
    return good and vise.native.handle_valid(ped)
end

local function register(p: Garment): boolean
    local s = PLACES[p.place]
    local base = s.templates[1]
    local r = call("VISE::_ITEM_INFO_ADD", "u64,u64->i32", p.item, base)
    if type(r) ~= "number" or r < 1 then
        return false
    end
    call("VISE::_ITEM_SET_NAME", "u64,buf->i32", p.item, bytes_of(p.name))
    local lists: any
    if not first[s.section] then -- the first one opens the section; the others go after it
        lists = call("VISE::_ITEM_SET_ADD_SECTION", "u64,u64,u64,u64->i32", s.branch, s.section, s.list, p.item)
        call("VISE::_TEXT_SET", "u64,buf->i32", s.section, bytes_of(TITLE))
        if lists == 0 then -- no section: at least it goes with the other garments of its layer
            note("the section was not created; the garments go to the normal list")
            lists = call("VISE::_ITEM_SET_ADD_LIKE", "u64,u64->i32", p.item, base)
        end
    else
        lists = call("VISE::_ITEM_SET_ADD_LIKE", "u64,u64->i32", p.item, first[s.section])
    end
    if type(lists) ~= "number" or lists < 0 then
        return false
    end
    first[s.section] = first[s.section] or p.item
    -- Without this, the game would forget the garment when the save is loaded again.
    local remembered = call("VISE::_ITEM_INFO_PRELOAD", "u64,u64->i32", p.item, base)
    local own = call("VISE::_ITEM_OWN_KIT", "u64->i32", p.item)
    note(string.format("%s (%08X) registered in %d lists, remembered=%s, own record=%s",
        p.name, p.item, lists, tostring(remembered), tostring(own)))
    return true
end

local function slot_of(s: Place): number
    for _, template in s.templates do
        local h = call("VISE::_WARDROBE_SLOT_OF", "u64->u32", template)
        if type(h) == "number" and h ~= 0 then
            return h
        end
    end
    return 0
end

local function give(p: Garment): boolean
    if call("VISE::_WARDROBE_HAS_ITEM", "u32,u32->b", 0, p.item) == true then
        note(string.format("%s (%08X) is already in the wardrobe", p.name, p.item))
        return true
    end
    local h = slot_of(PLACES[p.place])
    if h == 0 then
        note(p.name .. ": the character does not own any garment of the same layer yet")
        return false
    end
    local r = call("VISE::_WARDROBE_GRANT", "u64,u64,u64->i32", p.item, h, 1)
    note(string.format("%s (%08X) given to the wardrobe: %s, slot %08X", p.name, p.item, tostring(r), h))
    return r == 0 or r == 1
end

vise.on_tick(function(dt: number)
    clock += dt
    if clock < EVERY then
        return
    end
    clock = 0
    if not in_play() then
        last_who = 0
        return
    end
    local who = call("PLAYER::_GET_PLAYER_CHARACTER_HASH", "i32->u32", 0)
    if type(who) ~= "number" or who == 0 then
        return
    end
    if who ~= last_who then -- another save or character: checked again
        last_who = who
        given = {}
        attempts = 0
        return
    end
    if attempts >= ATTEMPTS then
        return
    end
    local missing = 0
    for _, p in GARMENTS do
        local theirs = PLACES[p.place].who == who
        if not registered[p.item] then
            registered[p.item] = register(p)
        end
        if registered[p.item] and theirs and not given[p.item] then
            given[p.item] = give(p)
        end
        if not registered[p.item] or (theirs and not given[p.item]) then
            missing += 1
        end
    end
    if missing == 0 then
        attempts = ATTEMPTS
        for _, p in GARMENTS do -- 1: the game has its clothing record loaded
            note(string.format("%s: record loaded=%s", p.name,
                tostring(call("VISE::_STORE_KIT_LOADED", "u64->i32", p.item))))
        end
    else
        attempts += 1
        if attempts == ATTEMPTS then
            note(string.format("%d garments not added; it will be tried again on changing character or save", missing))
        end
    end
end)

vise.log(string.format("Sims CC: %d garments in the mod", #GARMENTS))
