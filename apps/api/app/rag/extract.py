import csv
import io
import re
import zipfile
from pathlib import Path

from docx import Document as Docx
from pypdf import PdfReader

from app.core.config import get_settings

EXTENSIONS = {".pdf": "application/pdf",
              ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv"}


def validate(filename: str, data: bytes) -> str:
    """Returns the extension, or raises ValueError."""
    ext = Path(filename).suffix.lower()
    if ext not in EXTENSIONS:
        raise ValueError("Unsupported file type. Use PDF, DOCX, TXT, Markdown or CSV.")
    if not data:
        raise ValueError("File is empty")
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise ValueError(f"File exceeds {get_settings().max_upload_mb} MB")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ValueError("File content is not a PDF")
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist():
                    raise ValueError("File content is not a DOCX")
                if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
                    raise ValueError("DOCX expands to an unsafe size")
        except zipfile.BadZipFile as e:
            raise ValueError("File content is not a DOCX") from e
    if ext in (".txt", ".md", ".csv") and b"\x00" in data[:4096]:
        raise ValueError("File appears to be binary")
    return ext


def clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    """Returns [(page_number_or_None, text)]."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        pages = [(i, clean(p.extract_text() or "")) for i, p in enumerate(PdfReader(io.BytesIO(data)).pages, 1)]
    elif ext == ".docx":
        doc = Docx(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            parts += [" | ".join(c.text for c in row.cells) for row in table.rows]
        pages = [(None, clean("\n".join(parts)))]
    else:
        text = data.decode("utf-8-sig", errors="replace")
        if ext == ".csv":
            rows = csv.DictReader(io.StringIO(text))
            text = "\n".join("; ".join(f"{k}: {v}" for k, v in row.items() if k) for row in rows)
        pages = [(None, clean(text))]
    return [(n, t) for n, t in pages if t]
