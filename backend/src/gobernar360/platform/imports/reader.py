"""Reads the spreadsheets people have: CSV as Excel writes it in Spanish, and XLSX.

A cell is what the file holds (text, number, date); turning it into a field's value is in
`values`. Rows keep the number they have in the spreadsheet, which is what people look for.
"""

import csv
import io
import re
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime

from openpyxl import load_workbook

from gobernar360.core.errors import import_file_invalid

MAX_BYTES = 15 * 1024 * 1024
# What an XLSX may grow to once unpacked: a small file can hide a huge one.
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 200
# How far down a title or a logo can push the header.
HEADER_ROWS = 20
SEPARATORS = (";", ",", "\t", "|")
# How an old Excel file starts.
XLS_SIGNATURE = b"\xd0\xcf\x11\xe0"
# Number formats that show a fixed number of decimals: 1.10 typed in a column of codes.
FIXED_DECIMALS = re.compile(r"0\.(0+)")

Cell = str | int | float | date | None


@dataclass(frozen=True)
class Sheet:
    name: str
    # Every row from the first one of the sheet, blank ones included.
    rows: list[list[Cell]]


def normalized(value: str) -> str:
    """How headers compare: lower case, no accents, punctuation as spaces."""
    plain = unicodedata.normalize("NFKD", value.lower())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9%$]+", " ", plain).strip()


def cell_text(cell: Cell) -> str:
    """A cell as a person reads it in the spreadsheet."""
    if cell is None:
        return ""
    if isinstance(cell, date):
        return cell.strftime("%d/%m/%Y")
    if isinstance(cell, float):
        return str(int(cell)) if cell.is_integer() else repr(cell)
    return str(cell)


def read_file(name: str, content: bytes) -> list[Sheet]:
    """The sheets with something in them. Raises `import_file_invalid` with why it cannot."""
    if content.startswith(XLS_SIGNATURE) or name.lower().endswith(".xls"):
        raise import_file_invalid("old_excel")
    sheets = _read_xlsx(content) if content.startswith(b"PK") else [_read_csv(content)]
    sheets = [sheet for sheet in sheets if sheet.rows]
    if not sheets:
        raise import_file_invalid("empty")
    return sheets


def _trimmed(rows: list[list[Cell]]) -> list[list[Cell]]:
    """Without the blank rows and columns spreadsheets drag at the end."""
    rows = [list(row) for row in rows]
    for row in rows:
        while row and row[-1] is None:
            row.pop()
    while rows and not rows[-1]:
        rows.pop()
    if any(len(row) > MAX_COLUMNS for row in rows):
        raise import_file_invalid("too_many_columns", limit=MAX_COLUMNS)
    return rows


def _too_many() -> Exception:
    return import_file_invalid("too_many_rows", limit=MAX_ROWS)


def _clean(value: str) -> str | None:
    return value.strip() or None


def _decoded(content: bytes) -> str:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16", errors="replace")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # What Excel writes in Windows. Every byte has a meaning in Latin-1, its subset.
        return content.decode("cp1252", errors="replace")


def _separator(content: str) -> str:
    """The separator that splits the first rows into the most columns, alike."""
    sample = "\n".join(content.splitlines()[:50])

    def score(separator: str) -> tuple[int, int]:
        widths = Counter(
            len(row) for row in csv.reader(io.StringIO(sample), delimiter=separator) if len(row) > 1
        )
        if not widths:
            return (0, 0)
        width, rows = widths.most_common(1)[0]
        return (rows, width)

    return max(SEPARATORS, key=score)


def _read_csv(content: bytes) -> Sheet:
    if b"\x00" in content and not content.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise import_file_invalid("not_a_spreadsheet")
    decoded = _decoded(content)
    rows: list[list[Cell]] = []
    try:
        for row in csv.reader(io.StringIO(decoded, newline=""), delimiter=_separator(decoded)):
            rows.append([_clean(value) for value in row])
            # The header and what is above it are not counted.
            if len(rows) > MAX_ROWS + HEADER_ROWS:
                raise _too_many()
    except csv.Error as error:
        raise import_file_invalid("not_a_spreadsheet") from error
    return Sheet("", _trimmed(rows))


def _xlsx_value(cell: object) -> Cell:
    value = getattr(cell, "value", None)
    if isinstance(value, bool):
        return "sí" if value else "no"
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date | int):
        return value
    if isinstance(value, float):
        fixed = FIXED_DECIMALS.fullmatch(getattr(cell, "number_format", "") or "")
        # A code such as 1.10 is stored as 1.1: only its format tells them apart. Never when
        # the format hides decimals: an amount must not lose them here.
        shown = f"{value:.{len(fixed[1])}f}" if fixed and len(fixed[1]) <= 2 else None
        return shown if shown is not None and float(shown) == value else value
    return None if value is None else _clean(str(value))


def _read_xlsx(content: bytes) -> list[Sheet]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise import_file_invalid("too_large", limit=MAX_BYTES // 1024 // 1024)
        # Formulas are read as the value the spreadsheet last worked out.
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise import_file_invalid("not_a_spreadsheet") from error
    sheets = []
    for worksheet in workbook.worksheets:
        rows: list[list[Cell]] = []
        blank = 0
        # Some programs declare every column of Excel as used; without that, rows are read as
        # far as they go.
        worksheet.reset_dimensions()
        for cells in worksheet.iter_rows():
            row = [_xlsx_value(cell) for cell in cells]
            # A sheet formatted to the last row of Excel has a million blank ones.
            blank = 0 if any(value is not None for value in row) else blank + 1
            if blank > MAX_ROWS:
                break
            rows.append(row)
            if len(rows) - blank > MAX_ROWS + HEADER_ROWS:
                raise _too_many()
        sheets.append(Sheet(worksheet.title, _trimmed(rows)))
    workbook.close()
    return sheets


def header_row(sheet: Sheet, known: set[str]) -> int:
    """The row of the sheet (from 1) that is most likely the header.

    The one with most headers known to the kind of file; with none, the first one that fills
    at least half of the sheet's width, which a title does not.
    """
    candidates = sheet.rows[:HEADER_ROWS]
    matches = [
        sum(normalized(cell_text(cell)) in known for cell in row if cell is not None)
        for row in candidates
    ]
    if any(matches):
        return matches.index(max(matches)) + 1
    width = max(len(row) for row in sheet.rows)
    for number, row in enumerate(candidates, start=1):
        if sum(cell is not None for cell in row) * 2 >= width:
            return number
    return 1
