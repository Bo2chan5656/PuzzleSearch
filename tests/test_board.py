from puzzlesearch import board as B

R, G, U, Y, P, H = B.RED, B.GREEN, B.BLUE, B.YELLOW, B.PURPLE, B.HEART

# 揃っている箇所が 1 つもない基本の盤面
NO_MATCH = B.from_rows([
    [R, G, U, Y, P, H],
    [G, U, Y, P, H, R],
    [U, Y, P, H, R, G],
    [Y, P, H, R, G, U],
    [P, H, R, G, U, Y],
])


def with_cells(base, cells):
    b = list(base)
    for (r, c), v in cells.items():
        b[B.index(r, c)] = v
    return tuple(b)


def test_no_combo():
    assert B.find_combos(NO_MATCH) == []
    assert B.count_combos(NO_MATCH) == 0


def test_horizontal_and_vertical_lines():
    b = with_cells(NO_MATCH, {(0, 0): R, (0, 1): R, (0, 2): R})
    combos = B.find_combos(b)
    assert [(c.color, c.cells) for c in combos] == [(R, (0, 1, 2))]

    b = with_cells(NO_MATCH, {(1, 5): Y, (2, 5): Y, (3, 5): Y, (4, 5): Y})
    combos = B.find_combos(b)
    assert [(c.color, c.cells) for c in combos] == [(Y, (11, 17, 23, 29))]


def test_l_shape_is_one_combo():
    # 横 3 + 縦 3 が角でつながった L 字 (5 個) は 1 コンボ
    b = with_cells(NO_MATCH, {(2, 0): U, (2, 1): U, (2, 2): U, (3, 0): U, (4, 0): U})
    combos = B.find_combos(b)
    assert len(combos) == 1
    assert combos[0].color == U
    assert len(combos[0].cells) == 5


def test_adjacent_parallel_lines_of_same_color_merge():
    b = with_cells(NO_MATCH, {(0, 0): R, (0, 1): R, (0, 2): R, (1, 0): R, (1, 1): R, (1, 2): R})
    assert len(B.find_combos(b)) == 1


def test_separate_lines_of_same_color_are_two_combos():
    b = with_cells(NO_MATCH, {(0, 0): R, (0, 1): R, (0, 2): R, (2, 3): R, (2, 4): R, (2, 5): R})
    assert len(B.find_combos(b)) == 2


def test_gravity_fills_top_with_empty():
    b = with_cells(NO_MATCH, {(4, 0): G, (4, 1): G, (4, 2): G})
    after = B.apply_gravity(b, [B.index(4, 0), B.index(4, 1), B.index(4, 2)])
    for c in range(3):
        assert after[B.index(0, c)] == B.EMPTY
        # 1 段ずつ下にずれる
        for r in range(1, B.ROWS):
            assert after[B.index(r, c)] == b[B.index(r - 1, c)]
    for c in range(3, B.COLS):
        for r in range(B.ROWS):
            assert after[B.index(r, c)] == b[B.index(r, c)]


def test_cascade_counts_otoshi_but_not_skyfall():
    # 下段の赤 3 つが消えると、上に載っていた青が 1 段落ちて横に揃う (落とし)
    rows = [
        [G, Y, P, H, G, Y],
        [Y, P, H, G, Y, P],
        [H, G, Y, P, H, G],
        [P, H, U, Y, P, H],
        [R, R, R, U, U, G],
    ]
    b = B.from_rows(rows)
    total, steps = B.resolve(b)
    assert total == 2
    assert [len(s.combos) for s in steps] == [1, 1]
    assert steps[0].combos[0].color == R
    assert steps[1].combos[0].color == U
    assert steps[1].combos[0].cells == (B.index(4, 2), B.index(4, 3), B.index(4, 4))
    # 補充されるはずのマスは EMPTY のまま残り、揃わない (落ちコンは数えない)
    final = steps[-1].after
    assert final.count(B.EMPTY) == 6
    assert B.find_combos(final) == []
    assert B.count_combos(b) == 2


def test_apply_route_and_directions():
    route = [B.index(0, 0), B.index(0, 1), B.index(1, 1), B.index(1, 0)]
    moved = B.apply_route(NO_MATCH, route)
    # 持っていたドロップ (左上の赤) が最後の位置にある
    assert moved[B.index(1, 0)] == NO_MATCH[B.index(0, 0)]
    assert B.route_directions(route) == ["RIGHT", "DOWN", "LEFT"]


def test_max_possible_combos():
    assert B.max_possible_combos(NO_MATCH) == 6  # 各色 5 個 → 1 コンボずつ


def test_validate_rejects_bad_boards():
    import pytest

    with pytest.raises(ValueError):
        B.validate([1] * 29)
    with pytest.raises(ValueError):
        B.validate([7] + [1] * 29)
