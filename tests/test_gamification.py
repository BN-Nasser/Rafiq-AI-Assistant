from services.gamification.engine import GamificationEngine


def test_interactions_award_xp_and_milestones(tmp_path):
    g = GamificationEngine(data_path=str(tmp_path / "g.json"))
    g.record_interaction()
    assert g.state["xp"] == 5 and g.state["stats"]["messages"] == 1
    assert [a["name"] for a in g.state["achievements"]] == ["First Conversation"]
    for _ in range(99):
        g.record_interaction()
    names = [a["name"] for a in g.state["achievements"]]
    assert names == ["First Conversation", "Regular"]
    # persisted
    assert GamificationEngine(data_path=str(tmp_path / "g.json")).state["xp"] == 500


def test_level_up_every_1000_xp(tmp_path):
    g = GamificationEngine(data_path=str(tmp_path / "g.json"))
    g.state["xp"] = 995
    g.record_interaction()
    assert g.state["level"] == 2
