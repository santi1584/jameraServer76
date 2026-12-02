"""Fishing and magic progress use independent per-player multipliers."""

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD


def test_fishing_does_not_change_magic_rate(connect, server_control):
    sql = server_control.sql
    fishing = "SELECT count FROM player_skills WHERE player_id=9794 AND skillid=6"
    magic = "SELECT manaspent FROM players WHERE id=9794"
    sql("UPDATE player_skills SET value=10, count=0 WHERE player_id=9794 AND skillid=6")
    sql("UPDATE players SET maglevel=3, manaspent=0 WHERE id=9794")
    with server_control.config({"RateSkill": 1, "RateMag": 1}):
        student = connect("Skill Student", account=7601)
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
        admin.say("/s SkillProbe")
        admin.wait_update("creature_add", lambda entry: entry[1].name == "Skill Probe", timeout=10)
        admin.say("check progression")
        reply = admin.wait_update("speech", lambda event: event.name == "Skill Probe", timeout=10)
        assert reply.text == "Training complete. Fractional skill result: -1"
        student.logout()
        student.wait_closed(10)
        assert sql(fishing) == "3"
        assert sql(magic) == "2"
