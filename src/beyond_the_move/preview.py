import os
import tempfile
import wave
from pathlib import Path

from .media import render
from .pipeline import ffmpeg_path
from .storage import read, save


def preview(run, scene_id):
    """Render one measured scene, including its own audio and subtitle cues."""
    board = read(run / "content/storyboard.json")
    timeline = read(run / "content/timeline.json")
    scene = next((s for s in board["scenes"] if s["id"] == scene_id), None)
    if scene is None:
        raise ValueError("Unknown scene ID")
    span = next(s for s in timeline["scenes"] if s["id"] == scene_id)
    fps = timeline["fps"]
    start, end = span["start_frame"], span["end_frame"]
    a, b = round(start * 48000 / fps), round(end * 48000 / fps)
    timeline["total_frames"] = end - start
    timeline["scenes"] = [dict(id=scene_id, start_frame=0, end_frame=end - start)]
    ids = {e["id"] for e in scene["events"]}
    timeline["events"] = [
        dict(id=e["id"], frame=e["frame"] - start, end_frame=e["end_frame"] - start)
        for e in timeline["events"]
        if e["id"] in ids
    ]
    timeline["cues"] = [
        dict(c, start_sample=c["start_sample"] - a, end_sample=c["end_sample"] - a)
        for c in timeline["cues"]
        if c["beat"] in scene["beats"]
    ]
    timeline["clips"] = [
        dict(c, start_sample=c["start_sample"] - a)
        for c in timeline["clips"]
        if c["beat"] in scene["beats"]
    ]
    board["scenes"] = [scene]
    dest = run / "visuals/previews" / (scene_id + ".mp4")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmpdir:
        tmp = Path(tmpdir)
        (tmp / "audio").mkdir()
        save(
            tmp / "content/production_script.json",
            read(run / "content/production_script.json"),
        )
        with (
            wave.open(str(run / "audio/mixed_audio.wav")) as src,
            wave.open(str(tmp / "audio/mixed_audio.wav"), "wb") as target,
        ):
            target.setparams(src.getparams())
            src.setpos(a)
            target.writeframes(src.readframes(b - a))
        render(
            tmp,
            read(run / "input/game.json"),
            board,
            timeline,
            read(run / "content/verified_positions.json"),
            ffmpeg_path(),
        )
        os.replace(tmp / "output/final_video.mp4", dest)
    return dest
