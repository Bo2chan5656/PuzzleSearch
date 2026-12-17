import json
from pathlib import Path

import pytest

from webapp import create_app

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "screenshots" / "IMG_0028.PNG"
BOARD = [4, 5, 4, 6, 2, 1, 1, 2, 3, 5, 4, 2, 1, 5, 5, 3, 2, 1, 3, 6, 1, 2, 3, 6, 2, 3, 1, 6, 3, 2]


@pytest.fixture()
def client():
    app = create_app()
    app.testing = True
    return app.test_client()


def read_events(response):
    return [json.loads(line) for line in response.get_data(as_text=True).splitlines() if line.strip()]


def test_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "PuzzleSearch" in res.get_data(as_text=True)


def test_recognize(client):
    with SAMPLE.open("rb") as f:
        res = client.post("/api/recognize", data={"image": (f, "IMG_0028.PNG")}, content_type="multipart/form-data")
    assert res.status_code == 200
    data = res.get_json()
    assert data["board"] == BOARD
    assert data["auto_detected"] is True
    assert set(data["rect"]) == {"left", "top", "right", "bottom"}


def test_recognize_errors(client):
    assert client.post("/api/recognize").status_code == 400
    res = client.post("/api/recognize", data={"image": (__import__("io").BytesIO(b"xx"), "a.png")},
                      content_type="multipart/form-data")
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_solve_stream(client):
    res = client.post("/api/solve", json={"board": BOARD, "beam_width": 300, "max_moves": 10})
    assert res.status_code == 200
    events = read_events(res)
    assert events[-1]["type"] == "result"
    assert all(e["type"] == "progress" for e in events[:-1])
    result = events[-1]
    assert len(result["route"]) == result["moves"] + 1
    assert len(result["directions"]) == result["moves"]
    assert sum(len(stage["combos"]) for stage in result["cascade"]) == result["combos"]


@pytest.mark.parametrize("payload", [
    {"board": [1] * 29},
    {"board": BOARD, "beam_width": 0},
    {"board": BOARD, "max_moves": 999},
    {"board": BOARD, "max_moves": "abc"},
])
def test_solve_validation(client, payload):
    res = client.post("/api/solve", json=payload)
    assert res.status_code == 400
    assert "error" in res.get_json()
