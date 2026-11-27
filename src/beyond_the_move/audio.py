import math
import os
import re
import tempfile
import textwrap
import wave
from pathlib import Path

from .storage import VALIDATE, artifact, digest, lock, read, save, write

RATE = 48000


def pcm(path):
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError(f"Unexpected PCM format in {path}")
        samples = wav.readframes(wav.getnframes())
        if len(samples) < 960 or not any(samples):
            raise ValueError("Speech provider produced empty or silent audio")
        return samples


def sentences(text):
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]


def pronounce(sentence, pronunciations):
    for name, replacement in pronunciations.items():
        sentence = re.sub(
            r"\b" + re.escape(name) + r"\b", lambda _: replacement, sentence
        )
    return sentence


def synthesize(
    run, cache, script, scenes, provider, identity, pronunciations, speakers=None
):
    clips = []
    captions = {}
    used = {key for scene in scenes["scenes"] for key in scene["beats"]}
    for beat in script["beats"]:
        key = beat["id"]
        if key not in used:
            continue
        if (
            scenes.get("schema_version") == "0.3"
            and beat["speaker"] != "narrator"
            and beat["speaker"] not in (speakers or {})
        ):
            raise ValueError("Missing voice assignment for " + beat["speaker"])
        voice, voice_id = (speakers or {}).get(beat["speaker"], (provider, identity))
        content = bytearray()
        cues = []
        marks = {"start": 0}
        for i, sentence in enumerate(sentences(beat["spoken"])):
            speech = pronounce(sentence, pronunciations)
            token = digest([voice_id, speech])
            path = cache / (token + ".wav")
            with lock(cache / (token + ".lock")):
                if not path.exists():
                    with tempfile.TemporaryDirectory(dir=cache) as tmp:
                        tmpwav = Path(tmp) / "audio.wav"
                        voice.speak(speech, tmpwav)
                        pcm(tmpwav)
                        os.replace(tmpwav, path)
                samples = pcm(path)
            start = len(content) // 2
            marks[f"phrase_{i}"] = start
            if i == 1:
                marks["explanation"] = start
            content.extend(samples)
            end = len(content) // 2
            # Long sentences have proportional caption subdivisions within measured sentence boundaries.
            caption = (
                beat["speaker"].title() + " · " + sentence
                if beat["speaker"] in ("alex", "sam")
                else sentence
            )
            lines = textwrap.wrap(caption, width=43, break_long_words=False)
            chunks = ["\n".join(lines[j : j + 2]) for j in range(0, len(lines), 2)]
            total = sum(len(c) for c in chunks)
            count = 0
            for chunk in chunks:
                a = start + round((end - start) * count / total)
                count += len(chunk)
                cues.append([a, start + round((end - start) * count / total), chunk])
            content.extend(bytes(2 * round(RATE * 0.085)))
        marks.setdefault("explanation", 0)
        marks["end"] = len(content) // 2
        dest = Path("audio/narration") / (key + ".wav")
        (run / dest).parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(run / dest), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            wav.writeframes(content)
        clips.append(
            dict(beat=key, path=str(dest), sample_count=len(content) // 2, marks=marks)
        )
        if scenes.get("schema_version") == "0.3":
            clips[-1].update(speaker=beat["speaker"], voice=voice_id[0]["model"])
        captions[key] = cues
    save(run / "audio/phrase_cues.json", captions)
    if scenes.get("schema_version") == "0.3":
        result = dict(
            kind="audio",
            schema_version="0.3",
            game_id=script["game_id"],
            sample_rate=RATE,
            clips=clips,
        )
        VALIDATE(result)
        return result
    return artifact("audio", script["game_id"], sample_rate=RATE, clips=clips)


def timecode(samples):
    total = round(samples * 1000 / RATE)
    seconds, ms = divmod(total, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{sec:02},{ms:03}"


def timeline(run, board, audio, fps):
    slots = []
    events = []
    cues = []
    starts = []
    frame = 0
    clips = {c["beat"]: c for c in audio["clips"]}
    phrases = read(run / "audio/phrase_cues.json")
    dest = run / "audio/mixed_audio.wav"
    with wave.open(str(dest), "wb") as master:
        master.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for scene in board["scenes"]:
            startframe = frame
            for turn_index, key in enumerate(scene["beats"]):
                start = round(frame * RATE / fps)
                clip = clips[key]
                data = pcm(run / clip["path"])
                starts.append(dict(beat=key, start_sample=start))
                master.writeframesraw(data)
                for a, b, text in phrases[key]:
                    cues.append(
                        dict(
                            beat=key,
                            start_sample=start + a,
                            end_sample=start + b,
                            text=text,
                        )
                    )
                for e in scene["events"]:
                    owner, mark = e["anchor"].rsplit(".", 1)
                    if owner == key:
                        f = frame + round(clip["marks"][mark] * fps / RATE)
                        events.append(
                            dict(
                                id=e["id"],
                                frame=f,
                                end_frame=f
                                + (max(2, round(0.42 * fps)) if e["move"] else 1),
                            )
                        )
                end = start + len(data) // 2 + round(scene["pause_ms"] * RATE / 1000)
                frame = math.ceil(end * fps / RATE)
                pad = round(frame * RATE / fps) - start - len(data) // 2
                if (
                    scene.get("signature", {}).get("sound")
                    and turn_index == 0
                    and pad
                    and scene["kind"] in ("parallel", "detective")
                ):
                    import struct

                    count = min(pad, round(0.09 * RATE))
                    pitch = 360 if scene["kind"] == "parallel" else 220
                    tick = b"".join(
                        struct.pack(
                            "<h",
                            round(
                                510
                                * math.sin(2 * math.pi * pitch * j / RATE)
                                * math.sin(math.pi * j / count) ** 2
                            ),
                        )
                        for j in range(count)
                    )
                    master.writeframesraw(tick + bytes(2 * (pad - count)))
                else:
                    master.writeframesraw(bytes(2 * pad))
            slots.append(dict(id=scene["id"], start_frame=startframe, end_frame=frame))
    out = run / "output"
    out.mkdir(exist_ok=True)
    write(
        out / "subtitles.srt",
        "\n\n".join(
            f"{i}\n{timecode(c['start_sample'])} --> {timecode(c['end_sample'])}\n{c['text']}"
            for i, c in enumerate(cues, 1)
        )
        + "\n",
    )
    chapters = []
    last = None
    for scene, slot in zip(board["scenes"], slots):
        if scene["chapter"] != last:
            last = scene["chapter"]
            sec = slot["start_frame"] // fps
            chapters.append(f"{sec//60:02}:{sec%60:02} {last}")
    write(out / "chapters.txt", "\n".join(chapters) + "\n")
    return artifact(
        "timeline",
        audio["game_id"],
        fps=fps,
        sample_rate=RATE,
        total_frames=frame,
        scenes=slots,
        events=events,
        cues=cues,
        clips=starts,
    )
