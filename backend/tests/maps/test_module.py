from datetime import date

from gobernar360.dashboards import registry
from gobernar360.dashboards.maps import access, module
from gobernar360.main import register_dashboards


def test_maps_is_registered_and_has_no_indicators(client):
    register_dashboards()
    registered = {m.key: m for m in registry.all_modules()}
    assert registered["maps"] is module
    assert access.KEY == "maps"
    assert module.name == "Mapas"
    assert module.indicators == ()
    assert module.get_summary(None, date(2026, 11, 27)) == []
