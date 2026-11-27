import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class ReferenceText:
    def generate(self, instructions, notes):
        return dict(notes)


class SystemSpeech:
    def __init__(self, voice, ffmpeg):
        self.voice = voice
        self.ffmpeg = ffmpeg

    def speak(self, text, path):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "speech.aiff"
            if shutil.which("say"):
                # macOS voices share a speech service across processes.
                from ..storage import lock

                guard = Path(tempfile.gettempdir()) / f"btm-speech-{os.getuid()}.lock"
                with lock(guard):
                    for attempt in range(2):
                        try:
                            subprocess.run(
                                [
                                    "say",
                                    "-v",
                                    self.voice,
                                    "-r",
                                    "149",
                                    "-o",
                                    str(src),
                                    text,
                                ],
                                check=True,
                                stdin=subprocess.DEVNULL,
                                timeout=max(15, len(text) / 3),
                            )
                            break
                        except subprocess.TimeoutExpired:
                            src.unlink(missing_ok=True)
                            if attempt:
                                raise
            else:
                src = src.with_suffix(".wav")
                subprocess.run(
                    ["espeak-ng", "-v", self.voice, "-s", "149", "-w", str(src), text],
                    check=True,
                )
            subprocess.run(
                [
                    self.ffmpeg,
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    str(src),
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-c:a",
                    "pcm_s16le",
                    str(path),
                ],
                check=True,
            )


class ArchivedText:
    """Replay a previously metered model response for exactly its source notes."""

    is_replay = True

    def __init__(self, path):
        from ..storage import read

        self.record = read(path)
        self.model = self.record["model"]

    def generate(self, instructions, notes):
        from ..storage import digest

        if digest(notes) != self.record["input_digest"]:
            raise ValueError(
                "Archived provider response belongs to different move notes"
            )
        return self.record["explanations"]
