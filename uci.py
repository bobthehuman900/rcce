# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Tuomas Halonen
"""UCI communication: read commands from the GUI and answer them.

Expects:
    searcher.search(board, time_limit) -> chess.Move
        (time_limit is in seconds, or None for no limit)
    commenter.comment(board, color) -> str or None
        (board is the position after the latest move, color is RCCE's side)
"""

import chess


def send(line: str) -> None:
    # The GUI reads through a pipe, so flush or it may wait forever.
    print(line, flush=True)


class UCI:
    def __init__(self, searcher, commenter):
        self.searcher = searcher
        self.commenter = commenter
        self.new_game()

    def new_game(self) -> None:
        self.board = chess.Board()
        self.color = None  # unknown until the first "go"
        self.end_reported = False

    def run(self) -> None:
        while True:
            try:
                tokens = input().split()
            except EOFError:
                break
            if not tokens:
                continue

            command, args = tokens[0], tokens[1:]
            if command == "uci":
                send("id name RCCE")
                send("id author Tuomas Halonen")
                send("uciok")
            elif command == "isready":
                send("readyok")
            elif command == "ucinewgame":
                self.new_game()
            elif command == "position":
                self.position(args)
            elif command == "go":
                self.go(args)
            elif command == "quit":
                break
            # Unknown commands are ignored, as UCI asks.

    def position(self, args: list) -> None:
        split = args.index("moves") if "moves" in args else len(args)
        setup, moves = args[:split], args[split + 1:]
        try:
            if setup == ["startpos"]:
                board = chess.Board()
            elif setup[:1] == ["fen"]:
                board = chess.Board(" ".join(setup[1:]))
            else:
                return
            for move in moves:
                board.push_uci(move)
        except ValueError as error:
            send(f"info string Bad position: {error}")
            return
        self.board = board

        # Catches the opponent ending the game, if the GUI tells us.
        if self.color is not None and board.is_game_over():
            self.say(board)

    def go(self, args: list) -> None:
        if self.board.is_game_over() and not any(self.board.legal_moves):
            send("bestmove 0000")
            return

        self.color = self.board.turn
        move = self.searcher.search(self.board.copy(), self.time_limit(args))

        after = self.board.copy()
        after.push(move)
        self.say(after)
        send(f"bestmove {move.uci()}")

    def time_limit(self, args: list):
        """Return how many seconds to think, or None for no limit."""
        values = {}
        for name, value in zip(args, args[1:]):
            if value.lstrip("-").isdigit():
                values[name] = int(value) / 1000  # UCI uses milliseconds

        if "movetime" in values:
            return values["movetime"]

        side = "w" if self.board.turn == chess.WHITE else "b"
        if side + "time" not in values:
            return 10.0
        remaining = values[side + "time"]
        increment = values.get(side + "inc", 0)
        # A simple rule: a slice of the clock plus most of the increment.
        budget = remaining / 30 + increment * 0.8
        return max(0.05, min(budget, remaining * 0.5))

    def say(self, board: chess.Board) -> None:
        over = board.is_game_over()
        if over and self.end_reported:
            return
        text = self.commenter.comment(board, self.color)
        if text:
            send(f"info string {text}")
        self.end_reported = over