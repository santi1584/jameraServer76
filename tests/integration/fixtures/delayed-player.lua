-- Only the profiling test mounts this script over the stock !status action.
local function respond(cid)
    if isPlayer(cid) == TRUE then
        doPlayerSendTextMessage(cid, 24, "Player lookup " .. getPlayerName(cid))
    end
end

function onSay(cid, words, param)
    if param == "item" then
        local item = getThing(62009)
        doPlayerSendTextMessage(cid, 24, "Registered item " .. item.uid .. " " .. item.itemid)
    else
        addEvent(respond, 100, cid)
    end
    return FALSE
end
