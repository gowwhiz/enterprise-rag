"""File extraction and section-preserving chunking. Text never crosses pages."""

import re
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from docx import Document
from pypdf import PdfReader

MAX_FILE = 8 * 1024 * 1024
MAX_TEXT = 300_000
MAX_CHUNKS = 500
SENTENCES = re.compile(r"(?<=[.?!])\s+(?=[A-Z0-9\[\u2022])|\n+")


def extract(name: str, data: bytes):
    if not data or len(data) > MAX_FILE:
        raise ValueError("Choose a nonempty file up to 8 MiB.")
    ext = Path(name).suffix.lower()
    if ext not in (".md", ".txt", ".pdf", ".docx"):
        raise ValueError("Choose a Markdown, TXT, text PDF or DOCX file.")
    try:
        if ext == ".pdf":
            pdf = PdfReader(BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 100:
                raise ValueError
            pages = [page.extract_text() or "" for page in pdf.pages]
        elif ext == ".docx":
            if sum(f.file_size for f in ZipFile(BytesIO(data)).infolist()) > 32 * 1024**2:
                raise ValueError
            doc = Document(BytesIO(data))
            parts = [
                ("# " if p.style and p.style.name.startswith("Heading") else "") + p.text
                for p in doc.paragraphs
            ]
            parts.extend(
                " | ".join(c.text for c in row.cells) for table in doc.tables for row in table.rows
            )
            pages = ["\n".join(parts)]
        else:
            pages = [data.decode("utf-8-sig")]
            if "\x00" in pages[0]:
                raise ValueError
    except Exception as exc:
        raise ValueError(
            "Cannot read file. Use UTF-8 text or an unencrypted document of up to 100 pages."
        ) from exc
    if not any(p.strip() for p in pages):
        raise ValueError("No text found. Run OCR on scanned PDFs first.")
    if sum(map(len, pages)) > MAX_TEXT:
        raise ValueError("Document exceeds 300,000 characters.")
    return [p.replace("\r\n", "\n").replace("\x00", "") for p in pages]


def sections(pages):
    for page, text in enumerate(pages, 1):
        heading, lines = "", []
        for line in text.splitlines():
            header = re.match(r"^#{1,6}\s+(.+)", line)
            if header:
                if any(lines):
                    yield page, heading, "\n".join(lines)
                heading, lines = header[1].strip()[:140], []
            elif line.strip():
                lines.append(line.strip())
        if lines:
            yield page, heading, "\n".join(lines)


def split_long(text, delimiters=("\n\n", "\n", ". ", " ")):
    # Bound recursion even for hundreds of kilobytes of continuous prose.
    if len(text) > 12000:
        while len(text) > 12000:
            split = text.rfind(" ", 6000, 12000)
            if split < 0:
                split = 12000
            yield from split_long(text[:split], delimiters)
            text = text[split:].lstrip()
    if len(text) <= 650:
        yield text
    elif not delimiters:
        for i in range(0, len(text), 600):
            yield text[i : i + 600]
    else:
        sep = delimiters[0]
        at = text.rfind(sep, 0, 640)
        if at > 220:
            cut = at + len(sep)
            yield text[:cut].strip()
            yield from split_long(text[cut:].strip(), delimiters)
        else:
            yield from split_long(text, delimiters[1:])


def chunks(pages, models):
    result = []
    for page, heading, text in sections(pages):
        units = [s for line in SENTENCES.split(text) for s in split_long(line) if s.strip()]
        if len(units) > 1500:
            raise ValueError("Too many sentences in one section. Split this file.")
        # Keep short sections intact. Prefer topic changes for longer passages.
        vectors = models.encode(units) if len(text) > 650 and len(units) > 1 else None
        current = ""
        for i, sentence in enumerate(units):
            shifted = (
                vectors is not None
                and i > 0
                and len(current) >= 300
                and np.dot(vectors[i - 1], vectors[i]) < 0.34
            )
            if current and (shifted or len(current) + len(sentence) + 1 > 650):
                result.append((page, heading, current))
                current = ""
            current = (current + " " + sentence).strip()
        if current:
            result.append((page, heading, current))
        if len(result) > MAX_CHUNKS:
            raise ValueError("Too many passages. Split this file.")
    if not result:
        raise ValueError("Include some text below the headings.")
    return result
