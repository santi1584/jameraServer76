function onCreatureSay(cid, speechType, text)
    if text == "check progression" then
        local student = getPlayerByName("Skill Student")
        setMagicRate(student, 2)
        setSkillRate(student, 6, 3)
        doPlayerAddSkillTry(student, 6, 1, 1)
        doPlayerAddManaSpent(student, 1, 1)
        selfSay("Training complete.")
    end
end
