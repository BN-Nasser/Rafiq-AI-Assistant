import base64
import os
import json
import re
from anthropic import Anthropic
from agents.computer_use_agent.tools.screen import take_screenshot

class VisualBrowser:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    def see_and_describe(self, context: str = "") -> str:
        screenshot_path = take_screenshot()
        with open(screenshot_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")
        
        response = self.client.messages.create(
            model="claude-3-sonnet-20240229",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": image_data}},
                    {"type": "text", "text": f"Describe the screen contents. Context: {context}"}
                ]
            }]
        )
        return response.content[0].text

    def find_element(self, element_description: str) -> dict:
        screenshot_path = take_screenshot()
        with open(screenshot_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")
        
        prompt = f"Where is the '{element_description}'? Return JSON: {{\"x\": int, \"y\": int, \"found\": bool}}"
        response = self.client.messages.create(
            model="claude-3-sonnet-20240229",
            max_tokens=512,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": image_data}},
                    {"type": "text", "text": prompt}
                ]
            }]
        )
        
        match = re.search(r'\{.*\}', response.content[0].text, re.DOTALL)
        if not match:
            return {"found": False}
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            return {"found": False}

visual_browser = VisualBrowser()
