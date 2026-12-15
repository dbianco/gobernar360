import pytest

from gobernar360.main import register_dashboards
from gobernar360.platform.ai.fake import FakePort
from gobernar360.platform.ai.provider import get_port
from tests.platform.notices import secrets_key  # noqa: F401


@pytest.fixture(autouse=True)
def _installation_key(secrets_key):  # noqa: F811
    """The tokens are encrypted with the installation's key, which the suite does not have."""


@pytest.fixture(autouse=True)
def _dashboards():
    """The context reads the installed dashboards, which the app installs when it is built."""
    register_dashboards()


@pytest.fixture
def port(client) -> FakePort:
    """A provider that answers without the network, for the requests of the test."""
    fake = FakePort()
    client.app.dependency_overrides[get_port] = lambda: fake
    return fake
