import logging
import os
import tiktoken
from typing import Optional, List, Dict
from anthropic import Anthropic

logger = logging.getLogger("Rafiq.TokenJuice")

class TokenJuice:
    def __init__(self, max_tokens: int = 4000):
        self.max_tokens = max_tokens
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.encoder = tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        return len(self.encoder.encode(text))

    def squeeze(self, text: str, context: str = "", preserve_code: bool = True) -> str:
        token_count = self.count_tokens(text)
        if token_count <= self.max_tokens:
            return text

        ratio = self.max_tokens / token_count
        target_words = int(len(text.split()) * ratio * 0.8)

        prompt = f"Summarize and compress the following text to fit approximately {target_words} words.\n"
        if preserve_code:
            prompt += "Preserve all code blocks and technical identifiers.\n"
        prompt += f"Context: {context}\n\nText:\n{text[:50000]}"

        try:
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=self.max_tokens,
                messages=[{"role": "user", "content": prompt}]
            )
            return response.content[0].text
        except Exception as e:
            # A plain truncation is a real loss of detail, so say so rather than
            # letting the caller believe the text was summarised. Only the
            # exception type is logged: the message can quote the text itself.
            logger.warning(
                "Compression failed (%s); returning the first %d characters of the original text.",
                type(e).__name__,
                self.max_tokens * 4,
            )
            return text[:self.max_tokens * 4]

    def squeeze_code_output(self, output: str, max_lines: int = 60) -> str:
        lines = output.split("\n")
        if len(lines) <= max_lines:
            return output
        
        errors = [l for l in lines if any(w in l.lower() for w in ["error", "warning", "fail", "exception"])]
        result = [
            "--- Output Truncated ---",
            *lines[:20],
            "\n... [TRUNCATED MIDDLE] ...\n",
            *errors[:15],
            "\n... [TRUNCATED END] ...",
            *lines[-20:]
        ]
        return "\n".join(result)

    def build_summary_tree(self, documents: List[str], topic: str) -> Dict:
        tree = {
            "topic": topic,
            "global_summary": "",
            "sections": []
        }
        
        all_summaries = []
        for i, doc in enumerate(documents):
            summary = self.squeeze(doc, context=topic)
            all_summaries.append(summary)
            tree["sections"].append({
                "index": i,
                "summary": summary
            })
        
        tree["global_summary"] = self.squeeze("\n\n".join(all_summaries), context=f"Global overview of {topic}")
        return tree

token_juice = TokenJuice()
