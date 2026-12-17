import pytest

from puzzlesearch import board as B
from puzzlesearch.solver import Progress, SolveResult, solve, solve_iter

# レポートに載っている IMG_0028.PNG の盤面
REPORT_BOARD = B.from_rows([
    [4, 5, 4, 6, 2, 1],
    [1, 2, 3, 5, 4, 2],
    [1, 5, 5, 3, 2, 1],
    [3, 6, 1, 2, 3, 6],
    [2, 3, 1, 6, 3, 2],
])


def assert_valid_route(result: SolveResult):
    route = result.route
    assert len(route) - 1 <= result.max_moves
    for prev, cur in zip(route, route[1:]):
        assert cur in B.NEIGHBORS[prev]
    # 直前のマスにすぐ戻る動きはしない
    for a, _, c in zip(route, route[1:], route[2:]):
        assert a != c


def test_report_board():
    result = solve(REPORT_BOARD, max_moves=20, beam_width=1000)
    assert_valid_route(result)
    assert result.combos == 7
    assert result.max_possible == 9
    # 盤面を実際に動かして数え直しても同じコンボ数になる
    total, _ = B.resolve(B.apply_route(REPORT_BOARD, result.route))
    assert total == result.combos
    # レポートの解析結果と同じ開始位置 (x,y)=(4,1)
    assert result.start == (1, 4)


def test_progress_events_then_result():
    events = list(solve_iter(REPORT_BOARD, max_moves=5, beam_width=100))
    assert all(isinstance(e, Progress) for e in events[:-1])
    assert isinstance(events[-1], SolveResult)
    assert [e.depth for e in events[:-1]] == list(range(1, 6))
    best = [e.best_combos for e in events[:-1]]
    assert best == sorted(best)  # 最大コンボ数は減らない


def test_runs_to_max_moves_when_upper_bound_not_reached():
    result = solve(REPORT_BOARD, max_moves=8, beam_width=100)
    assert result.combos < result.max_possible
    assert result.searched_depth == 8


def test_stops_early_when_upper_bound_reached(monkeypatch):
    # 理論上の最大が 1 コンボなら、1 コンボ見つけた時点で打ち切る
    monkeypatch.setattr(B, "max_possible_combos", lambda board: 1)
    result = solve(REPORT_BOARD, max_moves=30, beam_width=200)
    assert result.combos >= 1
    assert result.searched_depth < 30
    assert_valid_route(result)


def test_invalid_parameters():
    with pytest.raises(ValueError):
        solve(REPORT_BOARD, max_moves=0)
    with pytest.raises(ValueError):
        solve(REPORT_BOARD, beam_width=0)
