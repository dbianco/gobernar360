"""IDECOR without the network: saved answers for Noetinger, what was asked, and failures."""

from pathlib import Path
from typing import Any

from gobernar360.platform.geo.idecor import Answer, Box, Directory, IdecorError

SAMPLES = Path(__file__).parent / "samples"
# Health centres and schools, saved when the official geography was brought in.
DOCS_SAMPLES = Path(__file__).resolve().parents[3] / "docs" / "idecor" / "samples"
PREFIX = "noetinger"


class FakeSource:
    """Answers each layer with its saved answer, or with `features` given for it.

    `failure` makes every layer fail with that message, as IDECOR does when it is down.
    """

    def __init__(
        self,
        features: dict[str, list[Any]] | None = None,
        failure: str | None = None,
        srid: int = 22174,
    ) -> None:
        self.features = features or {}
        self.failure = failure
        self.srid = srid
        self.asked: list[tuple[str, Box]] = []

    def radius(self, key: str) -> Answer:
        return Directory(DOCS_SAMPLES, PREFIX).radius(key)

    def facilities(self, layer: str, box: Box) -> Answer:
        return self.layer(layer, box)

    def layer(self, name: str, box: Box) -> Answer:
        self.asked.append((name, box))
        if self.failure is not None:
            raise IdecorError(self.failure)
        if name in self.features:
            return Answer(self.features[name], self.srid, f"fake:{name}")
        try:
            return Directory(SAMPLES, PREFIX).layer(name, box)
        except IdecorError:
            return Directory(DOCS_SAMPLES, PREFIX).layer(name, box)
