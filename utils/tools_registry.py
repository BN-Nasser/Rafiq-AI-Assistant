import importlib
import logging

logger = logging.getLogger(__name__)

# Central Registry for all system tools
# This allows agents to share tools and enforces access control
TOOLS_REGISTRY = {
  "web_search": {
    "module": "agents.tools.web_search.web_search_tool",
    "function": "WebSearch", # Instantiates the search tool
    "available_to": ["scout", "chat", "dynamic"]
  },
  "pdf_parser": {
    "module": "agents.file_agent.tools.pdf_parser",
    "function": "parse_pdf",
    "available_to": ["file", "chat", "report"]
  },
  "eda_engine": {
    "module": "agents.file_agent.tools.eda_engine",
    "function": "run_eda",
    "available_to": ["file"]
  },
  "email_sender": {
    "module": "agents.email_agent.core", # update path if needed
    "function": "run",
    "available_to": ["email", "briefing"]
  }
}

def get_tool(tool_name: str, requesting_agent: str):
    """
    Dynamically loads and returns a tool if the requesting agent has permission.
    """
    if tool_name not in TOOLS_REGISTRY:
        logger.warning(f"Tool '{tool_name}' not found in registry.")
        return None
        
    tool_info = TOOLS_REGISTRY[tool_name]
    if requesting_agent not in tool_info["available_to"]:
        logger.warning(f"Access Denied: Agent '{requesting_agent}' is not authorized to use tool '{tool_name}'.")
        return None
        
    try:
        module = importlib.import_module(tool_info["module"])
        return getattr(module, tool_info["function"])
    except Exception as e:
        logger.error(f"Error loading tool '{tool_name}': {e}")
        return None
