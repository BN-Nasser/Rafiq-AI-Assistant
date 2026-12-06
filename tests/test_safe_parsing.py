"""Safe numeric parsing: bad external/editable values must fall back, not crash."""
from utils.parsing import safe_float, safe_int


def test_safe_int_valid():
    assert safe_int(5, 20) == 5
    assert safe_int("7", 20) == 7
    assert safe_int(3.9, 20) == 3
    assert safe_int(True, 20) == 1


def test_safe_int_fallback():
    assert safe_int("many", 20) == 20
    assert safe_int(None, 20) == 20
    assert safe_int("", 20) == 20
    assert safe_int([1], 20) == 20
    assert safe_int({"a": 1}, 20) == 20


def test_safe_float_valid():
    assert safe_float(0.5, 0.7) == 0.5
    assert safe_float("0.9", 0.7) == 0.9
    assert safe_float(2, 0.7) == 2.0


def test_safe_float_fallback():
    assert safe_float("high", 0.7) == 0.7
    assert safe_float(None, 0.7) == 0.7
    assert safe_float("", 0.7) == 0.7


def test_scout_normalize_article_survives_bad_score():
    """A non-numeric score from an external news API must not kill the batch."""
    # scout core imports filter_tool, which needs the optional scrapling package
    # (browser automation, not installed in the lightweight test env). Stub it:
    # normalize_article never touches it.
    import sys
    import types

    def _stub(name, **attrs):
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod
        return mod

    _stub("scrapling", Fetcher=type("Fetcher", (), {}))
    _stub("newspaper", Article=type("Article", (), {}))
    _stub("sumy")
    _stub("sumy.nlp")
    _stub("sumy.nlp.stemmers", Stemmer=type("Stemmer", (), {}))
    _stub("sumy.nlp.tokenizers", Tokenizer=type("Tokenizer", (), {}))
    _stub("sumy.parsers")
    _stub("sumy.parsers.plaintext", PlaintextParser=type("PlaintextParser", (), {}))
    _stub("sumy.summarizers")
    _stub("sumy.summarizers.lex_rank", LexRankSummarizer=type("LexRankSummarizer", (), {}))
    _stub("sumy.summarizers.lsa", LsaSummarizer=type("LsaSummarizer", (), {}))
    _stub("sumy.utils", get_stop_words=lambda lang: set())
    _stub("duckduckgo_search", DDGS=type("DDGS", (), {}))
    from agents.scout_agent.core import ScoutCore
    core = ScoutCore.__new__(ScoutCore)  # skip tool construction
    article = core.normalize_article(
        {"title": "X", "url": "https://example.com/a", "score": "high"},
        "ai",
        "TestSource",
    )
    assert article["relevance_score"] == 0.7


def test_memory_graph_survives_bad_count():
    from utils.memory_graph import build_graph
    graph = build_graph({"notes": {"count": "lots", "items": []}})
    hub = [n for n in graph["nodes"] if n["id"] == "layer:notes"]
    assert hub and hub[0]["count"] == 0
