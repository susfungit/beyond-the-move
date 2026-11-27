from pathlib import Path
from typing import Protocol


class TextProvider(Protocol):
    def generate(self, instructions: str, notes: dict[str, str]) -> dict[str, str]: ...


class SpeechProvider(Protocol):
    def speak(self, text: str, path: Path) -> None: ...
