import io
import re
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .storage import artifact, digest, read, save

OPERA_MOVES = "e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 Nxb5 cxb5 Bxb5+ Nbd7 O-O-O Rd8 Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7 Qb8+ Nxb8 Rd8#"
OPERA_SOURCE = "https://www.optichess.com/learn/opera-game/"


def opera(game):
    return (
        " ".join(p["san"] for p in game["mainline"]) == OPERA_MOVES
        and game["start_fen"] == chess.STARTING_FEN
    )


def ingest(text):
    # python-chess intentionally skips unrecognized tokens. Reject unexpected text first.
    movetext = re.sub(r"(?m)^\s*\[.*\]\s*$", "", text)
    movetext = re.sub(r"\{[^}]*\}|;[^\n]*|(?m:^%[^\n]*)", " ", movetext)
    nesting = 0
    for symbol in re.findall(r"[()]", movetext):
        nesting += 1 if symbol == "(" else -1
        if nesting < 0:
            raise ValueError("Unmatched closing variation")
    if nesting:
        raise ValueError("Unclosed variation")
    result_tokens = list(
        re.finditer(r"(?<![\w/])(?:1/2-1/2|0-1|1-0|\*)(?![\w/])", movetext)
    )
    if len(result_tokens) > 1 or (
        result_tokens and movetext[result_tokens[0].end() :].strip()
    ):
        raise ValueError("Extra moves or results after PGN termination")
    header_result = re.search(r'(?m)^\[Result\s+"([^"]+)"\]', text)
    if result_tokens and header_result and header_result[1] != result_tokens[0][0]:
        raise ValueError("Header result disagrees with movetext")
    movetext = re.sub(r"\d+\.{1,3}|\$\d+|[!?()+#]", " ", movetext)
    for token in movetext.split():
        if not re.fullmatch(
            r"(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=?[QRBN])?|[O0]-[O0](?:-[O0])?|1-0|0-1|1/2-1/2|\*|\.\.\.)",
            token,
        ):
            raise ValueError(f"Invalid PGN token: {token}")
    stream = io.StringIO(text)
    tree = chess.pgn.read_game(stream)
    if tree is None or tree.errors or chess.pgn.read_game(stream) is not None:
        raise ValueError("Expected exactly one complete, parseable PGN game")
    board = tree.board()
    if type(board) is not chess.Board or board.chess960 or not board.is_valid():
        raise ValueError("Invalid or unsupported starting position")

    def verify(node, state):
        for child in node.variations:
            if state.is_game_over() or child.move not in state.legal_moves:
                raise ValueError(f"Illegal move at {state.fen()}")
            state.push(child.move)
            verify(child, state)
            state.pop()

    verify(tree, board)
    pos = [dict(id="p0", fen=board.fen(), path=[])]
    plies = []
    for idx, node in enumerate(tree.mainline(), 1):
        move = node.move
        plies.append(
            dict(
                id=f"m{idx}",
                before=pos[-1]["id"],
                after=f"p{idx}",
                fullmove=board.fullmove_number,
                side="white" if board.turn else "black",
                san=board.san(move),
                uci=move.uci(),
                clock_seconds=node.clock(),
                comment=node.comment,
                nags=sorted(node.nags),
            )
        )
        board.push(move)
        pos.append(
            dict(
                id=f"p{idx}", fen=board.fen(), path=[m.uci() for m in board.move_stack]
            )
        )
    if not plies:
        raise ValueError("The game has no moves")
    result = tree.headers.get("Result", "*")
    if board.outcome() and board.result() != result:
        raise ValueError("Terminal position disagrees with the PGN result")
    sha = digest(text.encode())
    game = artifact(
        "game",
        sha[:16],
        source_sha256=sha,
        tags=dict(tree.headers),
        start_fen=pos[0]["fen"],
        result=result,
        positions=pos,
        mainline=plies,
        annotated_tree_path="input/game.pgn",
        sources={},
    )
    if opera(game):
        game["sources"]["opera_score"] = OPERA_SOURCE
    return game


def score(value):
    white = value.white()
    if white.is_mate():
        return dict(
            mate_for="white" if white > chess.engine.Cp(0) else "black",
            moves=abs(white.mate()),
        )
    return dict(cp_white=white.score())


def material(board):
    return {
        f"{chess.COLOR_NAMES[color]}_{chess.piece_name(piece)}": len(
            board.pieces(piece, color)
        )
        for color in chess.COLORS
        for piece in chess.PIECE_TYPES
    }


def spoken_move(board, move):
    if board.is_castling(move):
        return (
            "castles kingside"
            if board.is_kingside_castling(move)
            else "castles queenside"
        )
    piece = chess.piece_name(board.piece_type_at(move.from_square))
    target = chess.square_name(move.to_square)
    san = board.san(move)
    origin = chess.square_name(move.from_square)
    disambiguate = piece != "pawn" and len(re.sub("[x+#]", "", san)) > 3
    who = f"{piece} from {origin[0].upper()} {origin[1]}" if disambiguate else piece
    verb = "takes" if board.is_capture(move) else "to"
    phrase = f"{who} {verb} {target[0].upper()} {target[1]}"
    if move.promotion:
        phrase += ", promoting to a " + chess.piece_name(move.promotion)
    return phrase + (
        ", checkmate" if san.endswith("#") else ", check" if san.endswith("+") else ""
    )


