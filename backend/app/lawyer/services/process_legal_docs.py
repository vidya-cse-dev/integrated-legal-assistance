from pathlib import Path
from pypdf import PdfReader

# Locate the legal document
PROJECT_ROOT = Path(__file__).resolve().parents[3]
PDF_PATH = (
    PROJECT_ROOT
    / "app"
    / "lawyer"
    / "knowledge_base"
    / "bns_2023.pdf"
)

def extract_text(pdf_path):
    reader = PdfReader(str(pdf_path))
    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text()

        if text:
            pages.append(f"\n[Page {page_number}]\n{text}")

    return "\n".join(pages)


def split_into_chunks(text, chunk_size=1000, overlap=150):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        start += chunk_size - overlap

    return chunks


if __name__ == "__main__":
    if not PDF_PATH.exists():
        raise FileNotFoundError(f"Legal PDF not found: {PDF_PATH}")

    legal_text = extract_text(PDF_PATH)
    chunks = split_into_chunks(legal_text)

    print("PDF:", PDF_PATH.name)
    print("Extracted characters:", len(legal_text))
    print("Total chunks:", len(chunks))

    if chunks:
        print("\nFirst chunk preview:\n")
        print(chunks[0][:500])