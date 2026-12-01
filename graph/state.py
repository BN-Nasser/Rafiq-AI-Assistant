"""graph/state.py - the shared state dictionary that flows through every graph node.

What it does:
    Declares GraphState, a TypedDict. Each node reads what it needs and returns a
    dict of only the keys it changes; LangGraph merges that into the state.

Key groups (see the comments inside the class):
    input, files, session, router, memory, response, report, briefing, scout,
    file analysis, code and computer use, task, email and meeting, pipeline control,
    agent chaining, and the SSE emitter used to stream progress to the UI.

Built by: graph/state_factory.py (create_initial_state).
"""
from typing import TypedDict, Optional, List, Dict, Any


class GraphState(TypedDict):
    """All keys a node may read or write. Most values are Optional because a request fills them in step by step."""

    # --- input ---
    user_input: str
    session_id: Optional[str]
    user_id: Optional[str]
    channel: Optional[str]
    sender_id: Optional[str]

    # --- files ---
    file_paths: Optional[List[str]]
    file_kinds: Optional[List[str]]
    file_meta: Optional[Dict[str, Any]]
    uploaded_files: Optional[List[Any]]
    has_files: Optional[bool]

    # --- session ---
    active_file_session: Optional[bool]
    file_session_step: Optional[str]
    pending_task_plan: Optional[str]

    # --- router ---
    intent: Optional[str]
    intent_detail: Optional[str]
    selected_block: Optional[str]
    selected_feature: Optional[str]
    route_confidence: Optional[float]
    route_source: Optional[str]
    route_reasoning: Optional[str]
    router_thinking: Optional[str]
    router_confidence: Optional[float]
    auto_searched: Optional[bool]

    # --- memory ---
    memory_context: Optional[str | Dict[str, Any]]
    memory_results: Optional[List[Dict[str, Any]]]
    user_profile: Optional[Dict[str, Any]]
    user_preferences: Optional[Dict[str, Any]]
    document_context: Optional[str]
    indexed_documents: Optional[List[str]]

    # --- response ---
    chat_reply: Optional[str]
    group_persona: Optional[Dict[str, Any]]
    attachment: Optional[str]
    voice_reply_path: Optional[str]
    preferred_voice: Optional[str]
    is_voice_call: Optional[bool]

    # --- report ---
    report_language: Optional[str]
    report_level: Optional[str]
    report_content: Optional[str]
    report_data: Optional[Dict[str, Any]]
    report_path_word: Optional[str]
    report_path_pdf: Optional[str]
    report_template: Optional[str]

    # --- briefing ---
    briefing_content: Optional[str]
    briefing_greeting: Optional[str]
    briefing_tasks: Optional[str]
    briefing_tasks_structured: Optional[List[Dict[str, Any]]]
    briefing_news: Optional[List[Dict[str, Any]]]
    briefing_emails: Optional[List[Dict[str, Any]]]
    briefing_report_word: Optional[str]
    briefing_report_pdf: Optional[str]

    # --- scout ---
    scout_field: Optional[str]
    sub_fields: Optional[List[str]]
    queries: Optional[List[str]]
    topic_query_map: Optional[List[Dict[str, str]]]
    search_results: Optional[List[Dict[str, Any]]]
    articles: Optional[List[Dict[str, Any]]]
    scout_topics: Optional[List[str]]
    scout_max_articles: Optional[int]
    scout_articles_per_topic: Optional[Dict[str, List[Dict[str, Any]]]]
    scout_combined_articles: Optional[List[Dict[str, Any]]]
    scout_report_word: Optional[str]
    scout_report_pdf: Optional[str]
    scout_report_title: Optional[str]

    # --- file analysis ---
    analysis_result: Optional[Dict[str, Any]]
    ui_component: Optional[str]

    # --- code & computer ---
    computer_use_result: Optional[Dict[str, Any]]
    code_execution_result: Optional[Dict[str, Any]]
    requires_confirmation: Optional[bool]
    confirmed: Optional[bool]
    confirmation_message: Optional[str]
    sandbox_id: Optional[str]
    code_language: Optional[str]
    code_attempts: Optional[int]
    computer_use_failures: Optional[int]
    computer_use_aborted: Optional[bool]

    # --- task ---
    task_execution_result: Optional[Dict[str, Any]]
    task_plan_channel: Optional[str]
    task_stats: Optional[Dict[str, Any]]
    task_execution_log: Optional[List[Dict[str, Any]]]
    active_task_file: Optional[str]
    show_task_input: Optional[bool]

    # --- email & meeting ---
    email_results: Optional[List[Dict[str, Any]]]
    email_drafts: Optional[List[Dict[str, Any]]]
    meeting_minutes: Optional[Dict[str, Any]]
    meeting_export_paths: Optional[Dict[str, Any]]

    # --- pipeline control ---
    current_step: Optional[str]
    current_node: Optional[str]
    current_action: Optional[str]
    errors: Optional[List[str]]
    active_agents: Optional[List[str]]
    selected_model: Optional[str]
    active_pipeline: Optional[List[str]]
    pipeline_log: Optional[List[Dict[str, Any]]]
    pipeline_started_at: Optional[float]
    capabilities: Optional[Dict[str, Any]]

    # --- agent chaining ---
    agent_queue: Optional[List[str]]
    current_agent: Optional[str]
    max_results: Optional[int]

    # --- sse emitter ---
    emitter: Optional[Any]
