"""Files of people, in Social and in Economic: nobody is loaded twice, and what the file says
otherwise is for somebody to decide."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from typer.testing import CliRunner

from gobernar360.cli import app as cli
from gobernar360.dashboards.economic.models import EconomicPerson
from gobernar360.dashboards.social.models import SocialPerson
from gobernar360.platform.imports import jobs
from gobernar360.platform.imports.models import DataImport
from gobernar360.platform.models import Person
from gobernar360.seed import DEMO_PASSWORD, seed_demo
from tests.economic.factories import economic_member, make_economic_person
from tests.factories import admin_session, login, make_municipality
from tests.imports.helpers import API, apply, choose, problems, rows, sample, upload
from tests.imports.make_people import people_csv
from tests.social.factories import make_person, make_social_person, social_member

EMAIL = "ana@noetinger.test"


def _social(client, level="editor", municipality=None):
    municipality = social_member(level, municipality=municipality)
    login(client, EMAIL)
    return municipality


def _load(client, content, dashboard="social", **options):
    draft = upload(client, "people", content, dashboard=dashboard)
    return choose(client, draft, options=options) if options else draft


def _people() -> list[tuple]:
    with admin_session() as session:
        return [
            (person.full_name, person.dni)
            for person in session.scalars(select(Person).order_by(Person.last_name, Person.dni))
        ]


def _count(model) -> int:
    with admin_session() as session:
        return session.scalar(select(func.count()).select_from(model))


def _undo(client, draft):
    return client.post(f"{API}/{draft['id']}/undo")


def test_the_sample_file_gives_what_it_says_loads_it_once_and_can_be_undone(client):
    """The brief's checks by hand, with the demo's people."""
    seed_demo()
    login(client, "carga@noetinger.test", DEMO_PASSWORD)
    expected = json.loads(sample("people_with_errors.expected.json"))
    listed = lambda: client.get("/api/dashboards/social/people").json()["total"]  # noqa: E731
    before, registry = listed(), _count(Person)

    draft = _load(client, sample("people_with_errors.csv"))

    assert draft["preview"]["counts"] == expected["counts"]
    assert sorted(problems(client, draft)) == expected["rejected_lines"]
    assert [row["line"] for row in rows(client, draft, conflicts=True)] == expected["conflicts"]
    assert draft["preview"]["notes"] == [
        f"Personas que ya estaban en el registro del municipio y se usan: {expected['reused']}."
    ]
    assert listed() == before

    apply(client, draft)

    created = expected["counts"]["created"]
    assert listed() == before + created
    # Whoever was already in Economic is in the registry once.
    assert _count(Person) == registry + created - expected["reused"]
    again = _load(client, sample("people_with_errors.csv"))
    assert again["preview"]["counts"]["created"] == again["preview"]["counts"]["updated"] == 0

    assert _undo(client, draft).status_code == 200
    assert (listed(), _count(Person)) == (before, registry)


def test_each_reason_a_row_is_rejected_says_its_field(client):
    municipality = _social(client)
    make_person(municipality, "Otro", "Dueño", dni="11111111", cuil="20111111112")

    draft = _load(
        client,
        "Apellido;Nombre;DNI;CUIL;Nacimiento\n"
        "Gómez;Ana;12;;\n"
        "Gómez;;30111222;;\n"
        "Gómez;Ana;30111222;20-45100999-1;\n"
        "Gómez;Ana;;20-11111111-3;\n"
        "Gómez;Ana;30111222;;15/03/83\n"
        f"{'G' * 101};Ana;;;\n",
    )

    assert problems(client, draft) == {
        2: [("DNI", "«12» no es válido.")],
        3: [("Nombre", "Falta el dato.")],
        4: [("CUIL", "El CUIL «20451009991» no es de ese documento.")],
        5: [("CUIL", "«20111111113» no es válido.")],
        6: [
            (
                "Fecha de nacimiento",
                "«15/03/83» no es una fecha: escribila como 31/10/2026.",
            )
        ],
        7: [("Apellido", "Es demasiado largo: admite hasta 100 caracteres.")],
    }


def test_somebody_of_another_dashboard_is_used_and_completed(client):
    municipality = _social(client)
    person = make_person(municipality, "Juana", "Pérez", dni="30111222", phone="")
    make_economic_person(municipality, person=person)

    draft = _load(client, "Apellido;Nombre;DNI;Teléfono\nPEREZ;JUANA;30.111.222;3472 1\n")
    assert draft["preview"]["counts"]["created"] == 1
    apply(client, draft)

    with admin_session() as session:
        stored = session.scalar(select(Person))
        # Case and accents are not a difference: the name stays as it was.
        assert (stored.full_name, stored.phone) == ("Pérez, Juana", "3472 1")
        assert session.scalar(select(SocialPerson)).person_id == stored.id
    assert (_count(Person), _count(EconomicPerson)) == (1, 1)


def _conflict(client):
    municipality = _social(client)
    make_social_person(
        municipality,
        person=make_person(municipality, "Juana", "Pérez", dni="30111222", phone="111"),
    )
    return _load(client, "Apellido;Nombre;DNI;Teléfono;Barrio\nPérez;Juan;30111222;222;Sur\n")


def _stored() -> tuple:
    with admin_session() as session:
        person = session.scalar(select(Person))
        return person.first_name, person.phone, person.neighborhood


def test_a_difference_waits_until_somebody_decides(client):
    draft = _conflict(client)

    assert draft["preview"]["counts"]["rejected"] == draft["preview"]["conflicts"] == 1
    [row] = rows(client, draft, conflicts=True)
    assert row == {
        "line": 2,
        "action": "rejected",
        "label": "Pérez, Juan",
        "problems": [
            {
                "field": None,
                "message": "No coincide con lo que ya está cargado: elegí cuál vale.",
            }
        ],
        "conflicts": [
            {"field": "Nombre", "current": "Juana", "given": "Juan"},
            {"field": "Teléfono", "current": "111", "given": "222"},
        ],
        "decision": None,
    }


@pytest.mark.parametrize(
    ("choice", "stored"),
    [("keep", ("Juana", "111", "Sur")), ("replace", ("Juan", "222", "Sur"))],
)
def test_one_rule_for_the_whole_file(client, choice, stored):
    draft = choose(client, _conflict(client), options={"conflicts": choice})
    # What the registry lacked comes either way.
    assert draft["preview"]["counts"]["updated"] == 1

    apply(client, draft)

    assert _stored() == stored


def _decide(client, draft, decision, line=2):
    return client.put(f"{API}/{draft['id']}/rows/{line}/decision", json={"decision": decision})


def test_a_decision_about_a_row_goes_before_the_rule(client):
    draft = choose(client, _conflict(client), options={"conflicts": "keep"})

    decided = _decide(client, draft, "replace")
    assert decided.status_code == 200
    [row] = rows(client, draft)
    assert (row["action"], row["decision"], len(row["conflicts"])) == ("updated", "replace", 2)
    # Taking it back leaves the rule.
    assert _decide(client, draft, None).status_code == 200
    assert rows(client, draft)[0]["decision"] is None
    _decide(client, draft, "replace")
    # Changing something else of the file does not forget it.
    choose(client, draft, options={"conflicts": "ask"})

    apply(client, draft)

    assert _stored() == ("Juan", "222", "Sur")


def test_there_is_something_to_decide_only_where_there_is_a_conflict(client):
    draft = _conflict(client)

    assert _decide(client, draft, "keep", line=1).status_code == 422
    assert _decide(client, draft, "burn").status_code == 422
    choose(client, draft, options={"conflicts": "keep"})
    apply(client, draft)
    assert _decide(client, draft, "keep").json()["error"]["code"] == "import_finished"


def test_without_a_document_the_name_and_the_birth_tell(client):
    _social(client)
    file = (
        "Apellido;Nombre;Fecha de nacimiento\n"
        "Gómez;Ana;01/02/1980\nGómez;Ana;01/02/1981\nGómez;Ana;\n"
    )
    draft = _load(client, file)
    assert draft["preview"]["counts"]["created"] == 3
    assert draft["preview"]["notes"][0].startswith("Filas sin DNI ni CUIL: 3.")
    apply(client, draft)

    again = _load(client, file)

    assert again["preview"]["counts"] == {
        "created": 0,
        "updated": 0,
        "skipped": 3,
        "rejected": 0,
    }
    repeated = _load(client, "Apellido;Nombre\nLuna;Eva\nluna;EVA\n")
    assert problems(client, repeated) == {3: [(None, "Ya está en la fila 2 del archivo.")]}


def test_somebody_is_found_by_their_cuil_too(client):
    municipality = _social(client)
    make_social_person(
        municipality,
        person=make_person(municipality, "Lucía", "Fernández", dni=None, cuil="20331234568"),
    )

    draft = _load(client, "Apellido;Nombre;DNI;CUIL\nFernández;Lucía;33123456;20-33123456-8\n")
    assert draft["preview"]["counts"]["updated"] == 1
    apply(client, draft)

    assert _people() == [("Fernández, Lucía", "33123456")]


def test_economic_keeps_how_each_one_works(client):
    municipality = economic_member("editor")
    login(client, EMAIL)
    make_economic_person(
        municipality,
        person=make_person(municipality, "Eva", "Luna", dni="30111222"),
        employment_status="retired",
        occupation="",
    )
    file = (
        "Apellido;Nombre;DNI;Situación laboral;Ocupación\n"
        "Gómez;Ana;30111223;Cuentapropista;Modista\n"
        "Luna;Eva;30111222;ocupada;Docente\n"
        "Paz;Leo;30111224;;\n"
        "Ríos;Sol;30111225;a veces;\n"
        f"Vera;Teo;30111226;;{'x' * 201}\n"
    )

    draft = _load(client, file, dashboard="economic")
    [conflict] = rows(client, draft, conflicts=True)
    assert conflict["conflicts"] == [
        {"field": "Situación laboral", "current": "jubilado", "given": "ocupado"}
    ]
    assert problems(client, draft)[5][0][1].startswith("«a veces» no es una de las opciones: ")
    assert problems(client, draft)[6] == [
        ("Ocupación", "Es demasiado largo: admite hasta 200 caracteres.")
    ]
    draft = choose(client, draft, options={"conflicts": "replace"})
    apply(client, draft)

    with admin_session() as session:
        assert {
            entry.person.first_name: (entry.employment_status, entry.occupation)
            for entry in session.scalars(select(EconomicPerson))
        } == {
            "Ana": ("self_employed", "Modista"),
            "Eva": ("employed", "Docente"),
            "Leo": ("unknown", ""),
        }


def test_a_loaded_file_forgets_who_each_row_was(client):
    draft = choose(client, _conflict(client), options={"conflicts": "replace"})

    apply(client, draft)

    [row] = rows(client, draft)
    assert (row["action"], row["label"], row["conflicts"]) == ("updated", "", [])


def test_a_viewer_loads_nothing_and_nothing_goes_to_another_municipality(client):
    other = make_municipality("Saira")
    make_person(other, "Juana", "Pérez", dni="30111222")
    _social(client, "viewer")
    assert client.get(f"{API}/dashboards/social/kinds").json() == []
    client.post("/api/auth/logout")

    social_member("editor", email="eva@noetinger.test", municipality_name="Leones")
    login(client, "eva@noetinger.test")
    draft = _load(client, "Apellido;Nombre;DNI\nPérez;Otra;30111222\n")

    # Somebody of another municipality with the same document is somebody else.
    assert draft["preview"]["counts"]["created"] == 1
    apply(client, draft)
    with admin_session() as session:
        first = session.scalar(select(Person).where(Person.municipality_id == other.id))
        assert first.first_name == "Juana"


def test_undoing_is_refused_when_somebody_was_edited_or_is_used_since(client):
    municipality = _social(client)
    draft = _load(client, "Apellido;Nombre;DNI\nGómez;Ana;30111222\n")
    apply(client, draft)
    with admin_session() as session:
        person = session.scalar(select(Person))
    make_economic_person(municipality, person=person)

    response = _undo(client, draft)

    assert (response.status_code, response.json()["error"]["code"]) == (409, "import_changed")
    assert (_count(Person), _count(SocialPerson)) == (1, 1)


# Large files


@pytest.fixture
def small_is_large(monkeypatch):
    monkeypatch.setattr(jobs, "LARGE", 2)
    monkeypatch.setattr("gobernar360.platform.imports.writer.BATCH", 2)


def _progress(client, draft) -> dict:
    response = client.get(f"{API}/{draft['id']}/progress")
    assert response.status_code == 200, response.text
    return response.json()


def test_a_large_file_is_left_working_and_tells_how_far_it_got(client, small_is_large, monkeypatch):
    _social(client)
    draft = _load(client, people_csv(5))
    told = []
    tell = jobs._tell
    monkeypatch.setattr(
        jobs, "_tell", lambda *ids, **values: (told.append(values), tell(*ids, **values))
    )

    answer = apply(client, draft)

    # The answer does not wait: the file is still a draft in it.
    assert answer["status"] == "draft"
    assert answer["job"] == {
        "step": "apply",
        "state": "running",
        "done": 0,
        "total": 5,
        "error": None,
    }
    assert [value["done"] for value in told if "done" in value] == [2, 4, 5, 7, 9, 10]
    assert _progress(client, draft) == {
        "step": "apply",
        "state": "done",
        "done": 10,
        "total": 10,
        "error": None,
    }
    assert _count(SocialPerson) == 5
    [record] = client.get(f"{API}/dashboards/social").json()["items"]
    assert (record["status"], record["job"]) == ("applied", None)

    assert _undo(client, draft).json()["job"]["step"] == "undo"
    assert _progress(client, draft)["state"] == "done"
    assert (_count(SocialPerson), _count(Person)) == (0, 0)


def test_nothing_else_is_done_with_a_file_while_it_is_being_loaded(
    client, small_is_large, monkeypatch
):
    _social(client)
    draft = _load(client, people_csv(3))
    # As if the work had begun and not ended.
    monkeypatch.setattr(jobs, "run", lambda *args: None)
    apply(client, draft)

    for method, path, body in (
        ("GET", "", None),
        ("POST", "/apply", None),
        ("DELETE", "", None),
        ("PUT", "", {"header_row": 1}),
    ):
        response = client.request(method, f"{API}/{draft['id']}{path}", json=body)
        assert (response.status_code, response.json()["error"]["code"]) == (409, "import_running")
    [record] = client.get(f"{API}/dashboards/social").json()["items"]
    assert record["job"]["state"] == "running"

    # One that gives no signs of life was interrupted: it can be loaded again.
    monkeypatch.undo()
    monkeypatch.setattr(jobs, "LARGE", 2)
    with admin_session() as session, session.begin():
        session.get(jobs.DataImportJob, draft["id"]).updated_at -= jobs.LOST_AFTER * 2
    assert _progress(client, draft)["error"] == "import_interrupted"
    apply(client, draft)
    assert _count(SocialPerson) == 3


def test_a_large_file_that_fails_says_why_and_leaves_nothing(
    client, small_is_large, monkeypatch, caplog
):
    municipality = _social(client)
    draft = _load(client, people_csv(3))
    # One of them was typed after the file was checked.
    person = make_person(municipality, "Ana 0", "Gómez", dni="60000000")
    make_social_person(municipality, person=person)
    apply(client, draft)
    progress = _progress(client, draft)
    assert (progress["state"], progress["error"]) == ("failed", "import_outdated")
    assert _count(SocialPerson) == 1

    choose(client, draft)

    def fail(*args):
        raise RuntimeError("disk full")

    monkeypatch.setattr("gobernar360.platform.imports.writer.insert_many", fail)
    apply(client, draft)
    assert _progress(client, draft)["error"] == "generic"
    assert "could not be finished (apply)" in caplog.text
    with admin_session() as session:
        assert session.scalar(select(DataImport)).status == "draft"


def test_whoever_lost_the_access_loads_nothing(client, small_is_large, monkeypatch):
    _social(client)
    draft = _load(client, people_csv(3))
    started = []
    monkeypatch.setattr(jobs, "run", lambda *args: started.append(args))
    run = jobs.run
    apply(client, draft)
    monkeypatch.undo()
    with admin_session() as session, session.begin():
        from gobernar360.platform.models import Membership

        session.delete(session.scalar(select(Membership)))
    assert run(*started[0]) is None

    jobs.run(*started[0])

    with admin_session() as session:
        job = session.get(jobs.DataImportJob, draft["id"])
        assert (job.state, job.error) == ("failed", "forbidden")
    assert _count(SocialPerson) == 0


def test_the_progress_is_for_whoever_may_load_the_file(client):
    municipality = _social(client)
    draft = _load(client, "Apellido;Nombre;DNI\nGómez;Ana;30111222\n")
    assert client.get(f"{API}/{draft['id']}/progress").status_code == 404
    social_member("viewer", email="leo@noetinger.test", municipality=municipality)
    login(client, "leo@noetinger.test")

    assert client.get(f"{API}/{draft['id']}/progress").status_code == 403


def test_files_nobody_finished_are_deleted_after_a_month(client, monkeypatch):
    """In every municipality, and neither the recent ones nor those already loaded."""
    files = {}
    for name in ("Noetinger", "Saira"):
        email = f"ana@{name.lower()}.test"
        social_member("editor", email=email, municipality_name=name)
        login(client, email)
        files[name] = [
            _load(client, f"Apellido;Nombre;DNI\nGómez;Ana;3011122{number}\n")["id"]
            for number in range(3)
        ]
        apply(client, {"id": files[name][2]})
    with admin_session() as session, session.begin():
        for name in files:
            for forgotten in (files[name][0], files[name][2]):
                session.get(DataImport, forgotten).updated_at -= timedelta(days=31)

    result = CliRunner().invoke(cli, ["purge-import-drafts"])

    assert result.output == "Unfinished files deleted: 2.\n"
    with admin_session() as session:
        assert {str(value) for value in session.scalars(select(DataImport.id))} == {
            identifier for name in files for identifier in files[name][1:]
        }
    assert CliRunner().invoke(cli, ["purge-import-drafts"]).output.endswith(": 0.\n")
