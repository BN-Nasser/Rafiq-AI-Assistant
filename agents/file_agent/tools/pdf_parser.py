import os
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import logging

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

__all__ = ["PDFContent", "parse_pdf", "extract_tables"]

logger = logging.getLogger(__name__)

from agents.file_agent.tools.read_errors import (
    FILE_MOVED,
    READ_FAILED,
    read_failure_sentence,
)

@dataclass
class PDFContent:
    text: str = ""
    tables: List[pd.DataFrame] = field(default_factory=list)
    pages_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    language: str = "en"
    error: Optional[str] = None

def detect_language(text: str) -> str:
    if not text: return "en"
    arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
    english_chars = sum(1 for c in text if '\u0041' <= c <= '\u005A' or '\u0061' <= c <= '\u007A')
    
    total = arabic_chars + english_chars
    if total == 0: return "en"
    
    ratio = arabic_chars / total
    if ratio > 0.7: return "ar"
    if ratio < 0.3: return "en"
    return "mixed"

def extract_tables(file_path: str) -> List[pd.DataFrame]:
    if not pdfplumber or not os.path.exists(file_path):
        return []
    
    extracted = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    if table and len(table) > 1:
                        # Clean table
                        clean_data = [[str(cell).strip() if cell else "" for cell in row] for row in table]
                        # Remove empty rows
                        clean_data = [row for row in clean_data if any(cell != "" for cell in row)]
                        if len(clean_data) > 1:
                            df = pd.DataFrame(clean_data[1:], columns=clean_data[0])
                            extracted.append(df)
    except Exception as e:
        logger.error(f"Error extracting tables: {e}")
    return extracted

def parse_pdf(file_path: str) -> PDFContent:
    content = PDFContent()
    if not pdfplumber:
        content.error = "pdfplumber is not installed"
        return content
    if not os.path.exists(file_path):
        content.error = "File not found"
        return content
        
    try:
        with pdfplumber.open(file_path) as pdf:
            content.pages_count = len(pdf.pages)
            content.metadata = pdf.metadata or {}
            
            text_chunks = []
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_chunks.append(page_text)
                    
            content.text = "\n\n".join(text_chunks)
            content.language = detect_language(content.text)
            
        content.tables = extract_tables(file_path)
    except Exception as e:
        logger.error("PDF parsing failed (%s)", type(e).__name__)
        content.error = read_failure_sentence(e)
        
    return content
