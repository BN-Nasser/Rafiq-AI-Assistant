import logging
import os
import pandas as pd
from typing import Dict, Any, List, Optional
from agents.file_agent.tools.detector import detect, FileMeta
from agents.file_agent.tools.eda_engine import run_eda, EDAResult
from agents.file_agent.tools.pdf_parser import parse_pdf, extract_tables, PDFContent
from agents.file_agent.tools.read_errors import READ_FAILED, read_failure_sentence

logger = logging.getLogger(__name__)

class FileAnalysisResult:
    def __init__(self):
        self.meta: FileMeta = None
        self.eda: EDAResult = None
        self.pdf: PDFContent = None
        self.tables: List[pd.DataFrame] = []
        self.error: str = None
        self.ui_component: str = "default"

class FileCore:
    """
    Business logic for File Intelligence.
    Handles metadata extraction, EDA for data files, and PDF parsing.
    """

    def analyze_file(self, file_path: str, intent_detail: str, config: Dict[str, Any] = None) -> FileAnalysisResult:
        result = FileAnalysisResult()
        result.meta = detect(file_path)
        
        if result.meta.error:
            result.error = result.meta.error
            return result
            
        kind = result.meta.kind
        config = config or {}

        try:
            if kind in ["csv", "excel"]:
                df = pd.read_csv(file_path) if kind == "csv" else pd.read_excel(file_path)
                
                if intent_detail == "eda":
                    result.eda = run_eda(df, config.get("target_col"), config.get("feature_cols"), config)
                    result.ui_component = "eda_results"
                elif intent_detail == "menu":
                    result.ui_component = "data_menu"
                else:
                    result.ui_component = "data_menu"
                    
            elif kind == "pdf":
                if intent_detail == "summary":
                    result.pdf = parse_pdf(file_path)
                    result.ui_component = "pdf_results"
                elif intent_detail == "qa":
                    result.pdf = parse_pdf(file_path)
                    result.ui_component = "pdf_results"
                elif intent_detail == "extract":
                    result.tables = extract_tables(file_path)
                    result.ui_component = "pdf_results"
                elif intent_detail == "menu":
                    result.pdf = parse_pdf(file_path)
                    result.ui_component = "doc_menu"
                else:
                    result.pdf = parse_pdf(file_path)
                    result.ui_component = "doc_menu"
                    
            else:
                result.error = "Unsupported file type"
        except Exception as e:
            logger.error("file analysis failed (%s)", type(e).__name__)
            result.error = read_failure_sentence(e)
            
        return result

def analyze_file(file_path: str, intent_detail: str, config: Dict[str, Any] = None) -> FileAnalysisResult:
    """Helper function for backward compatibility."""
    return FileCore().analyze_file(file_path, intent_detail, config)
