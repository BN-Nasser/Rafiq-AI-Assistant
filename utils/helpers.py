import json
from langchain_openai import ChatOpenAI
from config.config import get_active_profile

def get_llm(temperature: float = 0.7, max_tokens: int = 4000) -> ChatOpenAI:
    """Returns the LangChain ChatOpenAI instance based on the active profile."""
    profile = get_active_profile()
    
    return ChatOpenAI(
        model=profile["model_name"],
        api_key=profile["api_key"] or "local-key",
        base_url=profile["base_url"],
        temperature=temperature,
        max_tokens=max_tokens,
    )

def parse_json_response(text: str | dict | list) -> dict | list:
    """Robustly parse a JSON response from an LLM, trying multiple extraction strategies."""
    if isinstance(text, (dict, list)):
        return text
    if text is None:
        raise ValueError("Failed to parse JSON from response: empty input")
    text = str(text)
    text = text.strip()
    
    # Strategy 1: Clean markdown fences
    if "```json" in text:
        content = text.split("```json")[1]
        content = content.split("```")[0].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            text = content # proceed with extracted string
    elif "```" in text:
        content = text.split("```")[1]
        content = content.split("```")[0].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            text = content

    # Strategy 2: Raw parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
        
    # Strategy 3: Find balanced { and } (for concatenated objects)
    start_idx = text.find("{")
    if start_idx != -1:
        bracket_count = 0
        in_string = False
        quote_char = None
        escape = False
        for i in range(start_idx, len(text)):
            char = text[i]
            if (char == '"' or char == "'") and not escape:
                if not in_string:
                    in_string = True
                    quote_char = char
                elif char == quote_char:
                    in_string = False
                    quote_char = None
            
            if not in_string:
                if char == "{":
                    bracket_count += 1
                elif char == "}":
                    bracket_count -= 1
                    if bracket_count == 0:
                        potential_json = text[start_idx : i + 1]
                        try:
                            # Try parsing, but also handle single quotes if necessary
                            try:
                                return json.loads(potential_json)
                            except json.JSONDecodeError:
                                # Last ditch: replace single quotes with double if it looks like a simple dict
                                fixed_json = potential_json.replace("'", '"')
                                return json.loads(fixed_json)
                        except Exception:
                            pass
            escape = (char == "\\" and not escape)

    # Strategy 4: Fallback to last-ditch substring search
    start_idx = text.find("{")
    end_idx = text.rfind("}")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        try:
            return json.loads(text[start_idx:end_idx+1])
        except json.JSONDecodeError:
            pass
            
    # Strategy 5: Find first [ and last ]
    start_idx = text.find("[")
    end_idx = text.rfind("]")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        try:
            return json.loads(text[start_idx:end_idx+1])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Failed to parse JSON from response:\n{text[:200]}...")

def truncate(text: str, max_chars: int = 5000) -> str:
    """Safe text truncation."""
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "... [TRUNCATED]"

import threading
_embedding_model_instance = None
_embedding_lock = threading.Lock()

def get_embedding_model():
    """
    Returns a unified Singleton instance of SentenceTransformerEmbeddingFunction 
    to save RAM and avoid loading the model multiple times.
    Thread-safe via lock to prevent double-loading race conditions.
    """
    global _embedding_model_instance
    if _embedding_model_instance is not None:
        return _embedding_model_instance
    
    with _embedding_lock:
        # Double-check inside lock (another thread may have set it)
        if _embedding_model_instance is not None:
            return _embedding_model_instance
        from chromadb.utils import embedding_functions
        import logging
        logging.getLogger(__name__).info("Loading Embedding Model into Global Singleton...")
        _embedding_model_instance = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="paraphrase-multilingual-MiniLM-L12-v2"
        )
    return _embedding_model_instance

def get_sentence_transformer():
    """Returns the underlying SentenceTransformer model for direct encoding."""
    fn = get_embedding_model()
    if not hasattr(fn, '_model') or fn._model is None:
        fn(["init"]) # Force initialization
    return fn._model
