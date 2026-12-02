-- Mounted over !status only on the disposable server used by this test.
local uid = 62001

function onSay(cid, words, param)
    local result
    if param == "lookup" then
        result = isContainer(uid)
    elseif param == "duplicate" then
        local duplicate = getTileItemById(getThingPos(uid), 2152)
        assert(duplicate.itemid == 2152 and duplicate.uid == uid)
        result = doRemoveItem(duplicate.uid)
    elseif param == "original" then
        result = doRemoveItem(uid)
    elseif param == "take one" then
        result = doRemoveItem(62002, 1)
    elseif param == "count" then
        result = getThing(62002).type
    end
    doPlayerSendTextMessage(cid, 24, "UID probe " .. tostring(result))
    return FALSE
end
