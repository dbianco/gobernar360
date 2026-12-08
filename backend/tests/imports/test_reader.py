"""Reading the spreadsheets people have."""

import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from gobernar360.core.errors import ApiError
from gobernar360.platform.imports import reader
from gobernar360.platform.imports.reader import Sheet, cell_text, header_row, read_file


def xlsx(*sheets: list[list], formats: dict[str, str] | None = None) -> bytes:
    """A workbook with those rows; `formats` gives the number format of some cells."""
    workbook = Workbook()
    for number, rows in enumerate(sheets):
        sheet = workbook.active if number == 0 else workbook.create_sheet(f"Hoja {number + 1}")
        for row in rows:
            sheet.append(row)
        for cell, number_format in (formats or {}).items():
            sheet[cell].number_format = number_format
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def rows(content: bytes, name: str = "a.csv") -> list[list]:
    [sheet] = read_file(name, content)
    return sheet.rows


def refused(content: bytes, name: str = "a.csv") -> tuple[int, str, str]:
    with pytest.raises(ApiError) as error:
        read_file(name, content)
    return error.value.status_code, error.value.code, error.value.message


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "latin-1", "utf-16"])
@pytest.mark.parametrize("separator", [";", ",", "\t", "|"])
def test_a_csv_is_read_whatever_wrote_it(encoding, separator):
    text = "\r\n".join(
        separator.join(row) for row in (("Código", "Área"), ("1", "Señalización"), ("2", "Ñandú"))
    )

    assert rows(text.encode(encoding)) == [
        ["Código", "Área"],
        ["1", "Señalización"],
        ["2", "Ñandú"],
    ]


def test_the_decimal_comma_does_not_split_a_file_separated_by_semicolons():
    content = "Partida;Importe\n1;1.000,50\n2;2.000,75\n"

    assert rows(content.encode())[1] == ["1", "1.000,50"]


def test_a_quoted_cell_keeps_its_separators_and_its_lines():
    assert rows(b'a;b\n"uno;\ndos";3\n') == [["a", "b"], ["uno;\ndos", "3"]]


def test_rows_keep_the_place_they_have_in_the_spreadsheet():
    # A title, a blank row and blank columns at the end, as exports have them.
    content = "Presupuesto;;;\n;;;\nCódigo;Importe;;\n\n1;2;;\n;;;\n;;;\n"

    assert rows(content.encode()) == [["Presupuesto"], [], ["Código", "Importe"], [], ["1", "2"]]


def test_an_xlsx_is_read_with_its_numbers_and_dates():
    content = xlsx([["Código", "Importe", "Mes"], ["01", 1234.56, datetime(2026, 10, 1)], [2, 3]])

    assert rows(content, "a.xlsx") == [
        ["Código", "Importe", "Mes"],
        ["01", 1234.56, date(2026, 10, 1)],
        [2, 3],
    ]


def test_a_code_typed_as_a_number_keeps_the_zero_it_shows():
    content = xlsx([[1.1, 1.1], [2.25, 2.255]], formats={"A1": "0.00", "B2": "0.00"})

    # The last one shows 2.26: what it holds is what counts.
    assert rows(content, "a.xlsx") == [["1.10", 1.1], [2.25, 2.255]]


def test_true_and_false_are_read_as_words():
    assert rows(xlsx([[True, False]]), "a.xlsx") == [["sí", "no"]]


def test_only_sheets_with_something_count():
    content = xlsx([[]], [["a"]], [["b"]])

    sheets = read_file("a.xlsx", content)

    assert [(sheet.name, sheet.rows) for sheet in sheets] == [
        ("Hoja 2", [["a"]]),
        ("Hoja 3", [["b"]]),
    ]


@pytest.mark.parametrize("content", [b"", b"\n\n", b";;\n;;\n", xlsx([[]])])
def test_a_file_with_nothing_in_it(content):
    assert refused(content) == (422, "import_file_empty", "It has no rows.")


def test_an_old_excel_file_says_how_to_save_it():
    message = "It is in the old Excel format (.xls): save it as .xlsx or .csv."

    assert refused(b"\xd0\xcf\x11\xe0rest", "a.csv") == (422, "import_file_old_excel", message)
    assert refused(b"a;b", "Presupuesto.XLS")[1] == "import_file_old_excel"


@pytest.mark.parametrize("content", [b"PKnot a zip", b"%PDF-1.4\x00\x01", b"\x89PNG\r\n\x00"])
def test_what_is_not_a_spreadsheet(content):
    assert refused(content) == (
        422,
        "import_file_not_a_spreadsheet",
        "It is not a spreadsheet (.xlsx or .csv).",
    )


def test_a_zip_that_is_not_a_workbook_is_not_a_spreadsheet():
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.txt", "hola")

    assert refused(buffer.getvalue(), "a.xlsx")[1] == "import_file_not_a_spreadsheet"


def test_a_small_file_that_unpacks_into_a_huge_one_is_not_opened(monkeypatch):
    monkeypatch.setattr(reader, "MAX_UNPACKED_BYTES", 1000)

    assert refused(xlsx([["a"]]), "a.xlsx") == (
        413,
        "import_file_too_large",
        "It is larger than 15 MB.",
    )


def test_how_many_rows_a_file_may_have(monkeypatch):
    monkeypatch.setattr(reader, "MAX_ROWS", 10)
    monkeypatch.setattr(reader, "HEADER_ROWS", 2)

    for make in (
        lambda count: "\n".join(["a;b"] * count).encode(),
        lambda count: xlsx([["a", "b"]] * count),
    ):
        assert len(rows(make(12))) == 12
        assert refused(make(13)) == (
            422,
            "import_file_too_many_rows",
            "It has more than 10 rows.",
        )


def test_a_sheet_formatted_to_the_bottom_is_read_as_far_as_it_has_something(monkeypatch):
    monkeypatch.setattr(reader, "MAX_ROWS", 10)
    monkeypatch.setattr(reader, "HEADER_ROWS", 2)

    assert rows(xlsx([["a"], *[[None]] * 5, ["b"]], formats={"A500": "0.00"}), "a.xlsx") == [
        ["a"],
        *[[]] * 5,
        ["b"],
    ]


def test_how_many_columns_a_file_may_have():
    wide = reader.MAX_COLUMNS

    for make in (
        lambda count: ";".join(["a"] * count).encode(),
        lambda count: xlsx([["a"] * count]),
    ):
        assert len(rows(make(wide))[0]) == wide
        assert refused(make(wide + 1)) == (
            422,
            "import_file_too_many_columns",
            "It has more than 200 columns.",
        )


def test_the_header_is_the_row_with_most_known_names():
    sheet = Sheet("", [["Código del municipio"], [], ["Código", "x"], ["Código", "Nombre"], ["1"]])

    assert header_row(sheet, {"codigo", "nombre"}) == 4


def test_with_no_known_name_the_header_is_the_first_row_as_wide_as_the_data():
    table = [["Cta.", "Denom.", "Imp."], ["1", "a", "2"]]

    assert header_row(Sheet("", [["Un título"], [], *table]), set()) == 3
    assert header_row(Sheet("", table), set()) == 1
    # Nothing looks like one.
    assert header_row(Sheet("", [*[["x"]] * 25, ["a", "b", "c"]]), set()) == 1


@pytest.mark.parametrize(
    ("cell", "text"),
    [
        (None, ""),
        ("01", "01"),
        (7, "7"),
        (7.0, "7"),
        (1.25, "1.25"),
        (date(2026, 3, 9), "09/03/2026"),
    ],
)
def test_a_cell_as_people_read_it(cell, text):
    assert cell_text(cell) == text
