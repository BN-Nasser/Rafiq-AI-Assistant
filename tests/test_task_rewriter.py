from config.task_rewriter import parse_edit_instructions, apply_targeted_rewrite


def test_parse_edit_instructions_paths():
    text = """2: make it technical
2.1 - add metrics
invalid line"""
    parsed = parse_edit_instructions(text)
    assert parsed == [("2", "make it technical"), ("2.1", "add metrics")]


def test_apply_targeted_rewrite_changes_only_selected_points():
    project = {
        "title": "Project A",
        "subtasks": [
            {"title": "Step one", "subtasks": []},
            {"title": "Step two", "subtasks": [
                {"title": "Step two child", "subtasks": []}
            ]},
            {"title": "Step three", "subtasks": []}
        ]
    }

    def fake_rewriter(old_title, user_comment):
        return f"Rewritten: {old_title} [{user_comment}]"

    updated, applied = apply_targeted_rewrite(project, "2: improve this\n2.1: child update", fake_rewriter)

    assert applied == ["2", "2.1"]
    assert updated["subtasks"][0]["title"] == "Step one"
    assert updated["subtasks"][1]["title"].startswith("Rewritten: Step two")
    assert updated["subtasks"][1]["subtasks"][0]["title"].startswith("Rewritten: Step two child")
    assert updated["subtasks"][2]["title"] == "Step three"
