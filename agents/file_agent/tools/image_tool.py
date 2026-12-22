from pathlib import Path
import sys
import numpy as np
from PIL import Image
import pytesseract
from agents.file_agent.tools.libs.deepdoc.vision.ocr import OCR

class ImageTool:
    def extract(self, file_path: str) -> str:
        from PIL import ImageOps, ImageFilter
        image = Image.open(file_path).convert("RGB")
        
        # Preprocessing for better OCR on screenshots
        gray = ImageOps.grayscale(image)
        # Increase contrast
        processed = ImageOps.autocontrast(gray)
        
        try:
            ocr = OCR()
            arr = np.array(image)[:, :, ::-1]
            results = ocr(arr)
            if results:
                lines = [item[1][0] for item in results if item and item[1] and item[1][0]]
                text = "\n".join(lines).strip()
                if text:
                    print(f"[DeepDoc OCR] Extracted {len(text)} characters")
                    return text
        except Exception as e:
            print(f"[DeepDoc Error] {e}")
            
        # Fallback to Tesseract with processed image
        text = pytesseract.image_to_string(processed).strip()
        print(f"[Tesseract OCR] Extracted {len(text)} characters")
        return text
