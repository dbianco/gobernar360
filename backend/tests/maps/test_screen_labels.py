"""The maps screen labels each property it shows from the web app's locale, not from the API."""

import json

from gobernar360.dashboards.maps.catalogue import LAYERS
from tests.factories import REPOSITORY


def _screen_labels() -> dict[str, str]:
    locale = json.loads((REPOSITORY / "frontend/src/locales/es-AR.json").read_text())
    return locale["maps"]["properties"]


def test_every_property_of_the_catalogue_has_a_label_on_the_screen():
    labels = _screen_labels()
    kept = {name for layer in LAYERS for name in layer.properties}

    assert sorted(kept - labels.keys()) == []


def test_the_screen_labels_no_property_the_catalogue_does_not_keep():
    labels = _screen_labels()
    kept = {name for layer in LAYERS for name in layer.properties}

    assert sorted(labels.keys() - kept) == []
