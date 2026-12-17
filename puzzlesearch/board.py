"""盤面の定義と、コンボ判定・落下処理。

盤面は長さ 30 (= 5 行 x 6 列) の配列で、インデックスは ``row * COLS + col``。
値はドロップの色 (1〜6) で、``EMPTY`` (0) は消えた後の空きマスを表す。

コンボの数え方 (元の パズドラ解析ツール.py と同じ方針):
  * 縦または横に同じ色が 3 個以上並んだドロップが消える。
  * 消えた後に上のドロップが落ちて新たに揃う「落とし」は数える。
  * 上から補充されるドロップはランダムで予測できないため、「落ちコン」は数えない。
    (補充マスは EMPTY のままにして、二度と揃わないようにする)

元のプログラムからの変更点:
  * 同じ色で隣接している消去ドロップは 1 コンボとして数える
    (L 字・T 字・十字や、平行に並んだ同色の列が 1 コンボになる。実際のゲームと同じ)。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

ROWS = 5
COLS = 6
SIZE = ROWS * COLS
EMPTY = 0

# 色番号は元のプログラムと同じ割り当て
RED, GREEN, BLUE, YELLOW, PURPLE, HEART = 1, 2, 3, 4, 5, 6
COLOR_IDS = (RED, GREEN, BLUE, YELLOW, PURPLE, HEART)
COLOR_NAMES = {
    RED: "赤",
    GREEN: "緑",
    BLUE: "青",
    YELLOW: "黄",
    PURPLE: "紫",
    HEART: "ピンク",
}
COLOR_KEYS = {
    RED: "red",
    GREEN: "green",
    BLUE: "blue",
    YELLOW: "yellow",
    PURPLE: "purple",
    HEART: "heart",
}

# 移動方向。元のプログラムの dx/dy と同じ並び (逆方向どうしの番号の和が 3 になる)
LEFT, UP, DOWN, RIGHT = 0, 1, 2, 3
DIRECTION_NAMES = ("LEFT", "UP", "DOWN", "RIGHT")
_DELTAS = ((0, -1), (-1, 0), (1, 0), (0, 1))  # (d_row, d_col)

Board = Tuple[int, ...]


def index(row: int, col: int) -> int:
    return row * COLS + col


def position(idx: int) -> Tuple[int, int]:
    return divmod(idx, COLS)


def _build_tables():
    triples = []
    for r in range(ROWS):
        for c in range(COLS - 2):
            i = index(r, c)
            triples.append((i, i + 1, i + 2))
    for c in range(COLS):
        for r in range(ROWS - 2):
            i = index(r, c)
            triples.append((i, i + COLS, i + 2 * COLS))

    moves = []
    neighbors = []
    for idx in range(SIZE):
        r, c = position(idx)
        cell_moves = []
        for d, (dr, dc) in enumerate(_DELTAS):
            nr, nc = r + dr, c + dc
            if 0 <= nr < ROWS and 0 <= nc < COLS:
                cell_moves.append((d, index(nr, nc)))
        moves.append(tuple(cell_moves))
        neighbors.append(tuple(n for _, n in cell_moves))
    return tuple(triples), tuple(moves), tuple(neighbors)


# TRIPLES: 縦横に連続する 3 マスの全組 / MOVES[i]: (方向, 移動先) / NEIGHBORS[i]: 隣接マス
TRIPLES, MOVES, NEIGHBORS = _build_tables()


@dataclass(frozen=True)
class Combo:
    color: int
    cells: Tuple[int, ...]


@dataclass(frozen=True)
class CascadeStep:
    """1 回の消去 (同時に消える複数コンボ) と、その後の落下。"""

    board: Board  # 消去前の盤面
    combos: Tuple[Combo, ...]
    after: Board  # 消去・落下後の盤面 (補充マスは EMPTY)


def validate(board: Sequence[int]) -> Board:
    """30 マス・各値 1〜6 の盤面かを確認してタプルで返す。"""
    values = tuple(int(v) for v in board)
    if len(values) != SIZE:
        raise ValueError(f"盤面は {SIZE} マス必要です (受け取ったのは {len(values)} マス)")
    for v in values:
        if v not in COLOR_NAMES:
            raise ValueError(f"盤面の値は 1〜6 である必要があります: {v}")
    return values


def from_rows(rows: Iterable[Iterable[int]]) -> Board:
    return tuple(v for row in rows for v in row)


def to_rows(board: Sequence[int]) -> List[List[int]]:
    return [list(board[r * COLS:(r + 1) * COLS]) for r in range(ROWS)]


def _matched_cells(b: Sequence[int]) -> List[int]:
    """3 個以上並んでいるマスのインデックス (重複なし・昇順)。"""
    matched = None
    for a, m, z in TRIPLES:
        v = b[a]
        if v and v == b[m] and v == b[z]:
            if matched is None:
                matched = [False] * SIZE
            matched[a] = matched[m] = matched[z] = True
    if matched is None:
        return []
    return [i for i in range(SIZE) if matched[i]]


def find_combos(b: Sequence[int]) -> List[Combo]:
    """現在の盤面で消えるコンボを返す。同色で隣接する消去マスは 1 コンボにまとめる。"""
    cells = _matched_cells(b)
    if not cells:
        return []
    remaining = set(cells)
    combos = []
    for start in cells:
        if start not in remaining:
            continue
        color = b[start]
        remaining.discard(start)
        group = [start]
        stack = [start]
        while stack:
            cur = stack.pop()
            for n in NEIGHBORS[cur]:
                if n in remaining and b[n] == color:
                    remaining.discard(n)
                    group.append(n)
                    stack.append(n)
        combos.append(Combo(color, tuple(sorted(group))))
    return combos


def apply_gravity(b: Sequence[int], cleared: Iterable[int]) -> Board:
    """消去マスを取り除いてドロップを落とし、上の空きを EMPTY で埋める。"""
    cleared = set(cleared)
    out = [EMPTY] * SIZE
    for c in range(COLS):
        write = index(ROWS - 1, c)
        for r in range(ROWS - 1, -1, -1):
            i = index(r, c)
            if i not in cleared:
                out[write] = b[i]
                write -= COLS
    return tuple(out)


def resolve(board: Sequence[int]) -> Tuple[int, List[CascadeStep]]:
    """消去と落下を連鎖が止まるまで繰り返し、(合計コンボ数, 各段階) を返す。"""
    current = tuple(board)
    steps = []
    total = 0
    while True:
        combos = find_combos(current)
        if not combos:
            return total, steps
        total += len(combos)
        cleared = [i for combo in combos for i in combo.cells]
        after = apply_gravity(current, cleared)
        steps.append(CascadeStep(current, tuple(combos), after))
        current = after


def count_combos(board: Sequence[int]) -> int:
    """resolve() の合計コンボ数だけを返す (探索中に何万回も呼ぶ)。"""
    if not _matched_cells(board):
        return 0
    return resolve(board)[0]


def max_possible_combos(board: Sequence[int]) -> int:
    """落ちコンなしで理論上可能な最大コンボ数 (各色の個数 // 3 の合計)。"""
    counts = [0] * 7
    for v in board:
        counts[v] += 1
    return sum(counts[c] // 3 for c in COLOR_IDS)


def apply_route(board: Sequence[int], route: Sequence[int]) -> Board:
    """ルート (マスのインデックス列) の通りにドロップを動かした盤面を返す。"""
    b = list(board)
    for prev, cur in zip(route, route[1:]):
        if cur not in NEIGHBORS[prev]:
            raise ValueError(f"隣接していないマスへの移動です: {prev} -> {cur}")
        b[prev], b[cur] = b[cur], b[prev]
    return tuple(b)


def route_directions(route: Sequence[int]) -> List[str]:
    """ルートを UP/DOWN/LEFT/RIGHT の列に変換する。"""
    names = []
    for prev, cur in zip(route, route[1:]):
        for d, n in MOVES[prev]:
            if n == cur:
                names.append(DIRECTION_NAMES[d])
                break
        else:
            raise ValueError(f"隣接していないマスへの移動です: {prev} -> {cur}")
    return names


def format_board(board: Sequence[int]) -> str:
    return "\n".join(" ".join(str(v) for v in row) for row in to_rows(board))
