"""Read tabular source attachments from bytes already present on disk.

The industry-chain collector stores the response bytes separately from the
receipt.  This module deliberately has no network or filesystem access so that
callers can inspect an archived attachment without accidentally re-fetching it.
"""

from __future__ import annotations

from io import BytesIO
import re
from typing import Iterable, Iterator, List, Sequence
from urllib.parse import urlsplit
import zipfile


# Keep the runtime alias compatible with the Python 3.8 environment used by
# the collection scripts. Function annotations are postponed, but this alias
# is evaluated when the module is imported.
Table = List[List[str]]

_EXTENSIONS = {".pdf", ".xls", ".xlsx"}
_PDF_MAGIC = b"%PDF-"
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_TITLE = "第二批全国医养结合示范机构名单"

# These are the exact province/region headings used by the G11 attachment.
# Matching the complete heading keeps institution names that happen to contain
# a province name from changing the current region.
_REGIONS = frozenset(
    {
        "北京市",
        "天津市",
        "河北省",
        "山西省",
        "内蒙古自治区",
        "辽宁省",
        "吉林省",
        "黑龙江省",
        "上海市",
        "江苏省",
        "浙江省",
        "安徽省",
        "福建省",
        "江西省",
        "山东省",
        "河南省",
        "湖北省",
        "湖南省",
        "广东省",
        "广西壮族自治区",
        "海南省",
        "重庆市",
        "四川省",
        "贵州省",
        "云南省",
        "陕西省",
        "甘肃省",
        "青海省",
        "宁夏回族自治区",
        "新疆维吾尔自治区",
        "新疆生产建设兵团",
    }
)


def _normalise_cell(value: object) -> str:
    """Turn a spreadsheet/PDF cell into stable, human-readable text."""

    if value is None:
        return ""
    # PDF cells can contain line breaks when a cell wraps.  A single space is
    # the least surprising representation for that case.  Spreadsheet values
    # generally do not contain line breaks, but applying the same rule keeps the
    # table shape independent of the source format.
    return re.sub(r"\s+", " ", str(value)).strip()


def _normalise_table(rows: Iterable[Sequence[object]]) -> Table | None:
    """Normalise rows while retaining interior empty cells and column order."""

    normalised: list[list[str]] = []
    width = 0
    for row in rows:
        cells = [_normalise_cell(value) for value in row]
        # A completely empty row is workbook padding, not a business table row.
        if not any(cells):
            continue
        normalised.append(cells)
        width = max(width, len(cells))
    if not normalised:
        return None
    return [row + [""] * (width - len(row)) for row in normalised]


def _kind(body: bytes, url: str) -> str | None:
    """Select a supported reader from both URL suffix and file signature."""

    try:
        suffix = urlsplit(url).path.rsplit("/", 1)[-1].lower()
    except (TypeError, ValueError):
        suffix = ""
    suffix = "." + suffix.rsplit(".", 1)[-1] if "." in suffix else ""

    if body.startswith(_PDF_MAGIC):
        return ".pdf"
    if body.startswith(_OLE_MAGIC):
        return ".xls"
    # OOXML is a ZIP container.  Checking for xl/workbook.xml avoids treating
    # unrelated ZIP files such as DOCX attachments as spreadsheets.
    if body[:2] == b"PK":
        try:
            with zipfile.ZipFile(BytesIO(body)) as archive:
                if "xl/workbook.xml" in archive.namelist():
                    return ".xlsx"
        except (OSError, zipfile.BadZipFile):
            pass
    return suffix if suffix in _EXTENSIONS else None


def _pdf_tables(body: bytes) -> list[Table]:
    # Keep the dependency lazy.  The public site does not need PDF parsing and
    # should remain importable when the private data requirements are absent.
    try:
        import pdfplumber
    except ImportError:
        return []

    tables: list[Table] = []
    with pdfplumber.open(BytesIO(body)) as document:
        for page in document.pages:
            for rows in page.extract_tables() or ():
                table = _normalise_table(rows)
                if table is not None:
                    tables.append(table)
    return tables


