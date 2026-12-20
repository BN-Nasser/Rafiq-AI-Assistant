import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_text_from_file(path: str, max_chars: int = 20000) -> str:
    """Extract plain text from common document formats.
    Returns a unicode string (possibly empty) trimmed to max_chars.
    """
    path = str(path)
    if not os.path.exists(path):
        return ""

    ext = Path(path).suffix.lower()
    try:
        if ext in ('.txt', '.md'):
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                data = f.read()
                return data[:max_chars]

        if ext == '.pdf':
            # Use DeepDoc OCR for PDFs (convert pages to images then OCR)
            try:
                from agents.file_agent.tools.libs.deepdoc.vision import init_in_out, OCR as DeepDocOCR
                import argparse
                import numpy as np

                class Args:
                    def __init__(self, inputs, output_dir="./.deepdoc_tmp"):
                        self.inputs = inputs
                        self.output_dir = output_dir

                args = Args(path, output_dir=os.path.join(os.path.dirname(path), '.deepdoc_tmp'))
                images, outputs = init_in_out(args)
                if not images:
                    return ""
                ocr = DeepDocOCR()
                texts = []
                for img in images:
                    try:
                        arr = np.array(img)
                        res = ocr(arr)
                        if res:
                            texts.extend([t for (_, (t, score)) in res if t])
                    except Exception as e:
                        # The traceback can quote the page being read, and the path
                        # can carry a person's name: log the kind and the error
                        # category only.
                        logger.error(
                            "DeepDoc OCR failed on a PDF page (error category: %s)",
                            type(e).__name__,
                        )
                        continue
                # cleanup temp outputs if any
                return ("\n\n".join(texts))[:max_chars]
            except Exception as e:
                logger.error(
                    "DeepDoc PDF OCR failed (error category: %s)", type(e).__name__
                )
                return ""

        if ext in ('.docx', '.doc'):
            try:
                import docx
                doc = docx.Document(path)
                paragraphs = [p.text for p in doc.paragraphs if p.text]
                return ("\n\n".join(paragraphs))[:max_chars]
            except Exception as e:
                logger.error(
                    "DOCX parsing failed (error category: %s)", type(e).__name__
                )
                return ""

        if ext in ('.png', '.jpg', '.jpeg', '.tiff', '.bmp'):
            # Use DeepDoc OCR for images exclusively
            try:
                from agents.file_agent.tools.libs.deepdoc.vision import OCR as DeepDocOCR
                import cv2
                import numpy as np

                ocr = DeepDocOCR()
                # read image with cv2 (BGR)
                img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    # try PIL as fallback for unusual files
                    from PIL import Image
                    img = np.array(Image.open(path).convert('RGB'))[:, :, ::-1]
                res = ocr(img)
                if res:
                    texts = [t for (_, (t, score)) in res if t]
                    return ("\n".join(texts))[:max_chars]
                return ""
            except Exception as e:
                logger.error(
                    "DeepDoc OCR failed (error category: %s)", type(e).__name__
                )
                return ""

        # Fallback: try binary decode
        try:
            with open(path, 'rb') as f:
                raw = f.read(max_chars)
                try:
                    return raw.decode('utf-8', errors='ignore')
                except Exception:
                    return ""
        except Exception:
            return ""

    except Exception as e:
        logger.error(
            "Unhandled parser error (error category: %s)", type(e).__name__
        )
        return ""


def summarize_text(text: str, max_length: int = 800) -> str:
    """Very small heuristic summarizer: returns the first N characters trimmed to a sentence break.
    This is intentionally lightweight; for high-quality summaries an LLM should be used.
    """
    if not text:
        return ""
    s = text.strip()
    if len(s) <= max_length:
        return s

    # Try to cut at sentence boundary
    cutoff = s.rfind('.', 0, max_length)
    if cutoff > 100:
        return s[:cutoff+1]
    return s[:max_length].rsplit('\n', 1)[0] + '...'
