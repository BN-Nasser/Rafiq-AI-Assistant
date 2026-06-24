import re
from pathlib import Path
from typing import Dict, Any

from agents.presentation_agent.core import PresentationCore

class RevealTool:
    def __init__(self):
        self.core = PresentationCore()

    def generate_reveal_html(self, slides_json: Dict[str, Any]) -> str:
        title = slides_json.get("title", "Presentation")
        theme_input = slides_json.get("theme", "professional").lower()
        
        theme_css = "black.css"
        if theme_input == "light":
            theme_css = "white.css"
            
        html = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/reveal.js@5/dist/reset.css">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/reveal.js@5/dist/reveal.css">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/reveal.js@5/dist/theme/{theme_css}" id="theme">
  </head>
  <body>
    <div class="reveal">
      <div class="slides">
"""

        for slide in slides_json.get("slides", []):
            slide_title = slide.get("title", "")
            slide_type = slide.get("slide_type", "content")
            content = slide.get("content", [])
            
            html += "        <section>\n"
            if slide_title:
                html += f"          <h2>{slide_title}</h2>\n"
            
            if slide_type == "two_column":
                html += '          <div style="display: flex; justify-content: space-between;">\n'
                html += '            <div style="flex: 1; padding: 0 20px;">\n              <ul>\n'
                mid = len(content) // 2
                for point in content[:mid]:
                    html += f"                <li>{point}</li>\n"
                html += '              </ul>\n            </div>\n'
                html += '            <div style="flex: 1; padding: 0 20px;">\n              <ul>\n'
                for point in content[mid:]:
                    html += f"                <li>{point}</li>\n"
                html += '              </ul>\n            </div>\n'
                html += '          </div>\n'
            elif slide_type == "title":
                for point in content:
                    html += f"          <p>{point}</p>\n"
            else:
                html += "          <ul>\n"
                for point in content:
                    html += f"            <li>{point}</li>\n"
                html += "          </ul>\n"
                
            html += "        </section>\n"

        html += """      </div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/reveal.js@5/dist/reveal.js"></script>
    <script>
      Reveal.initialize({
        hash: true,
        transition: 'slide'
      });
    </script>
  </body>
</html>
"""
        safe_title = re.sub(r'[^a-zA-Z0-9_\-]', '_', title)
        filename = f"{safe_title}.html"
        output_path = self.core.get_output_path(filename)
        
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
            
        return str(output_path)
