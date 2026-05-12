import logging
logging.basicConfig(level=logging.INFO, format='[%(name)s] %(message)s')

from agents.scout_agent.core import ScoutAgent, ScoutState

def test():
    agent = ScoutAgent()
    state = ScoutState(
        field="",
        sub_fields=[],
        queries=[],
        raw_results=[],
        search_mode="news",
        articles=[],
        report_path={},
        response="",
        max_results=10
    )
    
    # Step 1: setup
    print("=== SETUP ===")
    setup_result = agent.setup_node(state)
    state.update(setup_result)
    print(f"Topics: {state['sub_fields']}")
    print(f"Max: {state.get('max_results')}")
    
    # Step 2: search
    print("\n=== SEARCH ===")
    search_result = agent.search_node(state)
    state.update(search_result)
    raw = state.get("raw_results", [])
    print(f"Raw results: {len(raw)}")
    
    # Count per topic
    topic_counts = {}
    for r in raw:
        t = r.get("topic_tag", "?")
        topic_counts[t] = topic_counts.get(t, 0) + 1
    for t, c in topic_counts.items():
        print(f"  {t}: {c} articles")
    
    # Step 3: filter
    print("\n=== FILTER ===")
    filter_result = agent.filter_node(state)
    state.update(filter_result)
    articles = state.get("articles", [])
    print(f"Filtered articles: {len(articles)}")
    for a in articles[:5]:
        print(f"  [{a.get('topic_tag','?')}] {a.get('title','?')[:60]} | {a.get('source','?')}")

test()
