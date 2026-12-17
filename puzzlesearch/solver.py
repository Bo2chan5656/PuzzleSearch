"""ビームサーチによるルート探索。

元の パズドラ解析ツール.py の BEAM_SEARCH() と同じ考え方:
  * 30 マスすべてを開始位置の候補にする
  * 1 手ずつ 4 方向に動かして候補を作り (直前の逆戻りは禁止)、
    その時点で指を離した場合のコンボ数 (落としあり・落ちコンなし) を評価値にする
  * 評価値の高い順に BEAM_WIDTH 個だけ残して次の手へ進む
  * それまでで最もコンボ数が多いルートを記録する (同点なら手数の短い方)

高速化のための変更点 (探索結果の考え方は同じ):
  * 各候補が「動かした後の盤面」を持ち、1 手ごとに 1 回入れ替えるだけで済ませる
    (元は毎回ルートを最初から再生し、deepcopy していた)
  * 同じ手数で「同じ盤面・同じ指の位置」になった候補は 1 つにまとめる
  * 理論上の最大コンボ数に達したら、それ以上は増えないので探索を打ち切る
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Iterator, List, Optional, Sequence, Tuple, Union

from . import board as B

DEFAULT_MAX_MOVES = 20
DEFAULT_BEAM_WIDTH = 2000


@dataclass
class Progress:
    depth: int  # 探索済みの手数
    max_moves: int
    best_combos: int
    best_moves: int
    elapsed: float


@dataclass
class SolveResult:
    board: B.Board  # 初期盤面
    route: List[int]  # 通るマスのインデックス (先頭が開始位置)
    combos: int
    max_possible: int
    elapsed: float
    beam_width: int
    max_moves: int
    searched_depth: int  # 打ち切りまでに探索した手数
    moved_board: B.Board = field(init=False)  # ルート通りに動かした直後の盤面
    cascade: List[B.CascadeStep] = field(init=False)

    def __post_init__(self):
        self.moved_board = B.apply_route(self.board, self.route)
        total, self.cascade = B.resolve(self.moved_board)
        if total != self.combos:  # 探索中の評価と再計算が食い違うことはないはず
            raise AssertionError(f"combo mismatch: search={self.combos} resolve={total}")

    @property
    def moves(self) -> int:
        return len(self.route) - 1

    @property
    def start(self) -> Tuple[int, int]:
        """開始位置 (row, col)。"""
        return B.position(self.route[0])

    @property
    def directions(self) -> List[str]:
        return B.route_directions(self.route)


# 探索ノード: (盤面, 指の位置, 直前の方向, ルートの連結リスト (位置, 親))
_Node = Tuple[B.Board, int, int, tuple]


def _unwind(link: tuple) -> List[int]:
    route = []
    while link:
        route.append(link[0])
        link = link[1]
    route.reverse()
    return route


def solve_iter(
    board: Sequence[int],
    max_moves: int = DEFAULT_MAX_MOVES,
    beam_width: int = DEFAULT_BEAM_WIDTH,
) -> Iterator[Union[Progress, SolveResult]]:
    """1 手探索するごとに Progress を返し、最後に SolveResult を返すジェネレータ。"""
    board = B.validate(board)
    if max_moves < 1:
        raise ValueError("max_moves は 1 以上にしてください")
    if beam_width < 1:
        raise ValueError("beam_width は 1 以上にしてください")

    started = time.perf_counter()
    upper = B.max_possible_combos(board)
    moves_table = B.MOVES
    count = B.count_combos

    beam: List[_Node] = [(board, pos, -1, (pos, ())) for pos in range(B.SIZE)]
    best_combos = 0
    best_link: tuple = (0, ())
    depth = 0

    while depth < max_moves and best_combos < upper:
        depth += 1
        seen = set()
        scored: List[Tuple[int, _Node]] = []
        for b, pos, prev, link in beam:
            for d, npos in moves_table[pos]:
                if prev + d == 3:  # 直前と逆方向 (LEFT<->RIGHT, UP<->DOWN) には戻らない
                    continue
                nb = list(b)
                nb[pos], nb[npos] = nb[npos], nb[pos]
                nb = tuple(nb)
                key = (nb, npos)
                if key in seen:
                    continue
                seen.add(key)
                scored.append((count(nb), (nb, npos, d, (npos, link))))

        if not scored:
            break
        scored.sort(key=lambda item: item[0], reverse=True)  # 安定ソート: 同点は生成順
        beam = [node for _, node in scored[:beam_width]]
        top_score = scored[0][0]
        if top_score > best_combos:
            best_combos = top_score
            best_link = scored[0][1][3]

        yield Progress(
            depth=depth,
            max_moves=max_moves,
            best_combos=best_combos,
            best_moves=len(_unwind(best_link)) - 1,
            elapsed=time.perf_counter() - started,
        )

    yield SolveResult(
        board=board,
        route=_unwind(best_link),
        combos=best_combos,
        max_possible=upper,
        elapsed=time.perf_counter() - started,
        beam_width=beam_width,
        max_moves=max_moves,
        searched_depth=depth,
    )


def solve(
    board: Sequence[int],
    max_moves: int = DEFAULT_MAX_MOVES,
    beam_width: int = DEFAULT_BEAM_WIDTH,
    on_progress: Optional[Callable[[Progress], None]] = None,
) -> SolveResult:
    """ビームサーチを最後まで実行して結果を返す。"""
    result = None
    for event in solve_iter(board, max_moves=max_moves, beam_width=beam_width):
        if isinstance(event, Progress):
            if on_progress:
                on_progress(event)
        else:
            result = event
    assert result is not None
    return result
