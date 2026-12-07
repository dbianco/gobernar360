"""Recognising people in what is about to be published: their name or a document number."""

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Iterator
from functools import cached_property

from sqlalchemy import select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.models import Person

# First name, last name and, when they are known, DNI and CUIL.
type Known = tuple[str, str, str | None, str | None]


def _normalized(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", plain).strip()


# A document number however it is written: 30222111, 30.222.111, 30 222 111, 30-222-111.
_DIGIT_RUNS = re.compile(r"\d+(?:[.\- ]\d+)*")


def _documents_in(text: str, longest: int) -> Iterator[str]:
    """Every number of up to `longest` digits a text has as whole groups of digits, one after
    another."""
    for run in _DIGIT_RUNS.findall(text):
        groups = re.split(r"[.\- ]", run)
        for start in range(len(groups)):
            joined = ""
            for group in groups[start:]:
                joined += group
                if len(joined) > longest:
                    break
                yield joined


class NameFinder:
    """Tells whether a text has a document number or the name of one of some people: their last
    name next to any of their first names, in either order."""

    def __init__(self, people: Iterable[Known]) -> None:
        self._documents: set[str] = set()
        self._names: set[str] = set()
        for first_name, last_name, dni, cuil in people:
            self._documents.update(document for document in (dni, cuil) if document)
            if last := _normalized(last_name):
                for first in _normalized(first_name).split():
                    self._names.update((f"{first} {last}", f"{last} {first}"))
        self._longest_document = max(map(len, self._documents), default=0)
        self._longest_name = max((len(name.split()) for name in self._names), default=0)
        # The same few texts are repeated down a column.
        self._answers: dict[str, bool] = {}

    @cached_property
    def fingerprint(self) -> str:
        """Changes when somebody it would find does."""
        known = "\n".join([*sorted(self._documents), *sorted(self._names)])
        return hashlib.sha256(known.encode()).hexdigest()

    def __call__(self, text: str) -> bool:
        if text not in self._answers:
            self._answers[text] = self._find(text)
        return self._answers[text]

    def _find(self, text: str) -> bool:
        if any(n in self._documents for n in _documents_in(text, self._longest_document)):
            return True
        words = _normalized(text).split()
        return any(
            " ".join(words[start : start + length]) in self._names
            for start in range(len(words))
            for length in range(2, self._longest_name + 1)
        )


class PersonFinder(NameFinder):
    """Finds the people of the municipality's registry, which it reads once."""

    def __init__(self, ctx: RequestContext) -> None:
        people = select(Person.first_name, Person.last_name, Person.dni, Person.cuil)
        super().__init__(tuple(row) for row in ctx.db.execute(people))
