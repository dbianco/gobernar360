"""Reading the files people upload as the data of a dataset."""

from datetime import date

import pytest

from gobernar360.core.errors import ApiError
from gobernar360.platform.open_data import files
from gobernar360.platform.open_data.contract import DatasetColumn
from gobernar360.platform.open_data.files import MAX_COLUMNS, MAX_ROWS, MAX_TEXT, Reading


def proposed(text, known=()):
    return files.propose(files.read(text), known)


def data(text, *readings):
    table = files.read(text)
    return list(files.convert(table, readings or files.propose(table)).rows)


def problems(action):
    with pytest.raises(ApiError) as caught:
        action()
    assert (caught.value.status_code, caught.value.code) == (422, "dataset_file_invalid")
    return [(e["line"], e["code"], e["column"], e["value"]) for e in caught.value.details]


@pytest.mark.parametrize(
    "text",
    [
        "Área,Monto total\nObras,1500.5\n",
        "Área;Monto total\r\nObras;1500,5\r\n",
        "Área\tMonto total\nObras\t1500,5",
        "\ufeffÁrea;Monto total\rObras;1500,5\r",
        # As spreadsheets leave them: empty columns and rows at the end, spaces.
        " Área ;Monto  total;;\n Obras ; 1500,5 ;;\n;;;\n\n",
    ],
)
def test_a_table_is_read_however_the_spreadsheet_saved_it(text):
    table = files.read(text)

    assert (table.headers, table.names) == (["Área", "Monto total"], ["area", "monto_total"])
    assert data(text) == [("Obras", 1500.5)]


def test_a_comma_inside_a_text_does_not_split_it():
    assert data('a,b\n"Obras, Salud",1\n') == [("Obras, Salud", 1)]
    assert data("a;b\nObras, Salud;1\n") == [("Obras, Salud", 1)]


def test_an_empty_cell_is_no_value_and_a_short_row_has_empty_cells():
    assert data("a,b\nx,\ny\n,3\n") == [("x", None), ("y", None), (None, 3)]


def test_what_was_downloaded_is_uploaded_as_it_was():
    """Our files put an apostrophe before what a spreadsheet would run as a formula."""
    assert data("a,b\n'=1+1,'normal'\n") == [("=1+1", "'normal'")]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", [(1, "no_rows", "", "")]),
        ("a,b\n", [(1, "no_rows", "", "")]),
        ("a,b\n,\n", [(1, "no_rows", "", "")]),
        ("a\0,b\n1,2\n", [(1, "not_a_table", "", "")]),
        (f'a,b\n"{"x" * 200_000}",1\n', [(2, "not_a_table", "", "")]),
        ("a,,c\n1,2,3\n", [(1, "unnamed_column", "2", "")]),
        ("Año,a,AÑO\n1,2,3\n", [(1, "duplicate_column", "AÑO", "")]),
        ("a,b\n1,2,3\n1,2\n1,2,4\n", [(2, "extra_cells", "", ""), (4, "extra_cells", "", "")]),
        (f"a\n{'x' * (MAX_TEXT + 1)}\n", [(2, "text_too_long", "a", "x" * 100)]),
    ],
)
def test_what_is_not_a_table_says_where(text, expected):
    assert problems(lambda: files.read(text)) == expected


def test_the_largest_file_is_read_and_one_more_is_not():
    header = ",".join(f"c{i}" for i in range(MAX_COLUMNS))
    assert len(files.read(f"{header}\n1\n").names) == MAX_COLUMNS
    assert problems(lambda: files.read(f"{header},x\n1\n")) == [
        (1, "too_many_columns", "", str(MAX_COLUMNS))
    ]
    assert len(files.read("a\n" + "1\n" * MAX_ROWS).rows) == MAX_ROWS
    assert problems(lambda: files.read("a\n" + "1\n" * (MAX_ROWS + 1))) == [
        (MAX_ROWS + 2, "too_many_rows", "", str(MAX_ROWS))
    ]
    assert files.read(f"a\n{'x' * MAX_TEXT}\n").rows


@pytest.mark.parametrize(
    ("cells", "kind", "values"),
    [
        (["2026-11-30", "2026-12-01"], "date", [date(2026, 11, 30), date(2026, 12, 1)]),
        (["30/11/2026", "1/12/2026"], "date", [date(2026, 11, 30), date(2026, 12, 1)]),
        (["31/11/2026"], "string", ["31/11/2026"]),
        (["12", "-3", "0"], "integer", [12, -3, 0]),
        (["1.5", "2"], "number", [1.5, 2]),
        (["1,5", "2"], "number", [1.5, 2]),
        (["1.234.567", "5"], "integer", [1234567, 5]),
        (["1.234,50", "5"], "number", [1234.5, 5]),
        (["5,00"], "integer", [5]),
        # A column is written one way: what one number shows is true of the others.
        (["1.250.300", "845.120", "95.400"], "integer", [1250300, 845120, 95400]),
        (["95,5", "1.250"], "number", [95.5, 1250]),
        (["1,5", "1.5"], "string", ["1,5", "1.5"]),
        # Codes and anything else are texts.
        (["007", "12"], "string", ["007", "12"]),
        (["12", "s/d"], "string", ["12", "s/d"]),
        (["1e5"], "string", ["1e5"]),
    ],
)
def test_what_a_column_is_is_worked_out_from_its_cells(cells, kind, values):
    text = "a;b\n" + "".join(f"{cell};x\n" for cell in cells)

    assert proposed(text)[0].type == kind
    assert [row[0] for row in data(text)] == values


