from pathlib import Path

import pytest

from puzzlesearch import board as B
from puzzlesearch.recognizer import detect_board_rect, load_image, recognize

SAMPLES = Path(__file__).resolve().parent.parent / "samples" / "screenshots"

# 目視で確認した正解の盤面 (1:赤 2:緑 3:青 4:黄 5:紫 6:ピンク)
EXPECTED = {
    "IMG_0028.PNG": [[4, 5, 4, 6, 2, 1], [1, 2, 3, 5, 4, 2], [1, 5, 5, 3, 2, 1], [3, 6, 1, 2, 3, 6], [2, 3, 1, 6, 3, 2]],
    "IMG_0024.PNG": [[6, 1, 4, 3, 1, 1], [4, 5, 3, 2, 6, 2], [6, 5, 2, 3, 4, 5], [6, 2, 1, 5, 1, 1], [1, 4, 2, 6, 2, 5]],
    "IMG_0019.PNG": [[6, 6, 3, 3, 1, 4], [4, 5, 2, 1, 2, 2], [4, 5, 4, 6, 3, 1], [6, 4, 4, 6, 5, 5], [3, 1, 3, 5, 5, 2]],
}
# 赤丸の書き込みがある画像でも同じ盤面として認識できること
EXPECTED["IMG_0019_result.PNG"] = EXPECTED["IMG_0019.PNG"]


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_recognize_samples(name):
    image = load_image(SAMPLES / name)
    result = recognize(image)
    assert result.auto_detected
    assert B.to_rows(result.board) == EXPECTED[name]


def test_detect_board_rect_on_iphone_screenshot():
    rect = detect_board_rect(load_image(SAMPLES / "IMG_0028.PNG"))
    assert rect is not None
    # 盤面は 1125x2436 の画像の下部 (目視で y=約1410〜2337)
    assert abs(rect.top - 1410) < 15
    assert abs(rect.bottom - 2337) < 10
    assert abs(rect.width / rect.height - 6 / 5) < 0.02


def test_manual_rect_is_used():
    image = load_image(SAMPLES / "IMG_0028.PNG")
    auto = recognize(image)
    manual = recognize(image, (auto.rect.left, auto.rect.top, auto.rect.right, auto.rect.bottom))
    assert not manual.auto_detected
    assert manual.board == auto.board


def test_load_image_rejects_non_image():
    with pytest.raises(ValueError):
        load_image(b"not an image")


def _variants(image):
    import cv2

    return {
        "盤面が画面下端まである (16:9 端末風)": image[300:2338],
        "左右に黒帯がある (タブレット風)": cv2.copyMakeBorder(image, 0, 0, 200, 200, cv2.BORDER_CONSTANT, value=(0, 0, 0)),
        "解像度が低い": cv2.resize(image, (750, 1624), interpolation=cv2.INTER_AREA),
        "JPEG で保存された": cv2.imdecode(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])[1], cv2.IMREAD_COLOR),
    }


@pytest.mark.parametrize("variant", ["盤面が画面下端まである (16:9 端末風)", "左右に黒帯がある (タブレット風)", "解像度が低い", "JPEG で保存された"])
def test_recognize_other_layouts(variant):
    image = _variants(load_image(SAMPLES / "IMG_0028.PNG"))[variant]
    result = recognize(image)
    assert result.auto_detected
    assert B.to_rows(result.board) == EXPECTED["IMG_0028.PNG"]
