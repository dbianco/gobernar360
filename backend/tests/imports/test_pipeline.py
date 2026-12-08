"""The stages of an import, with a kind of file that exists only here: the pipeline knows no
dashboard. What each dashboard loads is tested with it."""

import csv
import io
from datetime import date
from decimal import Decimal

import pytest
from fastapi import APIRouter
from openpyxl import load_workbook
from sqlalchemy import func, select

from gobernar360.dashboards import registry
from gobernar360.dashboards.budget.models import Budget, Line
from gobernar360.dashboards.registry import DashboardModule
from gobernar360.platform.clock import get_today
from gobernar360.platform.imports import reader
from gobernar360.platform.imports.contract import (
    CREATED,
    REJECTED,
    SKIPPED,
    UPDATED,
    ControlTotal,
    ImportableEntity,
    ImportField,
    ImportOption,
    ImportPlan,
    Problem,
    RowResult,
    new_id,
)
from gobernar360.platform.imports.models import DataImport, DataImportChange, ImportTemplate
from tests.contract import trail
from tests.factories import admin_session, login, make_membership, make_municipality, make_user
from tests.imports.helpers import (
    API,
    apply,
    choose,
    post_file,
    rows,
    upload,
)

TODAY = date(2026, 10, 20)


def _check(ctx, source, options, today):
    """Each row is a budget line: a code and a name, of the budget of the year chosen."""
    budget = ctx.db.scalar(select(Budget))
    stored = {line.code: line for line in ctx.db.scalars(select(Line))}
    new, changed, results = [], [], []
    for row in source:
        code, name = str(row.cells["code"] or ""), str(row.cells["name"] or "")
        if name == "x":
            problem = Problem("invalid", "name", value=name)
            results.append(RowResult(row.line, REJECTED, code, [problem, Problem("required")]))
        elif code not in stored:
            new.append(
                Line(
                    id=new_id(),
                    budget_id=budget.id,
                    kind="expense",
                    code=code,
                    name=name + options["suffix"],
                    approved=Decimal("1.50"),
                )
            )
            results.append(RowResult(row.line, CREATED, code))
        elif stored[code].name != name:
            changed.append((stored[code], {"name": name}))
            results.append(RowResult(row.line, UPDATED, code))
        else:
            results.append(RowResult(row.line, SKIPPED, code))

    def write(writer):
        writer.create(new)
        if options["fail"]:
            raise RuntimeError("the last row")
        writer.update(changed)

    total = ControlTotal("Filas", Decimal(len(source)), "ARS")
    return ImportPlan(results, write, [total], [f"Son de {today.year}."])


ENTITY = ImportableEntity(
    kind="things",
    name="Cosas",
    description="Una fila por cosa.",
    options=lambda ctx, today: [
        ImportOption("suffix", "Agregado", "choice", "", (("", "Nada"), ("!", "Admiración"))),
        ImportOption("count", "Cantidad", "integer", 1),
        ImportOption("fail", "Fallar", "switch", False, hint="Para probar."),
    ],
    fields=lambda ctx: [
        ImportField("code", "Código", required=True, aliases=("cuenta", "nro. de cuenta")),
        ImportField("name", "Nombre", required=True),
        ImportField("note", "Nota"),
    ],
    check=_check,
    examples=lambda ctx: [{"code": "01", "name": "Una cosa"}, {"code": "02"}],
)
FILE = "Código;Nombre\n1;Uno\n2;Dos\n"


@pytest.fixture
def things(client):
    """A dashboard known only to these tests, whose files make budget lines."""
    registry.register(
        DashboardModule(
            key="demo",
            router=APIRouter(),
            get_summary=lambda ctx, as_of: [],
            importable=(ENTITY,),
        )
    )
    client.app.dependency_overrides[get_today] = lambda: TODAY
    yield
    registry.unregister("demo")


def _municipality(name="Noetinger"):
    municipality = make_municipality(name)
    with admin_session() as session, session.begin():
        session.add(Budget(municipality_id=municipality.id, year=2026))
    return municipality


def _enter(client, level="editor", email="ana@noetinger.test", municipality=None):
    municipality = municipality or _municipality()
    grants = {"demo": level} if level else {}
    make_membership(make_user(email), municipality, grants=grants, enable=["demo"])
    login(client, email)
    return municipality


def _upload(client, content=FILE, **more) -> dict:
    return upload(client, "things", content, dashboard="demo", **more)


