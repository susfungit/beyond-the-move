"""Frame-addressed board compositor. FFmpeg repeats held frames at the target CFR."""

import bisect
import functools
import json
import math
import os
import re
import subprocess
import tempfile
import textwrap
from pathlib import Path

import chess
from PIL import Image, ImageDraw, ImageFont

from . import broadcast, signature_media, strategy
from .storage import ROOT, digest, file_hash, read, save, write

W, H = 1920, 1080
SIZE = 99
LEFT, TOP = 100, 102
INK = "#101e29"
PAPER = "#f2edde"
BLUE = "#85c8df"
AMBER = "#f1be75"


@functools.lru_cache(None)
def font(size):
    return ImageFont.truetype(str(ROOT / "assets/DejaVuSans.ttf"), size)


def center(square):
    return (
        LEFT + (chess.square_file(square) + 0.5) * SIZE,
        TOP + (7 - chess.square_rank(square) + 0.5) * SIZE,
    )


def line(draw, xy, text, size, color=PAPER):
    draw.text(xy, text, font=font(size), fill=color, anchor="lm")


def fit(draw, xy, text, size, width, color=PAPER):
    while size > 14 and draw.textlength(text, font=font(size)) > width:
        size -= 1
    line(draw, xy, text, size, color)


def arrow(draw, start, end, color):
    x, y = center(chess.parse_square(start))
    a, b = center(chess.parse_square(end))
    angle = math.atan2(b - y, a - x)
    t = 22
    a -= t * math.cos(angle)
    b -= t * math.sin(angle)
    draw.line((x, y, a, b), fill=color, width=9)
    draw.polygon(
        [
            (a, b),
            (a - 27 * math.cos(angle - 0.48), b - 27 * math.sin(angle - 0.48)),
            (a - 27 * math.cos(angle + 0.48), b - 27 * math.sin(angle + 0.48)),
        ],
        fill=color,
    )


def transition(board, move, t):
    pieces = {s: (p, center(s)) for s, p in board.piece_map().items()}
    if move is None or t <= 0:
        return list(pieces.values())
    if t >= 1:
        final = board.copy()
        final.push(move)
        return [(p, center(s)) for s, p in final.piece_map().items()]
    movers = [(move.from_square, move.to_square)]
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        kingside = board.is_kingside_castling(move)
        movers.append(
            (
                chess.square(7 if kingside else 0, rank),
                chess.square(5 if kingside else 3, rank),
            )
        )
    if board.is_capture(move) and t > 0.65:
        victim = move.to_square
        if board.is_en_passant(move):
            victim += -8 if board.turn else 8
        pieces.pop(victim, None)
    result = []
    smooth = t * t * (3 - 2 * t)
    for src, dst in movers:
        p, (x, y) = pieces.pop(src)
        a, b = center(dst)
        result.append((p, (x + (a - x) * smooth, y + (b - y) * smooth)))
    return list(pieces.values()) + result


@functools.lru_cache(16)
def sprite(symbol):
    piece = chess.Piece.from_symbol(symbol)
    img = Image.new("RGBA", (100, 100))
    draw = ImageDraw.Draw(img)
    # Use filled silhouettes with contrasting outlines on both square colors.
    glyph = chess.Piece(piece.piece_type, chess.BLACK).unicode_symbol()
    box = draw.textbbox((0, 0), glyph, font=font(88), stroke_width=1)
    x = (100 - box[2] - box[0]) / 2
    y = (100 - box[3] - box[1]) / 2
    draw.text(
        (x, y),
        glyph,
        fill="#fff7e4" if piece.color else "#223445",
        stroke_width=2,
        stroke_fill="#344552" if piece.color else "#c3c5b8",
        font=font(88),
    )
    return img


