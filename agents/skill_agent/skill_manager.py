import json
import uuid
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict
import chromadb

class SkillManager:
    def __init__(self, skills_dir: str = "data/skills", chroma_path: str = "data/memory"):
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        from utils.chromadb_singleton import get_chroma_client
        self.chroma_client = get_chroma_client(chroma_path)
        self.skills_collection = self.chroma_client.get_or_create_collection(name="rafiq_skills")

    def extract_skill(
        self, 
        task_description: str, 
        solution_steps: List[str], 
        code_used: Optional[str] = None, 
        success_metric: str = "",
        lessons_learned: List[str] = None,
        errors_encountered: List[str] = None
    ) -> str:
        skill_id = str(uuid.uuid4())
        steps_str = "\n".join([f"- {step}" for step in solution_steps])
        lessons_str = "\n".join([f"- {l}" for l in (lessons_learned or [])])
        errors_str = "\n".join([f"- {e}" for e in (errors_encountered or [])])
        
        skill_content = f"# Skill: {task_description}\n\n"
        skill_content += f"## ID\n{skill_id}\n\n"
        skill_content += f"## Date Acquired\n{datetime.now().isoformat()}\n\n"
        skill_content += f"## Steps\n{steps_str}\n\n"
        
        if errors_str:
            skill_content += f"## Errors Encountered & Fixed\n{errors_str}\n\n"
        if lessons_str:
            skill_content += f"## Lessons Learned\n{lessons_str}\n\n"
            
        skill_content += f"## Code\n```python\n{code_used or 'None'}\n```\n\n"
        skill_content += f"## Metric\n{success_metric}\n\n"
        skill_content += f"## Keywords\n{self._extract_keywords(task_description)}\n"

        skill_file = self.skills_dir / f"{skill_id}.md"
        skill_file.write_text(skill_content, encoding="utf-8")

        self.skills_collection.add(
            documents=[f"{task_description} {' '.join(solution_steps)} {lessons_str} {errors_str}"],
            ids=[skill_id],
            metadatas=[{
                "skill_id": skill_id,
                "task_type": self._classify_task(task_description),
                "created_at": datetime.now().isoformat()
            }]
        )
        return skill_id

    def record_error_pattern(self, task_context: str, failed_attempt: str, error_message: str, fix_applied: str):
        """Specifically records what NOT to do and how to fix it."""
        pattern_id = f"error_{uuid.uuid4().hex[:8]}"
        content = f"# Error Pattern: {task_context}\n\n"
        content += f"## Failed Attempt\n{failed_attempt}\n\n"
        content += f"## Error Message\n{error_message}\n\n"
        content += f"## Corrective Action\n{fix_applied}\n"
        
        file_path = self.skills_dir / f"{pattern_id}.md"
        file_path.write_text(content, encoding="utf-8")
        
        self.skills_collection.add(
            documents=[f"FAILED: {task_context} {error_message} {failed_attempt} FIX: {fix_applied}"],
            ids=[pattern_id],
            metadatas=[{"type": "error_pattern", "created_at": datetime.now().isoformat()}]
        )
        return pattern_id

    def find_relevant_skills(self, task: str, n: int = 3) -> List[Dict]:
        try:
            results = self.skills_collection.query(query_texts=[task], n_results=n)
            skills = []
            if results["ids"]:
                for i, skill_id in enumerate(results["ids"][0]):
                    skill_file = self.skills_dir / f"{skill_id}.md"
                    if skill_file.exists():
                        skills.append({
                            "skill_id": skill_id,
                            "content": skill_file.read_text(encoding="utf-8"),
                            "relevance_score": 1 - results["distances"][0][i] if results["distances"] else 0
                        })
            return skills
        except Exception:
            return []

    def compress_trajectory(self, full_trajectory: List[Dict]) -> Dict:
        key_steps = []
        decisions = []
        errors_fixed = []
        for step in full_trajectory:
            t = step.get("type")
            c = step.get("content", "")
            if t == "decision": decisions.append(c)
            elif t == "error_fix": errors_fixed.append(c)
            elif step.get("importance", 0) > 0.7: key_steps.append(c)
        
        return {
            "summary": f"Task completed in {len(full_trajectory)} steps",
            "key_decisions": decisions[:5],
            "errors_fixed": errors_fixed[:3],
            "critical_steps": key_steps[:5],
            "compressed": True
        }

    def _classify_task(self, description: str) -> str:
        keywords = {
            "code": ["code", "programming", "python", "function", "script"],
            "research": ["search", "information", "explain", "research"],
            "file": ["file", "excel", "pdf", "analyze", "document"],
            "email": ["email", "message", "send", "mail"]
        }
        desc_lower = description.lower()
        for category, words in keywords.items():
            if any(w in desc_lower for w in words): return category
        return "general"

    def _extract_keywords(self, text: str) -> str:
        words = text.split()
        return ", ".join(words[:5])

skill_manager = SkillManager()
