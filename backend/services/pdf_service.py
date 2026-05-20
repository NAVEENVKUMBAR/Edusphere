import pdfplumber
import os

def extract_text(file_path: str) -> str:
    """Extract all text from a PDF file."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    
    text_parts = []
    with pdfplumber.open(file_path) as pdf: 
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    
    return "\n".join(text_parts)

def get_page_count(file_path: str) -> int:
    """Return the number of pages in a PDF."""
    with pdfplumber.open(file_path) as pdf:
        return len(pdf.pages)
