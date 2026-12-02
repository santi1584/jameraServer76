-- Only the profiling test mounts this script over the stock !status action.
local function respond(cid)
    if isPlayer(cid) == TRUE then
        doPlayerSendTextMessage(cid, 24, "Player lookup " .. getPlayerName(cid))
    end
end

function onSay(cid)
    addEvent(respond, 100, cid)
    return FALSE
end
