from agents.task_agent.core import TaskCore
from config.task_payload import normalize_task_payload


def test_generate_task_breakdown_preserves_numbered_input():
    core = TaskCore()
    user_input = """1 Build a website
1.1 Set up the frontend
1.2 Set up the backend
2 Test and deploy"""

    tasks = core.generate_task_breakdown(user_input)

    assert tasks == [
        {
            "title": "Build a website",
            "subtasks": [
                {"title": "Set up the frontend", "subtasks": []},
                {"title": "Set up the backend", "subtasks": []},
            ],
        },
        {"title": "Test and deploy", "subtasks": []},
    ]


def test_generate_task_breakdown_keeps_plain_text_as_one_task():
    core = TaskCore()
    user_input = "Review the current plan and send it to the client"

    tasks = core.generate_task_breakdown(user_input)

    assert tasks == [{"title": user_input, "subtasks": []}]


def test_normalize_task_payload_preserves_nested_structure():
    payload = {
        "title": "Build a website",
        "subtasks": [
            {"title": "Set up the frontend", "subtasks": []},
            {"title": "Set up the backend", "subtasks": []},
        ],
        "attachments": []
    }

    normalized = normalize_task_payload(payload)

    assert normalized["title"] == "Build a website"
    assert [sub["title"] for sub in normalized["subtasks"]] == [
        "Set up the frontend",
        "Set up the backend",
    ]


def test_generate_md_renders_nested_subtasks_recursively():
    core = TaskCore()
    md_path = core.engine.generate_md(
        "Nested plan",
        [
            {
                "title": "Project A",
                "subtasks": [
                    {
                        "title": "Phase 1",
                        "subtasks": [
                            {"title": "Detail 1", "subtasks": []}
                        ]
                    }
                ]
            }
        ],
        "test"
    )

    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "Project A" in content
    assert "Phase 1" in content
    assert "Detail 1" in content