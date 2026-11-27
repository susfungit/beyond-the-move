from pathlib import Path
from typing import Protocol


class TextProvider(Protocol):
    def generate(self, instructions: str, notes: dict[str, str]) -> dict[str, str]: ...


class SpeechProvider(Protocol):
    def speak(self, text: str, path: Path) -> None: ...


class CandidateSelector(Protocol):
    """Reserve a bounded request and return a candidate UCI from the supplied set."""

    def choice_bound(self, instructions: str, context: dict) -> int: ...
    def choose(self, instructions: str, context: dict, timeout: float) -> str: ...
