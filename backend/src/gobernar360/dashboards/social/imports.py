"""The files this dashboard loads: the people it assists."""

from gobernar360.dashboards.social.models import SocialPerson
from gobernar360.platform.people_import import people_entity
from gobernar360.platform.texts import text

PEOPLE = people_entity(SocialPerson, text("imports.people.social"))