@functools.lru_cache(32)
def miniature(fen):
    board = chess.Board(fen)
    cell = 22
    img = Image.new("RGB", (8 * cell, 8 * cell))
    draw = ImageDraw.Draw(img)
    for s in chess.SQUARES:
        x = chess.square_file(s) * cell
        y = (7 - chess.square_rank(s)) * cell
        draw.rectangle(
            (x, y, x + cell - 1, y + cell - 1),
            fill="#ddd9c6" if (x // cell + y // cell) % 2 == 0 else "#788f96",
        )
        piece = board.piece_at(s)
        if piece:
            token = sprite(piece.symbol()).resize(
                (cell, cell), Image.Resampling.LANCZOS
            )
            img.paste(token, (x, y), token)
    return img


def picture(
    game, scene, state, move, t, overlay, main_index, caption, countdown, view=None
):
    image = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(image)
    alt = scene["kind"] == "variation" and scene["events"][0]["kind"] != "restore"
    accent = AMBER if alt else BLUE
    line(d, (96, 50), "Beyond the Move", 38)
    line(d, (960, 54), "EVERY MOVE HAS A STORY", 20, BLUE)
    d.line((96, 81, 1820, 81), fill="#3b505c", width=2)
    for sq in chess.SQUARES:
        x, y = center(sq)
        col = (
            "#ddd9c6"
            if (chess.square_file(sq) + chess.square_rank(sq)) % 2
            else "#788f96"
        )
        if move and sq in (move.from_square, move.to_square):
            col = (
                ("#edcc92" if alt else "#a6d5d4") if sq == move.to_square else "#93b0ac"
            )
        d.rectangle((x - SIZE / 2, y - SIZE / 2, x + SIZE / 2, y + SIZE / 2), fill=col)
    d.rectangle(
        (LEFT - 3, TOP - 3, LEFT + 8 * SIZE + 2, TOP + 8 * SIZE + 2),
        outline=accent,
        width=3,
    )
    for k in range(8):
        d.text(
            (LEFT + (k + 0.5) * SIZE, TOP + 8 * SIZE + 8),
            chr(97 + k),
            font=font(18),
            anchor="mt",
            fill="#c9d1cd",
        )
        d.text(
            (LEFT - 18, TOP + (k + 0.5) * SIZE),
            str(8 - k),
            font=font(18),
            anchor="mm",
            fill="#c9d1cd",
        )
    for piece, (x, y) in transition(state, move, t):
        icon = sprite(piece.symbol())
        image.paste(icon, (round(x) - 50, round(y) - 50), icon)
    if overlay and "diagram" in overlay:
        broadcast.diagram(d, overlay, view["overlay_progress"], center, SIZE)
    elif overlay:
        arrow(d, *overlay["squares"], "#cd673b")
    x = 965
    tag = (
        "ALTERNATIVE LINE"
        if alt
        else (
            "VIEWER CHALLENGE"
            if scene["kind"] == "challenge"
            else "POSITION PREVIEW" if scene["kind"] == "hook" else "ACTUAL GAME"
        )
    )
    line(d, (x, 142), tag, 22, accent)
    line(d, (x, 212), scene["chapter"], 54)
    d.line((x, 265, 1810, 265), fill="#3b505c", width=2)
    event = scene["events"][0]
    if move:
        label = ("What if?   " if alt else "") + (
            "..." if state.turn == chess.BLACK else ". "
        ).join([str(state.fullmove_number), state.san(move)])
    else:
        label = event["label"]
    fit(d, (x, 341), label, 60, 820)
    if scene["kind"] == "challenge":
        line(
            d,
            (x, 417),
            (
                f"{countdown} second{'s' if countdown != 1 else ''} to think"
                if countdown
                else "Find your continuation"
            ),
            30,
            accent,
        )
    else:
        info = (
            "Hypothetical continuation"
            if alt
            else "White to move" if state.turn else "Black to move"
        )
        if move:
            info = (
                ("Possible move for White" if state.turn else "Possible move for Black")
                if alt
                else ("White played" if state.turn else "Black played")
            )
        if scene["kind"] == "lessons":
            info = "Game result   " + game["result"]
        if (
            scene["kind"] == "climax"
            and move
            and state.san(move).endswith("#")
            and t >= 1
        ):
            info = "Checkmate"
        line(d, (x, 419), info, 27, accent)
    for j, (color, key) in enumerate([("WHITE", "White"), ("BLACK", "Black")]):
        y = 511 + j * 80
        line(d, (x, y), color, 18, "#aec0c8")
        fit(d, (x + 123, y), game["tags"].get(key, key), 35, 715)
    d.line((x, 650, 1810, 650), fill="#3b505c", width=2)
    board = state.copy()
    if move and t >= 1:
        board.push(move)
    values = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    total = sum(
        values[p.piece_type] * (1 if p.color else -1)
        for p in board.piece_map().values()
    )
    line(d, (x, 694), "MATERIAL", 18, "#aec0c8")
    line(
        d,
        (x + 160, 694),
        "Level" if total == 0 else f"{'White' if total>0 else 'Black'} +{abs(total)}",
        30,
    )
    line(d, (x, 776), "GAME RECORD", 18, "#aec0c8")
    recent = game["mainline"][max(0, main_index - 6) : main_index]
    fit(
        d,
        (x, 828),
        "   ".join(
            (str(p["fullmove"]) + ". " if p["side"] == "white" else "") + p["san"]
            for p in recent
        )
        or "Starting board",
        30,
        845,
    )
    if view:
        broadcast.rail(d, scene, board, view, overlay, countdown, font, fit)
        if overlay and overlay.get("diagram", {}).get("kind") == "comparison":
            inset = miniature(state.fen())
            image.paste(inset, (1630, 461))
            d.text((1598, 608), "BEFORE", font=font(15), fill=AMBER, anchor="rs")
    d.rectangle((0, 936, W, H), fill="#0b151d")
    lines = caption.splitlines()
    for i, text in enumerate(lines):
        d.text(
            (W / 2, 1008 + (i - (len(lines) - 1) / 2) * 43),
            text,
            anchor="mm",
            font=font(34),
            fill=PAPER,
        )
    return image


def render(run, game, story, tl, positions, ffmpeg):
    fps = tl["fps"]
    output = run / "output"
    output.mkdir(exist_ok=True)
    cache = run / "visuals"
    cache.mkdir(exist_ok=True)
    cues_by_beat = {}
    for cue in tl["cues"]:
        cues_by_beat.setdefault(cue["beat"], []).append(cue)
    timing = {e["id"]: e for e in tl["events"]}
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        tmp = Path(tmp)
        entries = ["ffconcat version 1.0"]
        idx = 0
        version = [
            file_hash(Path(__file__)),
            file_hash(Path(broadcast.__file__)),
            file_hash(Path(signature_media.__file__)),
            file_hash(Path(strategy.__file__)),
            story.get("history"),
            story.get("critical"),
        ]
        for scene, span in zip(story["scenes"], tl["scenes"]):
            local_cues = [
                cue for key in scene["beats"] for cue in cues_by_beat.get(key, [])
            ]
            offset = span["start_frame"]
            base_sample = round(offset * 48000 / fps)
            relative_cues = [
                (
                    c["start_sample"] - base_sample,
                    c["end_sample"] - base_sample,
                    c["text"],
                )
                for c in local_cues
            ]
            relative_events = [
                (
                    timing[e["id"]]["frame"] - offset,
                    timing[e["id"]]["end_frame"] - offset,
                )
                for e in scene["events"]
            ]
            key = digest(
                [
                    version,
                    game["game_id"],
                    scene,
                    positions[scene["entry"]],
                    span["end_frame"] - offset,
                    relative_cues,
                    relative_events,
                    fps,
                ]
            )
            folder = cache / "scenes" / scene["id"] / key[:16]
            folder.mkdir(parents=True, exist_ok=True)
            receipt = folder / "frames.json"
            alias = f"s{idx:05}"
            (tmp / alias).symlink_to(folder.resolve(), target_is_directory=True)
            idx += 1

            def add_frames(recipe):
                for name, length in recipe:
                    entries.extend(
                        [
                            "file " + alias + "/" + name,
                            f"option framerate {fps}",
                            f"duration {length/fps:.9f}",
                        ]
                    )

            if receipt.exists():
                recipe = read(receipt)
                if all((folder / name).is_file() for name, _ in recipe):
                    add_frames(recipe)
                    continue
            recipe = []
            event = scene["events"][0]
            start, end = span["start_frame"], span["end_frame"]
            state = chess.Board(
                positions[
                    scene.get(
                        "diagram_position",
                        scene["exit"] if event["kind"] == "restore" else scene["entry"],
                    )
                ]
            )
            move = state.parse_uci(event["move"]) if event["move"] else None
            t0 = timing[event["id"]]["frame"]
            t1 = timing[event["id"]]["end_frame"]
            frames = {start, end}
            if move:
                frames.update(range(t0, t1 + 1))
            over = next(
                (e for e in scene["events"][1:] if e["kind"] in ("arrow", "diagram")),
                None,
            )
            evaluation_event = next(
                (e for e in scene["events"] if e["kind"] == "evaluation"), None
            )
            reveal_at = (
                timing[evaluation_event["id"]]["frame"] if evaluation_event else start
            )
            ramp = max(2, round(fps * 0.35))
            if evaluation_event:
                frames.update(range(reveal_at, min(end, reveal_at + ramp) + 1, 2))
            overlay_at = timing[over["id"]]["frame"] if over else end
            frames.add(overlay_at)
            if over and "diagram" in over:
                frames.update(range(overlay_at, min(end, overlay_at + ramp) + 1, 2))
            captions = {}
            for cue in local_cues:
                a, b = (
                    round(cue[k] * fps / 48000) for k in ("start_sample", "end_sample")
                )
                captions[a] = cue["text"]
                captions[b] = ""
                frames.update([a, b])
            caption_keys = sorted(captions)
            countdown_frames = round(scene["pause_ms"] * fps / 1000)
            if scene["kind"] == "challenge":
                frames.update(range(end - countdown_frames, end, fps))
            shots = scene.get("signature", {}).get("shots", [])
            shot_frames = [timing[shot["anchor"]]["frame"] for shot in shots]
            shot_lengths = []
            for j, (shot, f) in enumerate(zip(shots, shot_frames)):
                duration = min(
                    (shot_frames[j + 1] if j + 1 < len(shots) else end) - f,
                    round(
                        (
                            1.1
                            if "rewind" in shot
                            else 0.48
                            * max(1, len(shot.get("map", {}).get("moves", [])))
                        )
                        * fps
                    ),
                )
                shot_lengths.append(max(1, duration))
                frames.add(f)
                if (
                    "rewind" in shot
                    or "map" in shot
                    or shot.get("focus") in ("alternative", "actual")
                    or any(shot.get(k, {}).get("move") for k in ("left", "right"))
                ):
                    frames.update(range(f, f + duration + 1))
            if scene.get("chapter_card"):
                frames.update(range(start, min(end, start + fps // 2) + 1, 2))
            sequence = sorted(f for f in frames if start <= f <= end)
            origin = event["position"]
            if origin.startswith("v"):
                main = int(re.match(r"v(\d+)", origin).group(1))
            else:
                main = int(origin[1:])
            if scene["kind"] == "hook":
                main = 0
            for a, b in zip(sequence, sequence[1:]):
                t = min(1, max(0, (a - t0) / max(1, t1 - t0))) if move else 0
                k = bisect.bisect_right(caption_keys, a) - 1
                cap = captions[caption_keys[k]] if k >= 0 else ""
                countdown = (
                    math.ceil((end - a) / fps)
                    if scene["kind"] == "challenge" and a >= end - countdown_frames
                    else 0
                )
                view = None
                if story.get("schema_version") in ("0.2", "0.3"):
                    on_game = move is not None and event["lane"] == "game"
                    cursor = main + int(on_game)
                    visible = scene["kind"] != "challenge" and (
                        scene["evaluation"] == "shown"
                        or scene["evaluation"] == "on_cue"
                        and a >= reveal_at
                    )
                    progress = t if on_game else 1
                    if evaluation_event:
                        progress = max(0, min(1, (a - reveal_at) / ramp))
                    ref = scene.get("diagram_position")
                    reference = ""
                    if ref:
                        played = game["mainline"][int(ref[1:]) - 1]
                        reference = f"After {played['fullmove']}{'.' if played['side']=='white' else '...'} {played['san']}"
                    view = dict(
                        history=story["history"],
                        critical=story["critical"],
                        index=cursor,
                        progress=progress,
                        visible=visible,
                        overlay_progress=max(0, min(1, (a - overlay_at) / ramp)),
                        lesson_reference=reference,
                    )
                if shots:
                    j = max(0, bisect.bisect_right(shot_frames, a) - 1)
                    image = signature_media.frame(
                        game,
                        scene,
                        shots[j],
                        min(1, (a - shot_frames[j]) / shot_lengths[j]),
                        cap,
                        positions,
                        story["history"],
                        scene["evaluation"] == "shown",
                    )
                else:
                    image = picture(
                        game,
                        scene,
                        state,
                        move,
                        t,
                        over if a >= overlay_at else None,
                        main
                        + int(move is not None and event["lane"] == "game" and t >= 1),
                        cap,
                        countdown,
                        view,
                    )
                if "chapter_card" in scene and a - start < fps * 0.5:
                    image = signature_media.chapter(
                        image, scene["chapter_card"], (a - start) / (fps * 0.5)
                    )
                filename = f"frame-{len(recipe):04}.png"
                image.save(folder / filename, compress_level=1)
                recipe.append([filename, b - a])
            save(receipt, recipe)
            add_frames(recipe)
        entries.extend([entries[-3], f"option framerate {fps}"])
        listing = tmp / "frames.txt"
        write(listing, "\n".join(entries) + "\n")
        target = tmp / "master.mp4"
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-i",
            str(run / "audio/mixed_audio.wav"),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            f"fps={fps},format=yuv420p",
            "-t",
            f"{tl['total_frames']/fps:.9f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-threads",
            "4",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=9",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            str(target),
        ]
        subprocess.run(cmd, check=True)
        # Decode every frame and audio packet. Capture actual frame count and signal measurements.
        result = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-nostdin",
                "-xerror",
                "-i",
                str(target),
                "-af",
                "ebur128=peak=true",
                "-progress",
                "pipe:1",
                "-nostats",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        log = result.stderr
        frames = int(re.findall(r"(?m)^frame=(\d+)", result.stdout)[-1])
        if (
            frames != tl["total_frames"]
            or "1920x1080" not in log
            or "Audio: aac" not in log
            or "Video: h264" not in log
        ):
            raise ValueError(
                f"Media validation failed. Decoded frames {frames}, expected {tl['total_frames']}"
            )
        lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1])
        peak = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", log)[-1])
        if peak >= 0 or lufs < -30:
            raise ValueError(
                f"Audio signal validation failed: {lufs} LUFS, {peak} dBTP"
            )
        write(cache / "decode-summary.txt", log[-1800:] + "\n" + result.stdout[-350:])
        os.replace(target, output / "final_video.mp4")
    beats = {
        b["id"]: b["display"]
        for b in read(run / "content/production_script.json")["beats"]
    }
    write(
        output / "transcript.txt",
        "\n\n".join(beats[k] for s in story["scenes"] for k in s["beats"]) + "\n",
    )
    return dict(
        frames=frames,
        seconds=frames / fps,
        lufs=lufs,
        true_peak_dbtp=peak,
        checks=dict(
            chess="Every actual move and candidate PV replayed; every mainline and branch endpoint checked.",
            decode=f"Decoded {frames} H.264 frames and AAC audio at 1920×1080.",
            audio=f"Decoded signal {lufs} LUFS integrated, {peak} dBTP.",
            timing="Caption and animation events compiled against actual 48 kHz narration.",
        ),
    )
