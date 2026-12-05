"""A dataset as a spreadsheet, for whoever works with one."""

import io
from collections.abc import Sequence
from datetime import date, datetime

import xlsxwriter

from gobernar360.platform.open_data.contract import DATE, INTEGER, STRING, DatasetColumn

# The same data gives the same file: its date is not that of the moment it was made.
_MADE = datetime(2000, 1, 1)
_NARROW, _WIDE = 12, 60


def xlsx_file(
    title: str, columns: Sequence[DatasetColumn], rows: Sequence[Sequence[str | int | float | None]]
) -> bytes:
    """Numbers as numbers, dates as dates and texts as texts, whatever they look like: nothing
    is run as a formula nor turned into a link."""
    buffer = io.BytesIO()
    with xlsxwriter.Workbook(buffer, {"in_memory": True}) as book:
        book.set_properties({"title": title, "created": _MADE})
        sheet = book.add_worksheet("Datos")
        formats = {
            DATE: book.add_format({"num_format": "dd/mm/yyyy"}),
            INTEGER: book.add_format({"num_format": "0"}),
        }
        header = book.add_format({"bold": True})
        for index, column in enumerate(columns):
            sheet.write_string(0, index, column.name, header)
            values = [row[index] for row in rows]
            for line, value in enumerate(values, start=1):
                if value is None:
                    continue
                if column.type == STRING:
                    sheet.write_string(line, index, str(value))
                elif column.type == DATE:
                    day = date.fromisoformat(str(value))
                    sheet.write_datetime(line, index, day, formats[DATE])
                else:
                    sheet.write_number(line, index, float(value), formats.get(column.type))
            longest = max([len(column.name), *(len(str(value)) for value in values)])
            sheet.set_column(index, index, min(max(longest + 2, _NARROW), _WIDE))
        sheet.freeze_panes(1, 0)
    return buffer.getvalue()
