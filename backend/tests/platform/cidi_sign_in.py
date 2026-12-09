"""What the tests of signing in with CiDi share: the fake one, and the steps of a browser."""

from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet

from gobernar360.core.config import get_settings
from gobernar360.platform.models import MunicipalitySettings, PublicSite
from gobernar360.platform.people import cuil_check_digit
from gobernar360.platform.resident_notice_models import APPROVED, CidiConnection
from tests.factories import admin_session

CALLBACK = "/api/cidi/callback"
FAKE = "/api/cidi-simulado"


def cuil_of(dni: str, kind: str = "27") -> str:
    return f"{kind}{dni}{cuil_check_digit(kind + dni)}"


ANA, LEO = cuil_of("20111222"), cuil_of("32333444")


def turn_cidi_on(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "cidi_mode", "fake")
    monkeypatch.setattr(settings, "secrets_key", Fernet.generate_key().decode())


@pytest.fixture
def cidi_on(monkeypatch):
    turn_cidi_on(monkeypatch)


def add(*rows) -> None:
    with admin_session() as session, session.begin():
        session.add_all(rows)


def allow(municipality, staff=False, residents=False) -> None:
    add(
        MunicipalitySettings(
            municipality_id=municipality.id,
            cidi_enabled=True,
            cidi_staff_enabled=staff,
            cidi_residents_enabled=residents,
        )
    )


def adhere(municipality, state=APPROVED) -> None:
    add(
        CidiConnection(
            municipality_id=municipality.id,
            adhesion_state=state,
            adhesion_date=date(2026, 3, 2) if state == APPROVED else None,
        )
    )


def public_page(municipality) -> None:
    add(
        PublicSite(
            municipality_id=municipality.id,
            slug=municipality.slug,
            name=municipality.name,
            kind=municipality.kind,
            small_count_threshold=5,
        )
    )


def query(location: str) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlparse(location).query).items()}


def go(client, url: str) -> str:
    """Where a browser is sent."""
    response = client.get(url, follow_redirects=False)
    assert response.status_code == 302, response.text
    return response.headers["location"]


def come_back(client, address: str, cuil: str, level: int = 2, name: str = "") -> str:
    """Sign in at the fake CiDi as somebody; answers where the platform sends them then."""
    asked = query(address)
    back = go(
        client,
        f"{FAKE}/entrar?return_to={asked['return_to']}&state={asked['state']}"
        f"&cuil={cuil}&level={level}&name={name}",
    )
    answer = query(back)
    response = client.get(CALLBACK, params=answer, follow_redirects=False)
    assert response.status_code == 302, response.text
    return response.headers["location"].removeprefix("http://localhost:5173")