def analyze(game, spec, executable, cache, limit_lines, education=None):
    board = chess.Board(game["start_fen"])
    rows, facts, branches = [], [], []
    engine = chess.engine.SimpleEngine.popen_uci(executable)
    engine.configure({"Threads": spec["threads"], "Hash": spec["hash_mb"]})

    def search(state, depth, roots=None):
        key = digest(
            [game["start_fen"], [m.uci() for m in state.move_stack], spec, depth, roots]
        )
        path = cache / (key + ".json")
        if path.exists():
            return read(path)
        # A unique game token clears search state for an independent request.
        options = dict(game=object(), multipv=1 if roots else spec["multipv"])
        if roots:
            options["root_moves"] = [chess.Move.from_uci(m) for m in roots]
        infos = engine.analyse(state, chess.engine.Limit(depth=depth), **options)
        out = [
            dict(
                uci=v["pv"][0].uci(),
                pv=[m.uci() for m in v["pv"]],
                depth=v["depth"],
                score=score(v["score"]),
            )
            for v in infos
        ]
        save(path, out)
        return out

    try:
        for idx, ply in enumerate(game["mainline"]):
            candidates = search(board, spec["depth"])
            uci = ply["uci"]
            played = next((v for v in candidates if v["uci"] == uci), None)
            if played is None:
                played = search(board, spec["depth"], [uci])[0]
            move = chess.Move.from_uci(uci)
            tags = [
                name
                for name, active in (
                    ("capture", board.is_capture(move)),
                    ("castle", board.is_castling(move)),
                    ("check", board.gives_check(move)),
                    ("promotion", move.promotion),
                )
                if active
            ]
            pre = candidates[0]["score"]
            cp, actual = pre.get("cp_white"), played["score"].get("cp_white")
            loss = (
                max(0, (cp - actual) * (1 if board.turn else -1))
                if cp is not None and actual is not None
                else None
            )
            quality = "best" if candidates[0]["uci"] == uci else "candidate"
            if loss and loss >= 50:
                quality = (
                    "blunder"
                    if loss >= 250
                    else "mistake" if loss >= 120 else "inaccuracy"
                )
            if board.legal_moves.count() == 1:
                quality = "forced"
            board.push(move)
            if board.is_game_over():
                terminal = {"1-0": "white_win", "0-1": "black_win", "1/2-1/2": "draw"}
                post = {"terminal": terminal[board.result()]}
            else:
                post = search(board, spec["depth"])[0]["score"]
            change = pre.get("mate_for") != played["score"].get("mate_for")
            importance = min(
                1,
                (loss or 0) / 500
                + 0.20 * len(tags)
                + 0.55 * change
                + 0.5 * board.is_checkmate(),
            )
            evidence = f"fact-{ply['id']}"
            facts.append(
                dict(
                    id=evidence,
                    position=ply["after"],
                    predicate="played_transition",
                    squares=[
                        chess.square_name(move.from_square),
                        chess.square_name(move.to_square),
                    ],
                    line=None,
                    source=ply["id"],
                    description=f"{ply['side']} played {ply['san']}. Events: {', '.join(tags)}.",
                )
            )
            rows.append(
                dict(
                    ply=ply["id"],
                    pre=pre,
                    post=post,
                    played=played,
                    best=candidates[0]["uci"],
                    candidates=candidates,
                    loss_cp=loss,
                    mate_transition=change,
                    material_after=material(board),
                    phase=(
                        "opening"
                        if idx < 16
                        else "endgame" if len(board.piece_map()) <= 12 else "middlegame"
                    ),
                    quality=quality,
                    tags=tags,
                    facts=[evidence],
                    importance=importance,
                    importance_reasons=tags + [quality],
                )
            )
        if education is not None:
            from .educational import assess, choose_branches

            for i, (ply, row) in enumerate(zip(game["mainline"], rows)):
                assess(
                    chess.Board(game["positions"][i]["fen"]),
                    ply,
                    row,
                    education,
                    game["mainline"][i + 1]["uci"] if i + 1 < len(rows) else None,
                )
            proposed = [
                (i, u)
                for i, u, _ in choose_branches(game, rows, education, limit_lines)
            ]
        else:
            proposed = [(7, "d6e5"), (14, "b3b7")] if opera(game) else []
            for i in sorted(range(len(rows)), key=lambda i: -rows[i]["importance"]):
                for candidate in rows[i]["candidates"]:
                    if candidate["uci"] != game["mainline"][i]["uci"]:
                        proposed.append((i, candidate["uci"]))
                        break
        used = set()
        for i, root in proposed:
            if len(branches) >= limit_lines:
                break
            if i in used:
                continue
            origin = game["positions"][i]
            state = chess.Board(game["start_fen"])
            for u in origin["path"]:
                state.push_uci(u)
            answer = search(state, spec["critical_depth"], [root])[0]
            length = (
                4
                if education is None
                else min(
                    education["max_branch_plies"], 2 + round(rows[i]["importance"] * 4)
                )
            )
            moves = answer["pv"][:length]
            san = state.variation_san([chess.Move.from_uci(u) for u in moves])
            for u in moves:
                state.push_uci(u)
            branches.append(
                dict(
                    id=f"v{i}",
                    origin=origin["id"],
                    source="engine",
                    moves=moves,
                    end_fen=state.fen(),
                    lesson=san,
                )
            )
            used.add(i)
    finally:
        engine.quit()
    return artifact(
        "analysis",
        game["game_id"],
        engine=spec,
        rows=rows,
        facts=facts,
        variations=branches,
        thresholds=dict(inaccuracy=50, mistake=120, blunder=250),
    )