def _lines() -> dict[str, str]:
    with admin_session() as session:
        return {line.code: line.name for line in session.scalars(select(Line))}


def _count(model) -> int:
    with admin_session() as session:
        return session.scalar(select(func.count()).select_from(model))


def _import_trail() -> list[dict]:
    """What the audit log says of the imports themselves, each step in its own request."""
    return [entry.changes for entry in trail() if entry.entity_type == "data_imports"]


# Reading the file


def test_an_uploaded_file_is_shown_checked_and_loads_nothing(client, things):
    _enter(client)

    draft = _upload(client, "Un título\n\nNro. de Cuenta;Obs;NOMBRE\n1;a;Uno\n2;;x\n")

    assert (draft["status"], draft["file_name"]) == ("draft", "archivo.csv")
    assert (draft["kind_name"], draft["author"]) == ("Cosas", "Ana")
    assert draft["settings"] == {
        "sheet": 0,
        "header_row": 3,
        "columns": {"code": 0, "name": 2},
        "options": {"suffix": "", "count": 1, "fail": False},
    }
    assert draft["columns"] == [
        {"index": 0, "header": "Nro. de Cuenta", "sample": ["1", "2"]},
        {"index": 1, "header": "Obs", "sample": ["a", ""]},
        {"index": 2, "header": "NOMBRE", "sample": ["Uno", "x"]},
    ]
    assert [(field["key"], field["required"]) for field in draft["fields"]] == [
        ("code", True),
        ("name", True),
        ("note", False),
    ]
    assert draft["options"][0] == {
        "key": "suffix",
        "label": "Agregado",
        "kind": "choice",
        "hint": "",
        "choices": [{"value": "", "label": "Nada"}, {"value": "!", "label": "Admiración"}],
    }
    assert draft["missing"] == []
    assert draft["preview"] == {
        "counts": {"created": 1, "updated": 0, "skipped": 0, "rejected": 1},
        "totals": [{"label": "Filas", "amount": "2.00", "currency": "ARS"}],
        "notes": ["Son de 2026."],
        "conflicts": 0,
    }
    undecided = {"conflicts": [], "decision": None}
    assert rows(client, draft) == [
        {"line": 4, "action": "created", "label": "1", "problems": []} | undecided,
        {
            "line": 5,
            "action": "rejected",
            "label": "2",
            "problems": [
                {"field": "Nombre", "message": "«x» no es válido."},
                {"field": None, "message": "Falta el dato."},
            ],
        }
        | undecided,
    ]
    assert _lines() == {}


def test_the_rows_are_listed_by_pages_and_by_what_becomes_of_them(client, things):
    _enter(client)
    draft = _upload(client, "Código;Nombre\n1;Uno\n2;x\n3;Tres\n4;x\n")

    def lines(**params):
        return [row["line"] for row in rows(client, draft, **params)]

    assert lines(limit=2, offset=1) == [3, 4]
    assert lines(action="rejected") == [3, 5]
    assert lines(action="updated") == []
    assert client.get(f"{API}/{draft['id']}/rows", params={"limit": 1}).json()["total"] == 4


def test_there_is_no_preview_until_every_required_column_is_chosen(client, things):
    _enter(client)

    draft = _upload(client, "Cta;Nombre\n1;Uno\n")

    assert (draft["missing"], draft["preview"]) == (["Código"], None)
    assert rows(client, draft) == []
    refused = client.post(f"{API}/{draft['id']}/apply")
    assert refused.status_code == 422
    assert refused.json()["error"] == {
        "code": "import_not_ready",
        "message": "The file has nothing to load yet.",
    }
    chosen = choose(client, draft, columns={"code": 0, "name": 1})
    assert chosen["missing"] == []
    assert chosen["preview"]["counts"]["created"] == 1


def test_a_column_without_a_name_is_told_by_its_letter(client, things):
    _enter(client)

    draft = _upload(client, "Código;Nombre;;x\n1;Uno;dos;tres\n")

    assert [column["header"] for column in draft["columns"]] == [
        "Código",
        "Nombre",
        "Columna C",
        "x",
    ]


