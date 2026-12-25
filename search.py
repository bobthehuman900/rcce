# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Tuomas Halonen
"""RCCE's search: iterative deepening, alpha-beta and quiescence."""

import time

import chess

MATE = 100_000
MATE_BOUND = MATE - 1000  # scores beyond this mean a forced mate
INFINITY = MATE + 1
EXACT, LOWER, UPPER = 0, 1, 2  # kinds of stored score
ORDER_VALUE = [0, 1, 3, 3, 5, 9, 20]  # indexed by piece type
BACK_RANKS = chess.BB_RANK_1 | chess.BB_RANK_8


class OutOfTime(Exception):
    pass


class Searcher:
    def __init__(self, evaluator, max_depth: int = 8):
        self.evaluator = evaluator
        self.max_depth = max_depth

    def search(self, board: chess.Board, time_limit=None) -> chess.Move:
        """Return the best move found. The position must have a legal move."""
        moves = list(board.legal_moves)
        if len(moves) == 1:
            return moves[0]

        start = time.monotonic()
        self.nodes = 0
        self.table = {}
        self.killers = {}
        self.root_move = None
        best = moves[0]

        for depth in range(1, self.max_depth + 1):
            # Depth 1 always finishes, so there is a sensible move.
            self.deadline = start + time_limit if time_limit and depth > 1 else None
            try:
                score = self.negamax(board.copy(), depth, -INFINITY, INFINITY, 0)
            except OutOfTime:
                break
            best = self.root_move
            elapsed = time.monotonic() - start
            print(f"info depth {depth} score {self.score_text(score)} "
                  f"nodes {self.nodes} time {int(elapsed * 1000)} "
                  f"pv {best.uci()}", flush=True)
            if abs(score) > MATE_BOUND and MATE - abs(score) <= depth:
                break  # the mate is already proven
            if time_limit and elapsed > time_limit / 2:
                break  # the next depth would not finish anyway
        return best

    def negamax(self, board, depth, alpha, beta, ply) -> int:
        """Score the position for the side to move (alpha-beta)."""
        self.tick()

        if ply > 0:
            if board.is_repetition(2) or board.is_insufficient_material():
                return 0
            if board.halfmove_clock >= 100 and not board.is_checkmate():
                return 0

        in_check = board.is_check()
        if in_check and ply < self.max_depth * 2:
            depth += 1  # look further when a king is in danger
        if depth <= 0:
            return self.quiesce(board, alpha, beta, ply)

        # python-chess's own repetition key: fast, but a private method.
        key = board._transposition_key()
        entry = self.table.get(key)
        first = None
        if entry:
            stored_depth, stored, kind, first = entry
            # Mate scores are stored relative to this position.
            if stored > MATE_BOUND:
                stored -= ply
            elif stored < -MATE_BOUND:
                stored += ply
            if ply > 0 and stored_depth >= depth:
                if (kind == EXACT
                        or (kind == LOWER and stored >= beta)
                        or (kind == UPPER and stored <= alpha)):
                    return stored

        moves = list(board.legal_moves)
        if not moves:
            return -MATE + ply if in_check else 0  # mate or stalemate
        self.order(board, moves, first, ply)

        original_alpha = alpha
        best_score, best_move = -INFINITY, moves[0]
        for move in moves:
            board.push(move)
            score = -self.negamax(board, depth - 1, -beta, -alpha, ply + 1)
            board.pop()

            if score > best_score:
                best_score, best_move = score, move
            alpha = max(alpha, score)
            if alpha >= beta:  # the opponent would never allow this line
                if not board.is_capture(move):
                    self.killers[ply] = move
                break

        if best_score <= original_alpha:
            kind = UPPER
        elif best_score >= beta:
            kind = LOWER
        else:
            kind = EXACT
        stored = best_score
        if stored > MATE_BOUND:
            stored += ply
        elif stored < -MATE_BOUND:
            stored -= ply
        self.table[key] = (depth, stored, kind, best_move)

        if ply == 0:
            self.root_move = best_move
        return best_score

    def quiesce(self, board, alpha, beta, ply) -> int:
        """Keep following captures and promotions until things calm down."""
        self.tick()

        if board.is_check():
            # No standing still while in check: try every escape.
            moves = list(board.legal_moves)
            if not moves:
                return -MATE + ply
            best = -INFINITY
        else:
            best = self.evaluator.evaluate(board)
            if best >= beta:
                return best
            alpha = max(alpha, best)
            moves = list(board.generate_legal_captures())
            moves += [
                m for m in board.generate_legal_moves(
                    board.pawns, BACK_RANKS & ~board.occupied)
                if m.promotion == chess.QUEEN
            ]

        if ply >= 64:  # safety net
            return self.evaluator.evaluate(board)

        self.order(board, moves, None, ply)
        for move in moves:
            board.push(move)
            score = -self.quiesce(board, -beta, -alpha, ply + 1)
            board.pop()
            best = max(best, score)
            alpha = max(alpha, score)
            if alpha >= beta:
                break
        return best

    def order(self, board, moves, first, ply) -> None:
        """Put promising moves first, so alpha-beta can cut off sooner."""
        killer = self.killers.get(ply)

        def priority(move):
            if move == first:
                return 10_000
            score = 0
            if move.promotion:
                score += 900 + ORDER_VALUE[move.promotion]
            if board.is_capture(move):
                # Best victim first, then cheapest attacker.
                victim = board.piece_type_at(move.to_square) or chess.PAWN
                attacker = board.piece_type_at(move.from_square)
                score += 1000 + 10 * ORDER_VALUE[victim] - ORDER_VALUE[attacker]
            elif move == killer:
                score += 500
            return score

        moves.sort(key=priority, reverse=True)

    def tick(self) -> None:
        self.nodes += 1
        if self.deadline and self.nodes % 512 == 0:
            if time.monotonic() > self.deadline:
                raise OutOfTime

    @staticmethod
    def score_text(score: int) -> str:
        if abs(score) <= MATE_BOUND:
            return f"cp {score}"
        moves = (MATE - abs(score) + 1) // 2
        return f"mate {moves if score > 0 else -moves}"