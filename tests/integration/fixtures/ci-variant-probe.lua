function onCreatureSay(cid, speechType, text)
    if text == "check numeric variant" then
        local id = getNpcCid()
        selfSay(string.format("%.0f", variantToNumber(numberToVariant(id))))
    end
end
