# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Tuomas Halonen
"""RCCE's evaluation: how good is a position?

Evaluator().evaluate(board) returns centipawns (100 is about one pawn) from
the point of view of the side to move: positive means that side is better.
Checkmate and stalemate are left to search.py.

All numbers are RCCE's own hand-picked starting values, meant to be tuned.
"""

import chess

# (middlegame, endgame)
VALUES = {
    chess.PAWN: (90, 115),
    chess.KNIGHT: (320, 300),
    chess.BISHOP: (335, 325),
    chess.ROOK: (480, 520),
    chess.QUEEN: (950, 940),
    chess.KING: (0, 0),
}
PHASE = {chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4}
MAX_PHASE = 24
MOBILITY = {chess.KNIGHT: 4, chess.BISHOP: 4, chess.ROOK: 2, chess.QUEEN: 1}
PASSED_BONUS = [0, 10, 15, 25, 45, 70, 110, 0]  # by rank reached
TEMPO = 10


def square_bonus(piece: int, square: int):
    """Placement bonus for a White piece, as (middlegame, endgame)."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    center = int(4 - abs(file - 3.5) - abs(rank - 3.5))  # -3 edge, 3 middle

    if piece == chess.PAWN:
        middle = 14 if file in (3, 4) and 2 <= rank <= 4 else 0
        return (rank - 1) * 4 + middle, (rank - 1) * 10
    if piece == chess.KNIGHT:
        return center * 10, center * 6
    if piece == chess.BISHOP:
        return center * 6, center * 4
    if piece == chess.ROOK:
        seventh = 20 if rank == 6 else 0
        return seventh + (8 if file in (3, 4) else 0), seventh
    if piece == chess.QUEEN:
        return center * 2, center * 4
    # King: hide in the middlegame, come to the center in the endgame.
    castled = 30 if rank == 0 and file in (1, 2, 6) else 0
    return castled - rank * 20, center * 12


TABLES = {p: [square_bonus(p, s) for s in chess.SQUARES] for p in chess.PIECE_TYPES}


def front_mask(color: bool, square: int, distance: int = 7) -> int:
    """Squares ahead of `square` on its own and the neighboring files."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    step = 1 if color == chess.WHITE else -1
    mask = 0
    for f in range(max(0, file - 1), min(8, file + 2)):
        for d in range(1, distance + 1):
            r = rank + step * d
            if 0 <= r < 8:
                mask |= chess.BB_SQUARES[chess.square(f, r)]
    return mask


COLORS = (chess.WHITE, chess.BLACK)
PASSED = {c: [front_mask(c, s) for s in chess.SQUARES] for c in COLORS}
SHIELD = {c: [front_mask(c, s, 2) for s in chess.SQUARES] for c in COLORS}
NEIGHBORS = [
    (chess.BB_FILES[f - 1] if f > 0 else 0) | (chess.BB_FILES[f + 1] if f < 7 else 0)
    for f in range(8)
]


class Evaluator:
    def evaluate(self, board: chess.Board) -> int:
        if board.is_insufficient_material():
            return 0

        mg = eg = phase = 0
        for color in COLORS:
            sign = 1 if color == chess.WHITE else -1
            own_pawns = board.pieces_mask(chess.PAWN, color)
            enemy_pawns = board.pieces_mask(chess.PAWN, not color)
            own_pieces = board.occupied_co[color]

            for piece in chess.PIECE_TYPES:
                for square in chess.scan_forward(board.pieces_mask(piece, color)):
                    # Black uses the same tables, mirrored.
                    seen = square if color else chess.square_mirror(square)
                    m = VALUES[piece][0] + TABLES[piece][seen][0]
                    e = VALUES[piece][1] + TABLES[piece][seen][1]
                    phase += PHASE.get(piece, 0)
                    file = chess.square_file(square)

                    if piece in MOBILITY:
                        reach = board.attacks_mask(square) & ~own_pieces
                        moves = chess.popcount(reach) * MOBILITY[piece]
                        m += moves
                        e += moves

                    if piece == chess.PAWN:
                        if chess.popcount(own_pawns & chess.BB_FILES[file]) > 1:
                            m -= 12
                            e -= 20
                        if not own_pawns & NEIGHBORS[file]:
                            m -= 14
                            e -= 12
                        if not enemy_pawns & PASSED[color][square]:
                            bonus = PASSED_BONUS[chess.square_rank(seen)]
                            m += bonus // 2
                            e += bonus
                    elif piece == chess.ROOK:
                        if not own_pawns & chess.BB_FILES[file]:
                            m += 14 if enemy_pawns & chess.BB_FILES[file] else 28
                    elif piece == chess.KING:
                        m += 12 * chess.popcount(SHIELD[color][square] & own_pawns)

                    mg += sign * m
                    eg += sign * e

            if chess.popcount(board.pieces_mask(chess.BISHOP, color)) >= 2:
                mg += sign * 30
                eg += sign * 45

        phase = min(phase, MAX_PHASE)
        score = int((mg * phase + eg * (MAX_PHASE - phase)) / MAX_PHASE)
        if board.turn == chess.BLACK:
            score = -score
        return score + TEMPO