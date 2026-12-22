"""Parse untrusted files into short, addressable evidence units."""

import re
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from docx.table import Table
from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024
MAX_CHUNKS = 300


class InvalidDocument(ValueError):
    pass


def sections(name: str, data: bytes):
    stream = BytesIO(data)
    ext = name.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        pdf = PdfReader(stream)
        if pdf.is_encrypted or len(pdf.pages) > 80:
            raise InvalidDocument("Use an unlocked PDF with up to 80 pages.")
        for i, page in enumerate(pdf.pages, 1):
            yield f"Page {i}", page.extract_text()
    elif ext == "docx":
        with ZipFile(stream) as archive:
            if sum(x.file_size for x in archive.infolist()) > 25_000_000:
                raise InvalidDocument("Expanded Word file exceeds 25 MB.")
        for i, block in enumerate(Document(stream).iter_inner_content(), 1):
            if isinstance(block, Table):
                for j, row in enumerate(block.rows, 1):
                    yield f"Table {i}, row {j}", " | ".join(c.text for c in row.cells)
            else:
                yield f"Paragraph {i}", block.text
    elif ext in ("txt", "md"):
        text = data.decode("utf-8-sig")
        if "\0" in text:
            raise InvalidDocument("Use plain UTF-8 text.")
        for i, line in enumerate(text.splitlines(), 1):
            yield f"Line {i}", line
    else:
        raise InvalidDocument("Choose a PDF, DOCX, TXT or Markdown file.")


def passages(name: str, data: bytes):
    if len(data) > MAX_BYTES:
        raise InvalidDocument("Files must be 5 MB or smaller.")
    items = []
    try:
        for location, body in sections(name, data):
            clean = " ".join(body.split())
            # Prefer short, complete sentences within a single locator.
            current = ""
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", clean):
                if current and len(current) + len(sentence) >= 240:
                    items.append((location, current))
                    current = ""
                while len(sentence) > 420:
                    cut = sentence.rfind(" ", 200, 421)
                    cut = cut if cut > 0 else 420
                    items.append((location, sentence[:cut]))
                    sentence = sentence[cut:].lstrip()
                    if len(items) > MAX_CHUNKS:
                        break
                current = (current + " " + sentence).strip()
                if len(items) > MAX_CHUNKS:
                    raise InvalidDocument("Split this file into smaller documents.")
            if current:
                items.append((location, current))
            if len(items) > MAX_CHUNKS:
                raise InvalidDocument("Split this file into smaller documents.")
    except InvalidDocument:
        raise
    except Exception as exc:
        raise InvalidDocument("Cannot read this file. Check the format and encoding.") from exc
    if not items:
        raise InvalidDocument("No text found. Scanned files require OCR first.")
    return items
