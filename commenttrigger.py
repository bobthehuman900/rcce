# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Tuomas Halonen
"""Pick RCCE's comment from comments.txt, based on what just happened.

It returns the text, and uci.py prints it as a UCI "info string" line.
"""

import random

import chess

QUOTES = "\"'\u201c\u201d "


def load_comments(path) -> dict:
    """Read comments.txt into {"bishop:capture": ["..."], ...}."""
    comments = {}
    block = None  # key of the { } block being read
    try:
        with open(path, encoding="utf-8-sig") as file:
            lines = file.read().splitlines()
    except OSError as error:
        print(f"info string Could not read comments: {error}", flush=True)
        return comments

    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if block:
            if line == "}":
                block = None
            elif line != "{":
                comments.setdefault(block, []).append(line.strip(QUOTES))
        elif line.lower().startswith("idle:"):
            if "=" in line:
                text = line.split("=", 1)[1].strip(QUOTES)
                comments.setdefault("idle", []).append(text)
            else:
                block = "idle"
        elif "=" in line:
            key, text = line.split("=", 1)
            comments.setdefault(key.strip().lower(), []).append(text.strip(QUOTES))
    # Drop blank "" entries, so unfilled template lines are ignored.
    filled = {key: [t for t in texts if t] for key, texts in comments.items()}
    return {key: texts for key, texts in filled.items() if texts}


def move_event(before: chess.Board, move: chess.Move, color: bool):
    """Return (importance, key) pairs for one move, seen from RCCE's side."""
    mine = before.turn == color
    events = []
    if mine and move.promotion:
        name = chess.piece_name(move.promotion)
        events += [(100, f"{name}:promote"), (99, "pawn:promote")]
    if before.is_capture(move):
        # En passant leaves the target square empty: the victim is a pawn.
        victim = before.piece_type_at(move.to_square) or chess.PAWN
        action = "capture" if mine else "captured"
        events.append((victim, f"{chess.piece_name(victim)}:{action}"))
    return events


class CommentTrigger:
    def __init__(self, path):
        self.comments = load_comments(path)

    def comment(self, board: chess.Board, color: bool):
        """Return one comment for this position, or None."""
        if board.is_checkmate():
            # The side to move is the side that got mated.
            return self.pick("lost:comment" if board.turn == color else "won:comment")
        if (board.is_game_over() or board.is_repetition(3)
                or board.halfmove_clock >= 100):
            return self.pick("stale:comment")

        events = []
        earlier = board.copy()
        for _ in range(min(2, len(earlier.move_stack))):
            move = earlier.pop()  # now `earlier` is the position before it
            events += move_event(earlier, move, color)

        # Comment on the biggest event that has a line written for it.
        for _, key in sorted(events, reverse=True):
            if key in self.comments:
                return self.pick(key)
        return self.pick("idle")

    def pick(self, key: str):
        options = self.comments.get(key)
        return random.choice(options) if options else None