"""An assistant for tests and for running the app without a provider."""

from gobernar360.platform.ai.ports import AiError, Completion, Turn


class FakePort:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def complete(
        self, *, system: str, data: str, turns: list[Turn], model: str, max_tokens: int
    ) -> Completion:
        self.calls.append({"system": system, "data": data, "turns": list(turns), "model": model})
        if turns and "FAIL" in turns[-1].text:
            raise AiError("unavailable")
        return Completion("Respuesta de prueba.", 10, 5)
