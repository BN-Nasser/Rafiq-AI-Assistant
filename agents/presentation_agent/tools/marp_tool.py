import os
import re
import subprocess
from pathlib import Path
from typing import Dict, Any

from agents.presentation_agent.core import PresentationCore

class MarpTool:
    def __init__(self):
        self.core = PresentationCore()

    def generate_marp_output(self, slides_json: Dict[str, Any], format: str) -> str:
        title = slides_json.get("title", "Presentation")
        theme_input = slides_json.get("theme", "professional").lower()
        
        theme = "gaia"
        if theme_input == "light":
            theme = "default"
            
        md = f"---\nmarp: true\ntheme: {theme}\npaginate: true\n---\n\n"
        md += f"# {title}\n\n---\n\n"
        
        for i, slide in enumerate(slides_json.get("slides", [])):
            if i > 0:
                md += "---\n\n"
                
            slide_title = slide.get("title", "")
            slide_type = slide.get("slide_type", "content")
            content = slide.get("content", [])
            
            if slide_title:
                md += f"## {slide_title}\n\n"
                
            if slide_type == "two_column":
                md += '<div style="display: flex; justify-content: space-between;">\n'
                md += '<div style="flex: 1;">\n\n'
                mid = len(content) // 2
                for point in content[:mid]:
                    md += f"- {point}\n"
                md += '\n</div>\n<div style="flex: 1;">\n\n'
                for point in content[mid:]:
                    md += f"- {point}\n"
                md += '\n</div>\n</div>\n\n'
            elif slide_type == "title":
                for point in content:
                    md += f"**{point}**\n\n"
            else:
                for point in content:
                    md += f"- {point}\n"
            md += "\n"
            
        safe_title = re.sub(r'[^a-zA-Z0-9_\-]', '_', title)
        
        tmp_dir = Path("outputs/presentations/tmp")
        tmp_dir.mkdir(parents=True, exist_ok=True)
        
        tmp_md_path = tmp_dir / f"{safe_title}.md"
        with open(tmp_md_path, "w", encoding="utf-8") as f:
            f.write(md)
            
        output_path = self.core.get_output_path(f"{safe_title}.{format}")
        
        cmd = [
            "npx",
            "-y",
            "@marp-team/marp-cli@latest",
            str(tmp_md_path),
            f"--{format}",
            "-o",
            str(output_path)
        ]
        
        try:
            result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            if tmp_md_path.exists():
                os.remove(tmp_md_path)
            raise RuntimeError("Marp CLI timed out after 120s")
        except subprocess.CalledProcessError as e:
            if tmp_md_path.exists():
                os.remove(tmp_md_path)
            raise RuntimeError(f"Marp CLI failed with code {e.returncode}: {e.stderr}")
            
        if tmp_md_path.exists():
            os.remove(tmp_md_path)
            
        return str(output_path)