def test_another_sheet_or_header_brings_its_own_columns(client, things):
    from tests.imports.test_reader import xlsx

    _enter(client)
    content = xlsx([["Nombre", "Código"], ["Uno", 1]], [["nada"], ["Código", "Nombre"], [7, "S"]])
    draft = _upload(client, content, name="a.xlsx")
    assert draft["sheets"] == ["Sheet", "Hoja 2"]
    assert draft["settings"]["columns"] == {"code": 1, "name": 0}

    moved = choose(client, draft, sheet=1, header_row=None, columns=None)

    assert moved["settings"]["header_row"] == 2
    assert moved["settings"]["columns"] == {"code": 0, "name": 1}
    assert [row["label"] for row in rows(client, moved)] == ["7"]
    # The same place: the columns already chosen stay.
    same = choose(client, moved, columns=None)
    assert same["settings"]["columns"] == {"code": 0, "name": 1}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"sheet": 1}, "The file has no such sheet or row."),
        ({"sheet": 1, "header_row": None}, "The file has no such sheet or row."),
        ({"header_row": 4}, "The file has no such sheet or row."),
        ({"columns": {"code": 2}}, "columns has a field or a column that does not exist."),
        ({"columns": {"age": 0}}, "columns has a field or a column that does not exist."),
        ({"columns": {"code": 0, "name": 0}}, "Each column can be used once."),
        ({"options": {"suffix": "?"}}, "suffix has a value it cannot have."),
        ({"options": {"count": "1"}}, "count has a value it cannot have."),
        ({"options": {"count": True}}, "count has a value it cannot have."),
        ({"options": {"fail": 1}}, "fail has a value it cannot have."),
    ],
)
def test_settings_the_file_cannot_have(client, things, changes, message):
    _enter(client)
    draft = _upload(client)

    response = client.put(f"{API}/{draft['id']}", json=draft["settings"] | changes)

    assert response.status_code == 422
    assert response.json()["error"] == {"code": "validation_error", "message": message}


def test_options_the_kind_does_not_have_are_dropped(client, things):
    _enter(client)
    draft = _upload(client)

    chosen = client.put(
        f"{API}/{draft['id']}", json=draft["settings"] | {"options": {"suffix": "!", "z": 1}}
    ).json()

    assert chosen["settings"]["options"] == {"suffix": "!", "count": 1, "fail": False}


def test_a_file_that_cannot_be_read_is_not_kept(client, things):
    _enter(client)

    response = post_file(client, "things", b"%PDF\x00", dashboard="demo")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "import_file_not_a_spreadsheet"
    assert _count(DataImport) == 0


def test_a_file_that_is_too_large_is_refused(client, things, monkeypatch):
    from gobernar360.platform.imports import router

    _enter(client)
    monkeypatch.setattr(router, "MAX_BYTES", len(FILE.encode()))
    assert post_file(client, "things", FILE, dashboard="demo").status_code == 201

    response = post_file(client, "things", FILE + " ", dashboard="demo")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "import_file_too_large"


# Applying it


def test_applying_loads_the_accepted_rows_and_says_who_did_it(client, things):
    _enter(client)
    draft = choose(client, _upload(client, FILE + "3;x\n"), options={"suffix": "!"})

    done = apply(client, draft)

    assert _lines() == {"1": "Uno!", "2": "Dos!"}
    assert (done["status"], done["author"]) == ("applied", "Ana")
    assert done["applied_at"] is not None
    with admin_session() as session:
        line = session.scalar(select(Line).limit(1))
        assert line.created_by == line.updated_by is not None
        record = session.scalar(select(DataImport))
        assert (record.content, record.status) == (None, "applied")
    # One entry for each record, and the import's own.
    entries = [(entry.entity_type, entry.action) for entry in trail()]
    assert entries.count(("budget_lines", "create")) == 2
    assert _import_trail() == [
        {"file_name": "archivo.csv", "kind": "things"},
        {
            "status": "applied",
            "counts": {"created": 2, "updated": 0, "skipped": 0, "rejected": 1},
        },
    ]


def test_a_failure_in_the_middle_leaves_no_row_loaded(client, things):
    _enter(client)
    draft = choose(client, _upload(client), options={"fail": True})

    with pytest.raises(RuntimeError, match="the last row"):
        client.post(f"{API}/{draft['id']}/apply")

    assert _lines() == {}
    assert _count(DataImportChange) == 0
    still = client.get(f"{API}/{draft['id']}").json()
    assert still["status"] == "draft"


