function onCreatureSay(cid, speechType, text)
    if text == "transfer one" then
        local donor = getPlayerByName("Condition Donor")
        selfSay("Transfer result " .. doPlayerTransferMoneyTo(donor, "Condition Owner", 1))
    elseif text == "check light" then
        local owner = getPlayerByName("Condition Owner")
        selfSay("Light result " .. hasCondition(owner, CONDITION_LIGHT))
    end
end
