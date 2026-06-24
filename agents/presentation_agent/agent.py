import json
import logging
from typing import Dict, Any, Optional

from agents.presentation_agent.core import PresentationCore
from agents.presentation_agent.tools.reveal_tool import RevealTool
from agents.presentation_agent.tools.marp_tool import MarpTool
from utils.model_router import get_model_router

logger = logging.getLogger("Rafiq.PresentationAgent")

class PresentationAgent:
    def __init__(self):
        self.core = PresentationCore()
        router = get_model_router()
        self.llm = router.get_llm_for_task("chat")

    async def generate_presentation(self, request_text: str) -> Dict[str, Any]:
        parsed = self.core.parse_user_request(request_text)
        
        slide_count = parsed["slide_count"]
        topic = parsed["topic"]

        base_prompt = f"""You are a professional presentation designer.
Create a structured presentation with {slide_count} slides based on this request: "{topic}".
Return ONLY valid JSON, no markdown fences, no explanation.
JSON Structure:
{{
  "title": "Presentation Title",
  "theme": "professional | dark | light",
  "slides": [
    {{
      "title": "Slide Title",
      "content": ["point 1", "point 2"],
      "slide_type": "title | content | two_column"
    }}
  ]
}}"""

        prompt = base_prompt
        slides_json = None
        
        for attempt in range(3):
            try:
                result = self.llm.invoke(prompt)
                
                content = ""
                if hasattr(result, 'content'):
                    if isinstance(result.content, list):
                        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in result.content)
                    else:
                        content = str(result.content)
                else:
                    content = str(result)
                    
                content = content.strip()
                if content.startswith("```json"):
                    content = content[7:]
                elif content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()
                
                parsed_data = json.loads(content)
                if self.core.validate_slides_json(parsed_data):
                    slides_json = parsed_data
                    break
                else:
                    prompt = base_prompt + "\n\nError: JSON structure was invalid or missing required keys. Please try again."
            except Exception as e:
                logger.warning(f"Failed to generate valid JSON on attempt {attempt + 1}: {e}")
                prompt = base_prompt + f"\n\nError parsing JSON: {str(e)}. Please try again and ensure output is ONLY valid JSON without fences."

        if not slides_json:
            raise ValueError("Failed to generate valid presentation JSON after 3 attempts.")

        return {
            "slides_json": slides_json,
            "available_templates": ["dark", "professional", "light", "minimal"],
            "status": "awaiting_user_confirmation",
            "agent": "presentation_agent"
        }

    def render_final(self, slides_json: dict, template: str, export_format: str) -> dict:
        slides_json["theme"] = template
        
        if export_format == "html":
            tool = RevealTool()
            file_path = tool.generate_reveal_html(slides_json)
        elif export_format in ["pptx", "pdf"]:
            tool = MarpTool()
            file_path = tool.generate_marp_output(slides_json, export_format)
        else:
            export_format = "html"
            tool = RevealTool()
            file_path = tool.generate_reveal_html(slides_json)
            
        import os
        filename = os.path.basename(file_path)

        return {
            "file_path": str(file_path),
            "format": export_format,
            "slide_count": len(slides_json.get("slides", [])),
            "download_url": f"/api/presentation/download/{filename}"
        }

async def run(state: dict) -> dict:
    try:
        agent = PresentationAgent()
        
        user_input = state.get("user_input", "")
        if not user_input:
            user_input = state.get("chat_reply", "")
            
        result = await agent.generate_presentation(user_input)
        
        state["presentation_result"] = result
        state["chat_reply"] = json.dumps(result)
        state["current_step"] = "presentation_done"
        
        return state
    except Exception as e:
        logger.error(f"PresentationAgent failed: {e}")
        state["chat_reply"] = "Sorry, an error occurred while generating the presentation."
        state["current_step"] = "presentation_error"
        return state