def test_a_record_typed_while_the_file_is_written_stops_it(client, things):
    """Two rows with the code this kind of file does not look at twice stand for the record
    somebody typed after the last check."""
    _enter(client)
    draft = _upload(client, "Código;Nombre\n1;Uno\n2;Dos\n2;Otro\n")

    refused = client.post(f"{API}/{draft['id']}/apply")

    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "import_outdated")
    assert _lines() == {}


def test_the_same_file_again_changes_nothing(client, things):
    _enter(client)
    apply(client, _upload(client))

    again = _upload(client)

    assert again["preview"]["counts"] == {"created": 0, "updated": 0, "skipped": 2, "rejected": 0}
    refused = client.post(f"{API}/{again['id']}/apply")
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "import_not_ready")


def test_what_changed_since_the_file_was_checked_must_be_looked_at_again(client, things):
    _enter(client)
    first, second = _upload(client), _upload(client, "Código;Nombre\n1;Otro\n")
    apply(client, first)

    outdated = client.post(f"{API}/{second['id']}/apply")

    assert outdated.status_code == 409
    assert outdated.json()["error"] == {
        "code": "import_outdated",
        "message": "The data changed since the file was checked. Review it again.",
    }
    assert _lines()["1"] == "Uno"
    again = choose(client, second)
    assert again["preview"]["counts"]["updated"] == 1
    apply(client, again)
    assert _lines()["1"] == "Otro"


def test_a_finished_import_is_over(client, things):
    _enter(client)
    draft = _upload(client)
    apply(client, draft)
    url = f"{API}/{draft['id']}"

    for response in (
        client.get(url),
        client.put(url, json=draft["settings"]),
        client.delete(url),
        client.post(f"{url}/apply"),
        client.post(f"{url}/template", json={"name": "x"}),
    ):
        assert response.status_code == 409
        assert response.json()["error"] == {
            "code": "import_finished",
            "message": "The import was already applied, undone or abandoned.",
        }


def test_a_draft_can_be_abandoned(client, things):
    _enter(client)
    draft = _upload(client)

    assert client.delete(f"{API}/{draft['id']}").status_code == 204

    assert client.get(f"{API}/{draft['id']}").status_code == 404
    assert _count(DataImport) == 0


def test_the_rejected_rows_are_given_back_with_why(client, things):
    _enter(client)
    draft = _upload(client, "Título\nCódigo;Nombre;Nota\n1;Uno\n=2;x;ver; más\n3;x\n")

    def downloaded() -> list[list[str]]:
        response = client.get(f"{API}/{draft['id']}/rejected.csv")
        assert response.headers["content-type"].startswith("text/csv")
        return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))

    reason = "Nombre: «x» no es válido.; Falta el dato."
    expected = [
        ["Código", "Nombre", "Nota", "", "Fila", "Motivo"],
        ["'=2", "x", "ver", "más", "4", reason],
        ["3", "x", "", "", "5", reason],
    ]
    assert downloaded() == expected
    apply(client, draft)
    # The file is gone; what it could not load is not.
    assert downloaded() == expected


# Undoing it


def _undo(client, done):
    return client.post(f"{API}/{done['id']}/undo")


def test_undoing_takes_back_exactly_what_the_import_did(client, things):
    _enter(client)
    load_first = apply(client, _upload(client, "Código;Nombre\n1;Uno\n9;Nueve\n"))
    second = apply(client, _upload(client, "Código;Nombre\n1;Otro\n9;Nueve\n2;Dos\n"))
    assert _lines() == {"1": "Otro", "9": "Nueve", "2": "Dos"}

    undone = _undo(client, second)

    assert undone.status_code == 200, undone.text
    assert (undone.json()["status"], undone.json()["undone_at"] is not None) == ("undone", True)
    assert _lines() == {"1": "Uno", "9": "Nueve"}
    assert _import_trail()[-1] == {"status": "undone"}
    again = _undo(client, second)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "import_finished")
    assert _undo(client, load_first).status_code == 200
    assert _lines() == {}


@pytest.mark.parametrize("change", ["edited", "deleted"])
def test_an_import_whose_records_changed_is_not_undone(client, things, change):
    _enter(client)
    done = apply(client, _upload(client))
    with admin_session() as session, session.begin():
        line = session.scalar(select(Line).where(Line.code == "1"))
        if change == "edited":
            line.name = "A mano"
        else:
            session.delete(line)
    before = _lines()

    refused = _undo(client, done)

    assert refused.status_code == 409
    assert refused.json()["error"] == {
        "code": "import_changed",
        "message": "Some of what the import loaded was changed or used since, "
        "so it cannot be undone.",
    }
    assert _lines() == before


