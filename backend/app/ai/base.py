"""AI provider interface. A real trained model plugs in by implementing this protocol."""
from typing import Protocol

from app.schemas.ai import AIRequest, AIResult


class AIProvider(Protocol):
    name: str

    def analyze(self, request: AIRequest) -> AIResult: ...

    def recorded_parameters(self, fuel_type: str) -> list[str]: ...

    def analyzed_parameters(self, fuel_type: str) -> list[str]: ...
