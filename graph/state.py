from typing import TypedDict, Optional, List, Dict, Any

class GraphState(TypedDict):
    # Core input
    user_input: str
    session_id: Optional[str]
    user_id: Optional[str]
    
    # Files (References only, NO raw bytes)
    file_paths: Optional[List[str]]
    file_kinds: Optional[List[str]]
    file_meta: Optional[Dict[str, Any]]
    uploaded_files: Optional[List[Any]]              # e.g. WhatsApp/Telegram media refs; must persist for router
    has_files: Optional[bool]                        # explicit flag from channel ingress
    
    # Session Tracking
    channel: Optional[str]                     # "web"|"whatsapp"|"telegram"|"api"
    sender_id: Optional[str]
    active_file_session: Optional[bool]
    file_session_step: Optional[str]           # "menu"|"target"|"features"|"running"|"done"
    
    # Intent / Router
    intent: Optional[str]
    intent_detail: Optional[str]
    chat_reply: Optional[str]
    attachment: Optional[str]                  # local file path for channel send (e.g. computer_use zip)
    voice_reply_path: Optional[str]            # TTS audio path when voice reply is generated
    route_confidence: Optional[float]
    route_source: Optional[str]                # "rules"|"llm"|"session"
    
    # Memory & Preferences
    memory_context: Optional[str]              # Unified context for System Prompt
    user_preferences: Optional[Dict[str, Any]] # Key-value user preferences
    report_language: Optional[str]             # "arabic"|"english"|"both"
    report_level: Optional[str]                # "simple"|"corporate"|"banking"
    
    # File Analysis (EDA & PDF)
    analysis_result: Optional[Dict[str, Any]]
    ui_component: Optional[str]
    
    # Research / Scout
    search_results: Optional[List[Dict[str, Any]]]
    articles: Optional[List[Dict[str, Any]]]
    scout_field: Optional[str]
    sub_fields: Optional[List[str]]
    queries: Optional[List[str]]
    topic_query_map: Optional[List[Dict[str, str]]]
    
    # Computer Use & Code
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
    
    # Task Execution
    pending_task_plan: Optional[str]        # filepath of pending MD
    task_execution_result: Optional[Dict[str, Any]]
    task_plan_channel: Optional[str]        # where plan was created
    task_stats: Optional[Dict[str, Any]]
    task_execution_log: Optional[List[Dict[str, Any]]]
    active_task_file: Optional[str]
    
    # Report
    report_content: Optional[str]
    report_data: Optional[Dict[str, Any]]
    report_path_word: Optional[str]
    report_path_pdf: Optional[str]
    report_template: Optional[str]
    
    # Briefing
    briefing_content: Optional[str]
    briefing_greeting: Optional[str]
    briefing_tasks: Optional[str]
    briefing_tasks_structured: Optional[List[Dict[str, Any]]]
    briefing_news: Optional[List[Dict[str, Any]]]
    briefing_emails: Optional[List[Dict[str, Any]]]
    briefing_report_word: Optional[str]
    briefing_report_pdf: Optional[str]
    
    # Scout Orchestration (Topic Report)
    scout_topics: Optional[List[str]]
    scout_max_articles: Optional[int]
    scout_articles_per_topic: Optional[Dict[str, List[Dict[str, Any]]]]
    scout_combined_articles: Optional[List[Dict[str, Any]]]
    scout_report_word: Optional[str]
    scout_report_pdf: Optional[str]
    scout_report_title: Optional[str]
    
    # Email
    email_results: Optional[List[Dict[str, Any]]]
    email_drafts: Optional[List[Dict[str, Any]]]
    
    # Meeting
    meeting_minutes: Optional[Dict[str, Any]]
    meeting_export_paths: Optional[Dict[str, Any]]
    
    # Memory
    memory_context: Optional[str] | Optional[Dict[str, Any]]
    memory_results: Optional[List[Dict[str, Any]]]
    user_profile: Optional[Dict[str, Any]]
    document_context: Optional[str]
    indexed_documents: Optional[List[str]]
    
    # Pipeline Control
    current_step: Optional[str]
    errors: Optional[List[str]]
    active_agents: Optional[List[str]]
    selected_model: Optional[str]
    selected_block: Optional[str]
    
    # Agent Chaining
    agent_queue: Optional[List[str]]
    current_agent: Optional[str]
    
    # Router Intelligence
    router_thinking: Optional[str]
    router_confidence: Optional[float]
    auto_searched: Optional[bool]
    max_results: Optional[int]
    
    # Live Status
    current_action: Optional[str]
    
    # Unified Pipeline Status (New)
    active_pipeline: Optional[List[str]]
    pipeline_log: Optional[List[Dict[str, Any]]]
    current_node: Optional[str]
    pipeline_started_at: Optional[float]
