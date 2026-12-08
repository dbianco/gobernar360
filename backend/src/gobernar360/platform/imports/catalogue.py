"""The lists a row names something of: an area, an axis, a requirement."""

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable

from gobernar360.platform.imports.contract import Problem
from gobernar360.platform.imports.reader import cell_text, normalized
from gobernar360.platform.texts import text

# How many of the new entries are named in the preview.
NAMED = 8
# What an entry belongs to, when two can have the same name: the axis of an objective.
Scope = uuid.UUID | None


class Catalogue[T]:
    """Entries found by name as people write it, without minding case or accents. A name that
    is not there is added by the file, if whoever loads it could add it by hand."""

    def __init__(
        self,
        label: str,
        entries: Iterable[T],
        make: Callable[[str, Scope], T] | None,
        name: Callable[[T], str] = lambda entry: entry.name,
        scope: Callable[[T], Scope] = lambda entry: None,
    ) -> None:
        self.label = label
        self.created: list[T] = []
        self._make = make
        self._name = name
        self._found: dict[tuple[Scope, str], list[T]] = defaultdict(list)
        # Those of a row that is still being checked.
        self._waiting: list[tuple[tuple[Scope, str], T]] = []
        for entry in entries:
            self._found[scope(entry), normalized(name(entry))].append(entry)

    def find(self, cell: object, field_key: str, scope: Scope = None) -> T | None:
        """The entry the cell names; None when it is empty."""
        written = cell_text(cell).strip()
        if not written:
            return None
        key = (scope, normalized(written))
        found = self._found[key] or [entry for other, entry in self._waiting if other == key]
        if len(found) > 1:
            raise Problem("repeated_name", field_key, value=written, catalogue=self.label)
        if found:
            return found[0]
        if self._make is None:
            raise Problem("unknown_name", field_key, value=written, catalogue=self.label)
        entry = self._make(written, scope)
        self._waiting.append((key, entry))
        return entry

    def settle(self, accepted: bool) -> None:
        """The row is checked: what it brought stays only if it does."""
        if accepted:
            for key, entry in self._waiting:
                self._found[key].append(entry)
                self.created.append(entry)
        self._waiting = []

    def notes(self) -> list[str]:
        if not self.created:
            return []
        names = [self._name(entry) for entry in self.created]
        more = len(names) - NAMED
        return [
            text(
                "imports.notes.new_names" if more <= 0 else "imports.notes.many_new_names",
                catalogue=self.label,
                count=len(names),
                names=", ".join(names[:NAMED]),
                more=more,
            )
        ]
