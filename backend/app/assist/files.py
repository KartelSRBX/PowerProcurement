"""Text out of the files suppliers send (PDF, Excel, CSV, plain text), so pasting is not the only way in.
The text goes through the same reading step as a pasted answer, and a person still checks the result.
A scan or a photo has no text: it is prepared here for the model, which reads it as a picture."""

import csv
import io
from decimal import Decimal
from pathlib import PurePath

from app.ai.base import AIFile
from app.pipeline.service import PipelineError

MAX_BYTES = 7_000_000
MAX_CHARS = 19_000
MAX_PAGES = 30
MAX_SHEETS = 5
MAX_ROWS = 300
MAX_COLS = 30
MAX_SCAN_PAGES = 10  # each page of a scan is paid for as a picture
MAX_PIXELS = 60_000_000
IMAGE_EDGE = 2576  # the most the current models look at; anything larger only costs time
PHOTOS = {".jpg", ".jpeg", ".png", ".webp"}
KINDS = {".pdf", ".xlsx", ".xlsm", ".csv", ".txt"}


def _clip(text: str) -> str:
    text = text.strip()
    if len(text) > MAX_CHARS:
        return text[:MAX_CHARS] + "\n[text cut: the file is longer than the reader takes]"
    return text


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _pdf_pages(data: bytes) -> tuple[list[str], int]:
    """The text of the first MAX_PAGES pages ("" for a page that is only a picture) and the page count."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise PipelineError(
                "this PDF is password protected; open it, save a copy without a password, or paste the text"
            )
        return [(p.extract_text() or "").strip() for p in reader.pages[:MAX_PAGES]], len(reader.pages)
    except PipelineError:
        raise
    except (PyPdfError, ValueError, KeyError, RecursionError, OSError) as exc:
        raise PipelineError("this PDF could not be read; paste the text instead") from exc


def _pdf(data: bytes) -> str:
    pages, _ = _pdf_pages(data)
    if any(pages):
        return "\n\n".join(
            p or f"[page {n} is a picture and was not read]" for n, p in enumerate(pages, start=1)
        )
    raise PipelineError(
        "this PDF has no text layer (probably a scan); paste the text or enter the numbers by hand"
    )


def _cell(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        # Every digit a price has, never as 1.23e+06; 15 digits drop the noise of binary fractions.
        return format(Decimal(f"{v:.15g}"), "f")
    return str(v).strip()


def _xlsx(data: bytes) -> str:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - corrupt, password protected or not really xlsx
        raise PipelineError(
            "this Excel file could not be opened; save it as .xlsx without a password"
        ) from exc
    out: list[str] = []
    for ws in wb.worksheets[:MAX_SHEETS]:
        rows = []
        for n, row in enumerate(ws.iter_rows(values_only=True)):
            if n >= MAX_ROWS:
                rows.append("[more rows not read]")
                break
            cells = [_cell(c) for c in row[:MAX_COLS]]
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            out.append(f"Sheet: {ws.title}\n" + "\n".join(rows))
    wb.close()
    if not out:
        raise PipelineError(
            "this Excel file has no values to read (empty, or only formulas that were never calculated)"
        )
    return "\n\n".join(out)


def _csv(data: bytes) -> str:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = []
    try:
        for n, row in enumerate(csv.reader(io.StringIO(text), dialect)):
            if n >= MAX_ROWS:
                rows.append("[more rows not read]")
                break
            cells = [c.strip() for c in row[:MAX_COLS]]
            if any(cells):
                rows.append(" | ".join(cells))
    except csv.Error as exc:
        raise PipelineError("this CSV could not be read; paste the text instead") from exc
    return "\n".join(rows)


def _photo(data: bytes) -> AIFile:
    """Upright, no larger than the model looks at, and without the camera's data (place, time, phone)."""
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as img:
            if img.width * img.height > MAX_PIXELS:
                raise PipelineError("this photo is too large; save it smaller and try again")
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):  # see-through parts would turn black
                img = img.convert("RGBA")
                img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
            img = img.convert("RGB")
            img.thumbnail((IMAGE_EDGE, IMAGE_EDGE))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=90)
    except PipelineError:
        raise
    except Exception as exc:  # noqa: BLE001 - not a picture, or a damaged one
        raise PipelineError("this photo could not be opened; save it as JPG or PNG and try again") from exc
    return AIFile("image/jpeg", out.getvalue())


def scan(filename: str, data: bytes) -> AIFile | None:
    """The file for the model to look at, when it is a photo or a PDF without any text; None otherwise."""
    ext = PurePath(filename or "").suffix.lower()
    if not data or len(data) > MAX_BYTES:
        return None  # extract_text says what is wrong
    if ext in PHOTOS:
        return _photo(data)
    if ext != ".pdf":
        return None
    pages, count = _pdf_pages(data)
    if any(pages):
        return None
    if count > MAX_SCAN_PAGES:
        raise PipelineError(
            f"this scan has {count} pages, at most {MAX_SCAN_PAGES} are read; send only the offer"
        )
    return AIFile("application/pdf", data)


def label(filename: str) -> str:
    return f"[File: {PurePath(filename or '').name[:120]}]"


def extract_text(filename: str, data: bytes) -> str:
    name = PurePath(filename or "").name[:120]
    ext = PurePath(name).suffix.lower()
    if ext == ".xls":
        raise PipelineError("old .xls files are not read; save the sheet as .xlsx and try again")
    if ext in PHOTOS and data and len(data) <= MAX_BYTES:
        raise PipelineError("a photo has no text to read; paste the text or enter the numbers by hand")
    if ext not in KINDS | PHOTOS:
        raise PipelineError(
            "this file type is not read; use PDF, Excel (.xlsx), CSV or text, or paste the text"
        )
    if not data:
        raise PipelineError("the file is empty")
    if len(data) > MAX_BYTES:
        raise PipelineError(f"the file is larger than {MAX_BYTES // 1_000_000} MB")
    text = {".pdf": _pdf, ".xlsx": _xlsx, ".xlsm": _xlsx, ".csv": _csv}.get(ext, _decode)(data)
    text = _clip(text)
    if not text:
        raise PipelineError("no text could be read from this file")
    return f"{label(name)}\n{text}"
