"""PuzzleSearch: パズドラのスクリーンショットから盤面を認識し、ビームサーチでルートを探索する。"""

from .board import COLOR_NAMES, COLS, ROWS
from .solver import SolveResult, solve, solve_iter

__all__ = ["COLOR_NAMES", "COLS", "ROWS", "SolveResult", "solve", "solve_iter"]
