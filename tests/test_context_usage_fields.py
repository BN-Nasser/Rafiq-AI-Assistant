from config.routes.memory import context_usage_pcts


def test_keys_match_what_the_ui_reads():
    out = context_usage_pcts(10000, 100, 400, 200, 100, 200)
    assert set(out) == {
        "total_pct", "system_prompt_pct", "facts_memory_pct",
        "events_memory_pct", "preferences_pct", "conversation_buffer_pct",
    }
    assert out["total_pct"] == 10.0          # 1000 / 10000
    assert out["facts_memory_pct"] == 4.0    # 400 / 10000
    assert out["system_prompt_pct"] == 1.0


def test_layers_add_up_to_the_total():
    out = context_usage_pcts(1000, 10, 20, 30, 40, 50)
    parts = out["system_prompt_pct"] + out["facts_memory_pct"] + out["events_memory_pct"] \
        + out["preferences_pct"] + out["conversation_buffer_pct"]
    assert abs(parts - out["total_pct"]) < 0.3


def test_zero_window_is_zero_not_a_crash():
    out = context_usage_pcts(0, 100, 100, 100, 100, 100)
    assert out["total_pct"] == 0.0
