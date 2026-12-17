"""スクリーンショットから盤面 (5x6 のドロップの色) を認識する。

元の パズドラ解析ツール.py と同じく、各マスの色ヒストグラムを基準画像
(assets/reference/*.png) と比較し、相関が最も高い色を選ぶ。

元のプログラムからの変更点:
  * 盤面の位置を画面下端と左右の端から自動検出する (失敗したら元と同じ比率 0.58〜0.96 で切り出す)
  * 各マスの外周 3% を除いて背景の影響を減らす
  * 1 位と 2 位の類似度の差を「確信度」として返す (Web 画面で要確認マスを示すため)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np

from . import board as B

REFERENCE_DIR = Path(__file__).resolve().parent / "assets" / "reference"

# 自動検出に失敗したときの切り出し範囲 (元のプログラムと同じ比率)
FALLBACK_TOP_RATIO = 0.58
FALLBACK_BOTTOM_RATIO = 0.96

CELL_INSET = 0.03  # マスの外周を除く割合
LOW_CONFIDENCE = 0.05  # 1 位と 2 位の差がこれ未満なら要確認

_BRIGHT_LEVEL = 30  # これより明るい画素を「盤面の一部」とみなす
_FILLED_RATIO = 0.9  # 行/列の 9 割以上が明るければ盤面の行/列とみなす


@dataclass(frozen=True)
class BoardRect:
    """画像内の盤面の位置 (ピクセル)。right / bottom は含まない。"""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def clamp(self, width: int, height: int) -> "BoardRect":
        left = min(max(0, self.left), width - 1)
        top = min(max(0, self.top), height - 1)
        right = min(max(left + 1, self.right), width)
        bottom = min(max(top + 1, self.bottom), height)
        return BoardRect(left, top, right, bottom)

    def cell(self, row: int, col: int) -> Tuple[int, int, int, int]:
        """(x0, y0, x1, y1) を返す。"""
        cw = self.width / B.COLS
        ch = self.height / B.ROWS
        return (
            int(round(self.left + col * cw)),
            int(round(self.top + row * ch)),
            int(round(self.left + (col + 1) * cw)),
            int(round(self.top + (row + 1) * ch)),
        )


@dataclass
class Recognition:
    board: B.Board
    confidence: List[float]  # 各マスの (1 位の類似度 - 2 位の類似度)
    similarity: List[List[float]]  # 各マスの色ごとの類似度 (COLOR_IDS の順)
    rect: BoardRect
    image_size: Tuple[int, int]  # (width, height)
    auto_detected: bool

    @property
    def low_confidence_cells(self) -> List[int]:
        return [i for i, c in enumerate(self.confidence) if c < LOW_CONFIDENCE]

    def to_dict(self) -> dict:
        return {
            "board": list(self.board),
            "confidence": [round(c, 4) for c in self.confidence],
            "low_confidence": self.low_confidence_cells,
            "rect": asdict(self.rect),
            "image_size": {"width": self.image_size[0], "height": self.image_size[1]},
            "auto_detected": self.auto_detected,
        }


def _histogram(image: np.ndarray) -> np.ndarray:
    hist = cv2.calcHist([image], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
    cv2.normalize(hist, hist)
    return hist.flatten()


@lru_cache(maxsize=1)
def _reference_histograms() -> Tuple[np.ndarray, ...]:
    hists = []
    for color in B.COLOR_IDS:
        path = REFERENCE_DIR / f"{B.COLOR_KEYS[color]}.png"
        image = load_image(path)
        hists.append(_histogram(image))
    return tuple(hists)


def load_image(source: Union[str, Path, bytes, bytearray]) -> np.ndarray:
    """ファイルパスまたはバイト列から BGR 画像を読み込む。

    cv2.imread は日本語を含むパスを読めないことがあるため、常に imdecode を使う。
    """
    if isinstance(source, (bytes, bytearray)):
        data = np.frombuffer(source, dtype=np.uint8)
    else:
        data = np.fromfile(str(source), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("画像を読み込めませんでした (PNG または JPEG を使用してください)")
    return image


def detect_board_rect(image: np.ndarray) -> Optional[BoardRect]:
    """盤面の位置を推定する。

    盤面は画面の下部にあり、横 6 マス x 縦 5 マスの正方形マスでできている。
    そこで、下から見て最初に「横幅のほとんどが明るい行」を盤面の下端とし、
    その帯の中で明るい列の範囲を左右の端として、マスの大きさから上端を求める。
    """
    height, width = image.shape[:2]
    bright = image.max(axis=2) > _BRIGHT_LEVEL

    # 左右に黒帯がある画面 (タブレットなど) もあるので、まず画面下半分で中身のある横範囲を求める
    content_cols = np.flatnonzero(bright[height // 2:].mean(axis=0) > 0.3)
    if content_cols.size == 0:
        return None
    x0, x1 = int(content_cols[0]), int(content_cols[-1]) + 1
    content_width = x1 - x0
    row_filled = bright[:, x0:x1].mean(axis=1) >= _FILLED_RATIO

    y = height - 1
    while y > height // 2 and not row_filled[y]:
        y -= 1
    if y <= height // 2:
        return None
    bottom = y + 1

    band_top = max(0, int(bottom - content_width * B.ROWS / B.COLS))
    cols = np.flatnonzero(bright[band_top:bottom].mean(axis=0) >= _FILLED_RATIO)
    if cols.size == 0:
        return None
    left, right = int(cols[0]), int(cols[-1]) + 1
    if right - left < content_width * 0.7:
        return None

    cell = (right - left) / B.COLS
    top = int(round(bottom - cell * B.ROWS))
    if top < height * 0.25:
        return None
    return BoardRect(left, top, right, bottom)


def fallback_rect(image: np.ndarray) -> BoardRect:
    height, width = image.shape[:2]
    return BoardRect(0, int(height * FALLBACK_TOP_RATIO), width, int(height * FALLBACK_BOTTOM_RATIO))


def cell_images(image: np.ndarray, rect: BoardRect) -> List[np.ndarray]:
    """盤面を 6x5 に分割した各マスの画像 (外周を少し除いたもの)。"""
    cells = []
    for r in range(B.ROWS):
        for c in range(B.COLS):
            x0, y0, x1, y1 = rect.cell(r, c)
            mx = int((x1 - x0) * CELL_INSET)
            my = int((y1 - y0) * CELL_INSET)
            part = image[y0 + my:y1 - my, x0 + mx:x1 - mx]
            if part.size == 0:
                part = image[y0:max(y1, y0 + 1), x0:max(x1, x0 + 1)]
            cells.append(part)
    return cells


def recognize(
    image: np.ndarray,
    rect: Optional[Union[BoardRect, Sequence[int]]] = None,
) -> Recognition:
    """画像から盤面を認識する。rect を省略すると盤面の位置を自動検出する。"""
    height, width = image.shape[:2]
    auto = False
    if rect is None:
        rect = detect_board_rect(image)
        auto = rect is not None
        if rect is None:
            rect = fallback_rect(image)
    elif not isinstance(rect, BoardRect):
        rect = BoardRect(*(int(v) for v in rect))
    rect = rect.clamp(width, height)

    refs = _reference_histograms()
    board = []
    confidence = []
    similarity = []
    for part in cell_images(image, rect):
        hist = _histogram(part)
        scores = [float(cv2.compareHist(ref, hist, cv2.HISTCMP_CORREL)) for ref in refs]
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        board.append(B.COLOR_IDS[order[0]])
        confidence.append(scores[order[0]] - scores[order[1]])
        similarity.append([round(s, 4) for s in scores])

    return Recognition(
        board=tuple(board),
        confidence=confidence,
        similarity=similarity,
        rect=rect,
        image_size=(width, height),
        auto_detected=auto,
    )


def save_debug_images(image: np.ndarray, rect: BoardRect, out_dir: Union[str, Path]) -> None:
    """切り出した盤面と各マスの画像を保存する (元のプログラムの IMG_trimmed*.PNG 相当)。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    def write(path: Path, img: np.ndarray) -> None:
        ok, buf = cv2.imencode(".png", img)
        if ok:
            buf.tofile(str(path))

    write(out / "board.png", image[rect.top:rect.bottom, rect.left:rect.right])
    for i, part in enumerate(cell_images(image, rect)):
        r, c = B.position(i)
        write(out / f"cell_{r}_{c}.png", part)
