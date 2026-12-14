"""Background tasks are tracked, survive garbage collection, and log failures."""
import asyncio
import gc

import utils.background as bg


def test_spawn_keeps_a_strong_reference_until_done():
    async def main():
        async def slow():
            await asyncio.sleep(0.01)
            return 1

        task = bg.spawn(slow(), "test")
        assert task in bg._tasks
        gc.collect()  # would kill an unreferenced task
        await task
        await asyncio.sleep(0)
        assert task not in bg._tasks
        return task.result()

    assert asyncio.run(main()) == 1


def test_spawn_logs_failure_instead_of_losing_it(caplog):
    async def main():
        async def boom():
            raise RuntimeError("kaput")

        task = bg.spawn(boom(), "boom_task")
        try:
            await task
        except RuntimeError:
            pass
        await asyncio.sleep(0)
        return task

    task = asyncio.run(main())
    assert task.done()
    assert "boom_task" in caplog.text
    assert "kaput" in caplog.text


def test_pending_count_returns_to_zero():
    async def main():
        await bg.spawn(asyncio.sleep(0.01), "tiny")
        await asyncio.sleep(0.02)

    asyncio.run(main())
    assert bg.pending_count() == 0


def test_memory_store_node_uses_tracked_spawn(monkeypatch):
    """Memory archiving must not be a task nobody holds."""
    import graph.nodes as nodes

    calls = {}

    def fake_spawn(coro, label="task"):
        calls["label"] = label
        coro.close()

    monkeypatch.setattr(bg, "spawn", fake_spawn)

    state = {"user_input": "hello", "chat_reply": "hi there", "session_id": "s-1"}
    out = asyncio.run(nodes.memory_store_node(state))

    assert calls["label"] == "memory_store"
    assert "background" in out["current_action"]
