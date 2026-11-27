import json
import shutil
import subprocess
from pathlib import Path

from .storage import save


def media_checks(run, timeline, render):
    fps = timeline["fps"]
    checks = []

    def check(key, result, detail):
        checks.append(
            {
                "id": key,
                "status": "pass" if result else "fail",
                "detail": detail,
                "references": [],
            }
        )

    check(
        "audio_level",
        abs(render["lufs"] + 16) <= 1 and render["true_peak_dbtp"] <= -1,
        f"Decoded {render['lufs']} LUFS, {render['true_peak_dbtp']} dBTP.",
    )
    end = round(timeline["total_frames"] * 48000 / fps)
    cursor = 0
    valid = True
    for cue in timeline["cues"]:
        valid &= (
            cursor <= cue["start_sample"] < cue["end_sample"] <= end
            and len(cue["text"].splitlines()) <= 2
        )
        cursor = cue["end_sample"]
    check(
        "subtitle_intervals",
        valid,
        "All caption intervals are ordered and inside the film; two lines maximum.",
    )
    if shutil.which("ffprobe"):
        raw = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,duration,width,height,r_frame_rate,pix_fmt,sample_rate",
                "-of",
                "json",
                str(run / "output/final_video.mp4"),
            ]
        )
        data = json.loads(raw)
        save(run / "output/media_probe.json", data)
        video = next(s for s in data["streams"] if s["codec_name"] == "h264")
        audio = next(s for s in data["streams"] if s["codec_name"] == "aac")
        delta = abs(float(video["duration"]) - float(audio["duration"]))
        check(
            "stream_alignment",
            delta <= 1 / fps,
            f"Audio and video durations differ by {delta:.6f} seconds.",
        )
    return checks