def test_a_record_changed_and_put_back_can_be_undone(client, things):
    _enter(client)
    done = apply(client, _upload(client))
    for name in ("A mano", "Uno"):
        with admin_session() as session, session.begin():
            session.scalar(select(Line).where(Line.code == "1")).name = name

    assert _undo(client, done).status_code == 200
    assert _lines() == {}


def test_a_draft_has_nothing_to_undo(client, things):
    _enter(client)

    assert _undo(client, _upload(client)).json()["error"]["code"] == "import_finished"


# Remembering the columns


def test_the_columns_of_a_file_are_remembered_for_the_next_one(client, things):
    _enter(client)
    first = choose(
        client, _upload(client, "A1;B2;Nombre\n1;Uno;z\n"), columns={"code": 0, "name": 1}
    )

    saved = client.post(f"{API}/{first['id']}/template", json={"name": " De contaduría "})

    assert saved.status_code == 201, saved.text
    assert saved.json()["name"] == "De contaduría"
    # Wherever they are in the next file, and though another column has the usual name.
    following = _upload(client, "Nombre;b2;x;a1\nz;Dos;;2\n")
    assert following["settings"]["columns"] == {"code": 3, "name": 1}
    # Without one of them, the file is another kind of file.
    other = _upload(client, "Nombre;a1\nz;1\n")
    assert other["settings"]["columns"] == {"name": 0}
    [kind] = client.get(f"{API}/dashboards/demo/kinds").json()
    assert [template["name"] for template in kind["templates"]] == ["De contaduría"]


def test_saving_a_template_again_replaces_it_and_it_can_be_forgotten(client, things):
    _enter(client)
    draft = choose(client, _upload(client, "A;B;C\n1;Uno;z\n"), columns={"code": 0, "name": 1})
    url = f"{API}/{draft['id']}/template"
    saved = client.post(url, json={"name": "Una"}).json()

    choose(client, draft, columns={"code": 0, "name": 2})
    assert client.post(url, json={"name": "Una"}).json()["id"] == saved["id"]

    assert _upload(client, "A;B;C\n1;Uno;z\n")["settings"]["columns"] == {"code": 0, "name": 2}
    assert client.delete(f"{API}/templates/{saved['id']}").status_code == 204
    assert _count(ImportTemplate) == 0
    assert client.delete(f"{API}/templates/{saved['id']}").status_code == 404


def test_a_template_needs_a_name_and_columns(client, things):
    _enter(client)
    draft = _upload(client)
    url = f"{API}/{draft['id']}/template"

    assert client.post(url, json={"name": " "}).status_code == 422
    choose(client, draft, columns={})
    empty = client.post(url, json={"name": "x"})
    assert empty.json()["error"] == {
        "code": "validation_error",
        "message": "There are no columns with a header to remember.",
    }


def test_the_example_file_has_the_kind_s_columns(client, things):
    _enter(client)

    response = client.get(f"{API}/dashboards/demo/kinds/things/template.xlsx")

    assert response.status_code == 200
    assert 'filename="demo-things.xlsx"' in response.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(response.content)).active
    assert [list(row) for row in sheet.iter_rows(values_only=True)] == [
        ["Código", "Nombre", "Nota"],
        ["01", "Una cosa", None],
        ["02", None, None],
    ]
    # And it is read back as it is.
    draft = _upload(client, response.content, name="demo.xlsx")
    assert [row["label"] for row in rows(client, draft)] == ["01", "02"]


# Who may


def test_the_files_a_member_may_load(client, things):
    municipality = _enter(client)

    [kind] = client.get(f"{API}/dashboards/demo/kinds").json()
    assert (kind["kind"], kind["name"], kind["description"]) == (
        "things",
        "Cosas",
        "Una fila por cosa.",
    )
    assert [field["label"] for field in kind["fields"]] == ["Código", "Nombre", "Nota"]
    for email, level in (("leo@noetinger.test", "viewer"), ("sol@noetinger.test", None)):
        _enter(client, level, email, municipality)
        assert client.get(f"{API}/dashboards/demo/kinds").json() == []


