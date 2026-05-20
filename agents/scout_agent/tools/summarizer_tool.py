from typing import Dict, List
import re

from newspaper import Article
from sumy.nlp.stemmers import Stemmer
from sumy.nlp.tokenizers import Tokenizer
from sumy.parsers.plaintext import PlaintextParser
from sumy.summarizers.lex_rank import LexRankSummarizer
from sumy.summarizers.lsa import LsaSummarizer
from sumy.utils import get_stop_words


class SummarizerTool:
    def __init__(self):
        self.language = "english"
        self.stemmer = Stemmer(self.language)
        self.lsa = LsaSummarizer(self.stemmer)
        self.lexrank = LexRankSummarizer(self.stemmer)
        self.lsa.stop_words = get_stop_words(self.language)
        self.lexrank.stop_words = get_stop_words(self.language)

    def summarize_text(self, text: str, sentences: int = 3, method: str = "lsa") -> str:
        cleaned = self._clean_text(text)
        if len(cleaned.split()) < 30:
            return cleaned
        try:
            parser = PlaintextParser.from_string(cleaned, Tokenizer(self.language))
            use_method = self._resolve_method(cleaned, method)
            summarizer = self.lexrank if use_method == "lexrank" else self.lsa
            result = summarizer(parser.document, sentences)
            summary = " ".join([str(s) for s in result]).strip()
            if summary:
                return summary
        except Exception:
            pass
        return self._fallback_summary(cleaned, sentences)

    def summarize_url(self, url: str, sentences: int = 3) -> Dict:
        try:
            article = Article(url)
            article.download()
            article.parse()
            article.nlp()

            full_text = article.text or ""
            title = article.title or ""
            authors = article.authors or []
            date = str(article.publish_date or "")
            keywords = (article.keywords or [])[:5]

            if article.summary and len(article.summary.split()) > 20:
                summary = article.summary
            else:
                summary = self.summarize_text(full_text, sentences=sentences, method="auto")

            return {
                "title": title,
                "summary": summary,
                "keywords": keywords,
                "authors": authors,
                "date": date,
                "full_text": full_text[:20000],
                "success": True,
            }
        except Exception as e:
            return {
                "title": "",
                "summary": "",
                "keywords": [],
                "authors": [],
                "date": "",
                "full_text": "",
                "success": False,
                "error": str(e),
            }

    def extract_key_sentences(self, text: str, n: int = 5) -> List[str]:
        cleaned = self._clean_text(text)
        try:
            parser = PlaintextParser.from_string(cleaned, Tokenizer(self.language))
            result = self.lexrank(parser.document, n)
            return [str(s).strip() for s in result if str(s).strip()]
        except Exception:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
            return sentences[:n]

    def extract_keywords(self, text: str, n: int = 10) -> List[str]:
        cleaned = self._clean_text(text)
        try:
            article = Article("")
            article.set_text(cleaned)
            article.nlp()
            kws = article.keywords or []
            return kws[:n]
        except Exception:
            words = re.findall(r"\b[A-Za-z][A-Za-z0-9\-]{3,}\b", cleaned)
            unique = list(dict.fromkeys([w.lower() for w in words]))
            return unique[:n]

    def _resolve_method(self, text: str, method: str) -> str:
        if method in {"lsa", "lexrank"}:
            return method
        words = len(text.split())
        if words > 700:
            return "lexrank"
        return "lsa"

    def _clean_text(self, text: str) -> str:
        out = text or ""
        out = re.sub(r"http\S+", "", out)
        out = re.sub(r"\s+", " ", out)
        out = re.sub(r"[^\w\s.,!?\-]", "", out)
        return out.strip()

    def _fallback_summary(self, text: str, n: int) -> str:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 20]
        if not sentences:
            return text
        return " ".join(sentences[:n]).strip()
