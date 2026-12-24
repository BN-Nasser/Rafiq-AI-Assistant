import os
import pandas as pd
from dataclasses import dataclass, field
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)

from agents.file_agent.tools.read_errors import (
    FILE_MOVED,
    READ_FAILED,
    read_failure_sentence,
)

@dataclass
class FileMeta:
    kind: str = "none"  # "csv", "excel", "pdf", "word", "none"
    # Data features
    rows: int = 0
    columns: int = 0
    col_types: Dict[str, str] = field(default_factory=dict)
    missing_pct: float = 0.0
    numeric_cols: List[str] = field(default_factory=list)
    categorical_cols: List[str] = field(default_factory=list)
    # Document features
    pages: int = 0
    has_tables: bool = False
    language: str = "en"
    error: str = ""

def detect(file_path: str) -> FileMeta:
    """Detects file type and extracts high-level metadata."""
    meta = FileMeta()
    if not os.path.exists(file_path):
        meta.error = FILE_MOVED
        return meta
        
    ext = file_path.lower().split('.')[-1]
    
    try:
        if ext in ['csv', 'xlsx', 'xls']:
            meta.kind = "csv" if ext == "csv" else "excel"
            # Read only a small chunk for fast detection if large? 
            # We'll read all to get accurate missing_pct
            df = pd.read_csv(file_path) if ext == "csv" else pd.read_excel(file_path)
            meta.rows = len(df)
            meta.columns = len(df.columns)
            
            meta.numeric_cols = list(df.select_dtypes(include=['number']).columns)
            meta.categorical_cols = list(df.select_dtypes(include=['object', 'category', 'bool']).columns)
            
            total_cells = meta.rows * meta.columns
            if total_cells > 0:
                meta.missing_pct = float(df.isnull().sum().sum() / total_cells)
                
            for c in df.columns:
                meta.col_types[str(c)] = str(df[c].dtype)
                
        elif ext == 'pdf':
            meta.kind = "pdf"
            try:
                import pdfplumber
                with pdfplumber.open(file_path) as pdf:
                    meta.pages = len(pdf.pages)
                    # Check first 3 pages for tables as a quick heuristic
                    for i, page in enumerate(pdf.pages):
                        if i > 2: break
                        if page.extract_tables():
                            meta.has_tables = True
                            break
            except ImportError:
                pass
        elif ext in ['doc', 'docx']:
            meta.kind = "word"
            
    except Exception as e:
        # The exception's text can quote a cell from the user's file, so the
        # log keeps the type and the page gets a sentence in our words.
        logger.error("file detector failed (%s)", type(e).__name__)
        meta.error = read_failure_sentence(e)
        
    return meta