@pytest.mark.parametrize(("level", "status"), [("viewer", 403), (None, 404)])
def test_whoever_does_not_load_data_cannot_import(client, things, level, status):
    municipality = _enter(client)
    draft = _upload(client)
    saved = client.post(f"{API}/{draft['id']}/template", json={"name": "x"}).json()
    done = apply(client, _upload(client))
    _enter(client, level, "leo@noetinger.test", municipality)

    assert post_file(client, "things", FILE, dashboard="demo").status_code == status
    template = f"{API}/dashboards/demo/kinds/things/template.xlsx"
    assert client.get(template).status_code == status
    for method, url in (
        ("GET", f"{API}/dashboards/demo"),
        ("GET", f"{API}/{draft['id']}"),
        ("DELETE", f"{API}/{draft['id']}"),
        ("GET", f"{API}/{draft['id']}/rows"),
        ("GET", f"{API}/{draft['id']}/rejected.csv"),
        ("POST", f"{API}/{draft['id']}/apply"),
        ("POST", f"{API}/{done['id']}/undo"),
        ("DELETE", f"{API}/templates/{saved['id']}"),
    ):
        assert client.request(method, url).status_code == 403, (method, url)
    assert client.put(f"{API}/{draft['id']}", json=draft["settings"]).status_code == 403


def test_what_a_dashboard_does_not_load(client, things):
    _enter(client)

    for dashboard, kind in (("demo", "other"), ("nothing", "things")):
        response = post_file(client, kind, FILE, dashboard=dashboard)
        assert response.status_code == 404
        assert response.json()["error"] == {
            "code": "not_found",
            "message": "That dashboard loads no such file.",
        }
    assert client.get(f"{API}/dashboards/nothing/kinds").json() == []
    assert client.get(f"{API}/dashboards/nothing").status_code == 403


def test_an_import_never_reaches_another_municipality(client, things):
    _enter(client, email="otro@otra.test", municipality=_municipality("Otra"))
    foreign, finished = _upload(client), apply(client, _upload(client))
    saved = client.post(f"{API}/{foreign['id']}/template", json={"name": "x"}).json()
    _enter(client)

    for method, url in (
        ("GET", f"{API}/{foreign['id']}"),
        ("DELETE", f"{API}/{foreign['id']}"),
        ("GET", f"{API}/{foreign['id']}/rows"),
        ("GET", f"{API}/{foreign['id']}/rejected.csv"),
        ("POST", f"{API}/{foreign['id']}/apply"),
        ("POST", f"{API}/{finished['id']}/undo"),
        ("DELETE", f"{API}/templates/{saved['id']}"),
    ):
        assert client.request(method, url).status_code == 404, (method, url)
    assert client.get(f"{API}/dashboards/demo").json() == {"items": [], "total": 0}
    # The same codes are new here.
    draft = _upload(client)
    assert draft["preview"]["counts"]["created"] == 2
    mine = apply(client, draft)
    with admin_session() as session:
        owners = session.scalars(select(Line.municipality_id)).all()
    assert len(owners) == 4 and len(set(owners)) == 2
    assert _undo(client, mine).status_code == 200
    assert _lines() == {"1": "Uno", "2": "Dos"}


def test_the_history_says_what_was_loaded_the_latest_first(client, things):
    municipality = _enter(client)
    done = apply(client, _upload(client, name="Uno.csv"))
    _undo(client, done)
    _enter(client, email="leo@noetinger.test", municipality=municipality)
    _upload(client, name="Dos.csv")

    history = client.get(f"{API}/dashboards/demo").json()

    assert history["total"] == 2
    assert [
        (item["file_name"], item["status"], item["author"], item["kind_name"])
        for item in history["items"]
    ] == [("Dos.csv", "draft", "Leo", "Cosas"), ("Uno.csv", "undone", "Ana", "Cosas")]
    assert history["items"][1]["preview"]["counts"]["created"] == 2
    page = client.get(f"{API}/dashboards/demo", params={"limit": 1, "offset": 1}).json()
    assert ([item["file_name"] for item in page["items"]], page["total"]) == (["Uno.csv"], 2)


def test_a_file_of_the_largest_size_is_loaded_and_undone(client, things):
    _enter(client)
    content = "Código;Nombre\n" + "".join(f"{n};Cosa {n}\n" for n in range(reader.MAX_ROWS))

    done = apply(client, _upload(client, content))

    assert _count(Line) == reader.MAX_ROWS
    assert _undo(client, done).status_code == 200
    assert _count(Line) == 0


def test_a_report_is_given_by_the_problem_texts():
    with pytest.raises(KeyError):
        Problem("nobody wrote this one")
