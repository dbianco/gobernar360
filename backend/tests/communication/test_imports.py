"""Posts loaded from a spreadsheet: what each row does and what undoing gives back."""

from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from gobernar360.dashboards.communication.models import Post
from tests.communication.factories import make_account, make_post, member
from tests.economic.factories import make_person
from tests.factories import admin_session
from tests.imports.helpers import API, apply, choose, problems, rows, upload

HEADER = "Fecha;Cuenta;Enlace;Formato;Descripción;Alcance;Me gusta;Comentarios\n"


def stored() -> dict[str, Post]:
    with admin_session() as session:
        return {post.url: post for post in session.scalars(select(Post))}


def _upload(client, content, **options):
    draft = upload(client, "posts", content, dashboard="communication")
    return choose(client, draft, options=options) if options else draft


@pytest.fixture
def town(client):
    municipality = member(client)
    make_account(municipality, label="Municipalidad")
    make_account(municipality, kind="mayor", label="Intendente", network="facebook")
    return municipality


def test_a_file_creates_posts_and_checking_it_writes_nothing(client, town):
    file = (
        HEADER
        + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;Obra;1.500;120;7\n"
        + "2026-06-02;intendente;https://example.test/p/2;Reel;;;;\n"
    )

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == ["created", "created"]
    assert stored() == {}
    apply(client, draft)
    posts = stored()
    first, second = posts["https://example.test/p/1"], posts["https://example.test/p/2"]
    assert (first.published_on, first.format, first.summary) == (date(2026, 6, 1), "photo", "Obra")
    assert (first.reach, first.likes, first.comments) == (1500, 120, 7)
    # The figures were copied the day of the file.
    assert first.metrics_as_of == date(2026, 6, 15)
    assert (second.format, second.likes, second.metrics_as_of) == ("reel", None, None)
    assert second.account_id != first.account_id


def test_a_file_updates_the_figures_of_a_known_url(client, town):
    from sqlalchemy import select as _select

    from gobernar360.dashboards.communication.models import Account

    with admin_session() as session:
        account = session.scalar(_select(Account).where(Account.label == "Municipalidad"))
    make_post(town, account, published_on=date(2026, 6, 1), url="https://example.test/p/1")
    file = HEADER + "01/06/2026;Municipalidad;https://EXAMPLE.test/p/1/;Foto;;900;40;3\n"

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == ["updated"]
    apply(client, draft)
    post = stored()["https://example.test/p/1"]
    assert (post.reach, post.likes, post.comments, post.metrics_as_of) == (
        900,
        40,
        3,
        date(2026, 6, 15),
    )
    assert len(stored()) == 1


def _known(town, **figures):
    with admin_session() as session:
        from gobernar360.dashboards.communication.models import Account

        account = session.scalar(select(Account).where(Account.label == "Municipalidad"))
    return make_post(
        town, account, published_on=date(2026, 6, 1), url="https://example.test/p/1", **figures
    )


def test_a_figure_that_differs_waits_for_a_decision_by_default(client, town):
    _known(town, likes=3, metrics_as_of=date(2026, 6, 2))
    file = HEADER + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;;;10;\n"

    draft = _upload(client, file)

    [row] = rows(client, draft)
    assert row["action"] == "rejected"
    assert [(c["field"], c["current"], c["given"]) for c in row["conflicts"]] == [
        ("Me gusta", "3", "10")
    ]
    assert stored()["https://example.test/p/1"].likes == 3


def test_what_is_loaded_stays_or_the_file_wins_by_choice(client, town):
    _known(town, likes=3, metrics_as_of=date(2026, 6, 2))
    file = HEADER + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;;;10;\n"

    kept = _upload(client, file, conflicts="keep")
    assert [row["action"] for row in rows(client, kept)] == ["skipped"]
    replaced = choose(client, kept, options={"conflicts": "replace"})
    assert [row["action"] for row in rows(client, replaced)] == ["updated"]
    apply(client, replaced)
    post = stored()["https://example.test/p/1"]
    assert (post.likes, post.metrics_as_of) == (10, date(2026, 6, 15))


def test_the_same_url_twice_in_a_file_keeps_the_last_row(client, town):
    file = (
        HEADER
        + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;;;5;\n"
        + "01/06/2026;Municipalidad;https://example.test/p/1/?utm=x;Foto;;;9;\n"
    )

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == ["skipped", "created"]
    apply(client, draft)
    assert [post.likes for post in stored().values()] == [9]


def test_each_row_says_what_is_wrong_with_it(client, town):
    make_person(town, "Juana", "Pérez")
    file = (
        HEADER
        + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;Bien;;;\n"
        + "01/06/2026;Ajena;https://example.test/p/2;Foto;;;;\n"
        + "01/06/2026;Municipalidad;instagram.com/p/3;Foto;;;;\n"
        + "16/06/2026;Municipalidad;https://example.test/p/4;Foto;;;;\n"
        + "01/06/2026;Municipalidad;https://example.test/p/5;Hologram;;;;\n"
        + "01/06/2026;Municipalidad;https://example.test/p/6;Foto;;;-4;\n"
        + "01/06/2026;Municipalidad;https://example.test/p/7;Foto;Con Juana Pérez;;;\n"
        + ";Municipalidad;https://example.test/p/8;Foto;;;;\n"
    )

    draft = _upload(client, file)

    assert [row["action"] for row in rows(client, draft)] == ["created", *["rejected"] * 7]
    found = problems(client, draft)
    assert sorted(found) == [3, 4, 5, 6, 7, 8, 9]
    assert "Ajena" in str(found[3])
    assert [field for field, _ in found[4]] == ["Enlace"]
    assert [field for field, _ in found[8]] == ["Descripción"]
    assert [field for field, _ in found[9]] == ["Fecha"]


def test_undoing_removes_created_posts_and_restores_updated_figures(client, town):
    _known(town, likes=3, metrics_as_of=date(2026, 6, 2))
    file = (
        HEADER
        + "01/06/2026;Municipalidad;https://example.test/p/1;Foto;;;10;\n"
        + "02/06/2026;Municipalidad;https://example.test/p/2;Foto;;;1;\n"
    )
    draft = _upload(client, file, conflicts="replace")
    apply(client, draft)

    assert client.post(f"{API}/{draft['id']}/undo").status_code == 200

    posts = stored()
    assert list(posts) == ["https://example.test/p/1"]
    assert (
        posts["https://example.test/p/1"].likes,
        posts["https://example.test/p/1"].metrics_as_of,
    ) == (3, date(2026, 6, 2))


def test_the_template_has_the_columns_and_examples(client, town):
    response = client.get(f"{API}/dashboards/communication/kinds/posts/template.xlsx")

    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.content)).active
    header = [cell.value for cell in sheet[1]]
    assert header[:3] == ["Fecha", "Cuenta", "Enlace"]
    assert sheet.max_row >= 2


def test_a_viewer_cannot_load_a_file(client, town):
    member(client, "viewer", "ver@noetinger.test", town)

    response = client.post(
        f"{API}/dashboards/communication/kinds/posts",
        params={"file_name": "a.csv"},
        content=HEADER.encode(),
        headers={"Content-Type": "application/octet-stream"},
    )

    assert response.status_code == 403
