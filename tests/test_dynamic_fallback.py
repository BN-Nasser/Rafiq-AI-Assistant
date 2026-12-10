import asyncio


def test_dynamic_node_answers_via_chat(monkeypatch):
    from graph import nodes

    async def fake_chat(state):
        return {**state, "chat_reply": "hello"}

    monkeypatch.setattr(nodes, "chat_node", fake_chat)
    out = asyncio.run(nodes.dynamic_node({"user_input": "hi"}))
    assert out["chat_reply"] == "hello"