def _xlsx_tables(body: bytes) -> list[Table]:
    from openpyxl import load_workbook

    workbook = load_workbook(BytesIO(body), read_only=True, data_only=True)
    try:
        tables: list[Table] = []
        for worksheet in workbook.worksheets:
            table = _normalise_table(worksheet.iter_rows(values_only=True))
            if table is not None:
                tables.append(table)
        return tables
    finally:
        workbook.close()


def _xls_tables(body: bytes) -> list[Table]:
    import xlrd

    workbook = xlrd.open_workbook(file_contents=body, on_demand=True)
    try:
        tables: list[Table] = []
        for sheet in workbook.sheets():
            rows = (sheet.row_values(index) for index in range(sheet.nrows))
            table = _normalise_table(rows)
            if table is not None:
                tables.append(table)
        return tables
    finally:
        workbook.release_resources()


def document_tables(body: bytes, url: str = "") -> list[Table]:
    """Return non-empty tables in a PDF, XLS, or XLSX attachment.

    Only the supplied bytes are read.  Ordinary PDF text is intentionally not
    projected because ``pdfplumber``'s table extractor returns no table for
    normal paragraphs.  Unsupported content returns an empty list.
    """

    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise TypeError("attachment body must be bytes-like")
    raw = bytes(body)
    kind = _kind(raw, url)
    if kind == ".pdf":
        return _pdf_tables(raw)
    if kind == ".xlsx":
        return _xlsx_tables(raw)
    if kind == ".xls":
        return _xls_tables(raw)
    return []


def _line_text(line: object) -> str:
    if isinstance(line, dict):
        value = line.get("text", "")
    else:
        value = line
    return re.sub(r"\s+", "", str(value or ""))


def _pdf_lines(page: object) -> Iterator[tuple[str, float]]:
    """Yield text lines and their left edge, with a compatibility fallback."""

    extract_lines = getattr(page, "extract_text_lines", None)
    if callable(extract_lines):
        try:
            for line in extract_lines(y_tolerance=5, return_chars=False) or ():
                yield _line_text(line), float(line.get("x0", 0))
            return
        except (AttributeError, TypeError, ValueError):
            pass
    text = getattr(page, "extract_text", lambda: "")() or ""
    for line in text.splitlines():
        value = _line_text(line)
        # Keep the one known wrapped suffix and punctuation-only middle-dot on
        # the preceding row when the installed pdfplumber lacks
        # ``extract_text_lines``.
        left = 90.0 if value in {"·", "院）"} or value.startswith("院）") else 122.0
        yield value, left


def demonstration_names(body: bytes) -> list[tuple[str, str]]:
    """Extract ``(region, institution)`` rows from the official G11 PDF.

    G11 is a title-and-list PDF rather than a bordered table.  Region headings
    carry across page breaks, and one institution wraps onto a second visual
    line.  The parser keeps that state and joins wrapped lines without inventing
    contacts, people, or other fields from ordinary document text.
    """

    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise TypeError("attachment body must be bytes-like")
    raw = bytes(body)
    if not raw.startswith(_PDF_MAGIC):
        return []

    try:
        import pdfplumber
    except ImportError:
        return []

    try:
        with pdfplumber.open(BytesIO(raw)) as document:
            if not document.pages:
                return []
            first_page_text = re.sub(r"\s+", "", document.pages[0].extract_text() or "")
            if _TITLE not in first_page_text:
                return []

            rows: list[tuple[str, str]] = []
            region: str | None = None
            for page in document.pages:
                for text, x0 in _pdf_lines(page):
                    if not text or text in {_TITLE, "附件2"}:
                        continue
                    if text in _REGIONS:
                        region = text
                        continue
                    # Page numbers are centered numeric-only lines.  A numeric
                    # institution name is not present in this official list.
                    if text.isdecimal():
                        continue
                    if region is None:
                        continue
                    # The wrapped Shandong name starts at the left margin
                    # (90pt), while regular rows start at 122pt.
                    if x0 < 118 and rows:
                        previous_region, previous_name = rows[-1]
                        rows[-1] = (previous_region, previous_name + text)
                    else:
                        rows.append((region, text))
            return rows
    except (OSError, ValueError, pdfplumber.PDFSyntaxError):
        return []


__all__ = ["document_tables", "demonstration_names"]