def test_points_that_may_be_thousands_are_asked_about():
    """950, 1.234 and 12.500 are amounts in Argentina and would be 1.234 anywhere else."""
    text = "monto\n950\n1.234\n12.500\n"
    table = files.read(text)

    assert files.is_ambiguous(list(table.cells(0)))
    [reading] = files.propose(table)
    assert (reading.type, reading.points_are_thousands) == ("integer", True)
    assert data(text) == [(950,), (1234,), (12500,)]
    assert data(text, Reading("monto", "number")) == [(950,), (1.234,), (12.5,)]
    # Nobody is asked when another number of the column tells, nor can say otherwise.
    told = "monto\n1.250.300\n845.120\n"
    assert not files.is_ambiguous(list(files.read(told).cells(0)))
    assert data(told, Reading("monto", "number")) == [(1250300,), (845120,)]
    # A place is never a thousand degrees.
    [place] = proposed("latitud\n-32.365\n")
    assert (place.type, place.points_are_thousands) == ("number", False)


@pytest.mark.parametrize("cells", [["950"], ["1.5", "1.234"], ["0.123"], ["1.234,5"], []])
def test_other_points_are_not_asked_about(cells):
    assert not files.is_ambiguous(cells)


def test_whole_numbers_count_until_somebody_says_they_do_not():
    assert [r.count for r in proposed("casos;monto;area;dia\n3;1,5;Obras;2026-01-01\n")] == [
        True,
        False,
        False,
        False,
    ]


def test_what_was_said_of_a_column_is_kept_in_the_next_file():
    known = (
        DatasetColumn("nivel", "integer", "Nivel del cargo.", count=False, uploaded=True),
        DatasetColumn("codigo", "string", "Código.", uploaded=True),
        DatasetColumn("gasto", "number", "Gasto.", units="Pesos", count=False, uploaded=True),
    )
    nivel, codigo, gasto, nueva = proposed("nivel,codigo,gasto,Nueva\n3,12,5,7\n", known)

    assert nivel == Reading("nivel", "integer", "Nivel del cargo.", count=False)
    assert codigo == Reading("codigo", "string", "Código.")
    assert gasto == Reading("gasto", "number", "Gasto.", units="Pesos")
    assert nueva == Reading("nueva", "integer", "Nueva", count=True)
    # Unless the file does not allow it any more.
    [nivel] = proposed("nivel\nalto\n", known)
    assert nivel == Reading("nivel", "string", "Nivel del cargo.")


def test_every_cell_that_is_not_what_its_column_says_is_told():
    text = "dia;casos;monto\n2026-01-01;1;1,5\nayer;1,5;mucho\n"
    readings = (Reading("dia", "date"), Reading("casos", "integer"), Reading("monto", "number"))

    assert problems(lambda: data(text, *readings)) == [
        (3, "not_date", "dia", "ayer"),
        (3, "not_integer", "casos", "1,5"),
        (3, "not_number", "monto", "mucho"),
    ]
    many = "casos\n" + "x\n" * 80
    assert len(problems(lambda: data(many, Reading("casos", "integer")))) == files.MAX_ERRORS


@pytest.mark.parametrize(
    ("header", "cell", "personal"),
    [
        ("DNI del titular", "", True),
        ("Teléfono", "", True),
        ("Apellido", "", True),
        ("contacto", "ana@example.com", True),
        ("identificacion", "20-30222111-2", True),
        # The check digit is another, so it is some other number; and a company.
        ("identificacion", "20-30222111-3", False),
        ("proveedor", "30-50001091-2", False),
        ("nombre", "ESCUELA ALEM", False),
        ("identidad", "x", False),
    ],
)
def test_columns_that_may_be_of_people_are_told(header, cell, personal):
    table = files.read(f"{header};z\n{cell or 'x'};1\n")

    assert files.may_be_personal(table, 0) is personal


def test_what_is_kept_is_read_back_the_same():
    table = files.read("dia;casos;area\n2026-01-01;3;Obras\n;;\n;4;\n")
    content = files.convert(table, files.propose(table))

    again = files.content(files.stored(content, content.columns))

    assert (again.rows, again.columns) == (content.rows, content.columns)
    assert again.rows == [(date(2026, 1, 1), 3, "Obras"), (None, 4, None)]


def test_a_long_header_becomes_a_name_the_profile_takes():
    long = "cantidad de personas que participaron de los talleres de capacitacion laboral"
    [reading] = proposed(f"{long}\n12\n")

    assert (len(reading.name), reading.description) == (60, long)
    assert files.columns_of([reading])[0].name == reading.name
    assert [code for _, code, *_ in problems(lambda: files.read(f"{long} a;{long} b\n1;2\n"))] == [
        "duplicate_column"
    ]
