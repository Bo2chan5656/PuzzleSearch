"""コマンドラインから解析する: python -m puzzlesearch <スクリーンショット>"""

from __future__ import annotations

import argparse
import sys

from . import board as B
from .recognizer import load_image, recognize, save_debug_images
from .solver import DEFAULT_BEAM_WIDTH, DEFAULT_MAX_MOVES, solve


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m puzzlesearch",
        description="パズドラのスクリーンショットから盤面を認識し、最大コンボのルートを探索します。",
    )
    parser.add_argument("image", help="盤面のスクリーンショット (PNG / JPEG)")
    parser.add_argument("--beam-width", type=int, default=DEFAULT_BEAM_WIDTH,
                        help=f"ビーム幅 (既定: {DEFAULT_BEAM_WIDTH})")
    parser.add_argument("--max-moves", type=int, default=DEFAULT_MAX_MOVES,
                        help=f"最大手数 (既定: {DEFAULT_MAX_MOVES})")
    parser.add_argument("--debug-dir", help="切り出した盤面と各マスの画像を保存するフォルダ")
    args = parser.parse_args(argv)

    try:
        image = load_image(args.image)
    except (OSError, ValueError) as exc:
        print(f"エラー: {args.image}: {exc}", file=sys.stderr)
        return 1

    recognition = recognize(image)
    if args.debug_dir:
        save_debug_images(image, recognition.rect, args.debug_dir)

    print("対応する数値の配列 (field):")
    for row in B.to_rows(recognition.board):
        print(row)
    low = recognition.low_confidence_cells
    if low:
        cells = ", ".join(f"(x,y)=({c},{r})" for r, c in map(B.position, low))
        print(f"※ 認識の確信度が低いマス: {cells}")

    print("-----ルート解析-----")
    result = solve(recognition.board, max_moves=args.max_moves, beam_width=args.beam_width)
    row, col = result.start
    print(f"(x,y)=({col},{row})")
    for direction in result.directions:
        print(direction)
    print(f"{result.combos}コンボ (理論上の最大 {result.max_possible}コンボ, {result.moves}手, {result.elapsed:.2f}秒)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
