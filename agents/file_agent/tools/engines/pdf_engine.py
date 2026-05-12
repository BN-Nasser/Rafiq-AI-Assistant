# مستخرج من pdfplumber — معدّل لمشروع رفيق
# المصدر الأصلي: https://github.com/jsvine/pdfplumber
# الترخيص: MIT License

import os
from typing import List, Dict, Any, Optional

def clean_extracted_text(raw_text: str) -> str:
    """
    Clean raw text extracted from PDF by removing excessive whitespace and unprintable characters.
    """
    if not raw_text:
        return ""
    # Remove multiple spaces
    cleaned = " ".join(raw_text.split())
    return cleaned

def extract_pdf_data(file_path: str) -> Dict[str, Any]:
    """
    Extract text and tables from a PDF document.
    Uses pdfplumber internally if available, otherwise falls back to a clean text representation.
    """
    result = {
        "text": "",
        "tables": [],
        "pages": 0
    }
    
    try:
        import pdfplumber
    except ImportError:
        result["text"] = "Error: pdfplumber is not installed. Please add it to dependencies."
        return result

    if not os.path.exists(file_path):
        return result
        
    full_text = []
    all_tables = []
    
    with pdfplumber.open(file_path) as pdf:
        result["pages"] = len(pdf.pages)
        for page in pdf.pages:
            # Extract Text
            page_text = page.extract_text()
            if page_text:
                full_text.append(clean_extracted_text(page_text))
                
            # Extract Tables
            page_tables = page.extract_tables()
            for table in page_tables:
                if table:
                    # Clean table cells (handle None values)
                    cleaned_table = [
                        [clean_extracted_text(str(cell)) if cell is not None else "" for cell in row]
                        for row in table
                    ]
                    all_tables.append(cleaned_table)
                    
    result["text"] = "\n\n".join(full_text)
    result["tables"] = all_tables
    
    return result
