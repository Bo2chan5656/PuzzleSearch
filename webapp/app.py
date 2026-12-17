"""ローカル Web アプリ: スクリーンショットをドロップすると盤面を認識し、ルートを探索して可視化する。

API
  POST /api/recognize  multipart: image (必須), left/top/right/bottom (任意: 盤面の位置を手動指定)
                       -> 認識した盤面 (JSON)
  POST /api/solve      JSON: {"board": [30 個の 1〜6], "beam_width": int, "max_moves": int}
                       -> NDJSON (1 行 1 イベント): {"type":"progress",...} が手数ごとに流れ、
                          最後に {"type":"result",...} (失敗時は {"type":"error",...})
"""

from __future__ import annotations

import json
from typing import Any, Dict

from flask import Flask, Response, jsonify, render_template, request, stream_with_context

from puzzlesearch import board as B
from puzzlesearch.recognizer import BoardRect, load_image, recognize
from puzzlesearch.solver import DEFAULT_BEAM_WIDTH, DEFAULT_MAX_MOVES, Progress, SolveResult, solve_iter

BEAM_WIDTH_RANGE = (10, 20000)
MAX_MOVES_RANGE = (1, 60)
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.json.ensure_ascii = False

    colors = [
        {"id": c, "key": B.COLOR_KEYS[c], "name": B.COLOR_NAMES[c]} for c in B.COLOR_IDS
    ]

    @app.get("/")
    def index():
        config = {
            "rows": B.ROWS,
            "cols": B.COLS,
            "colors": colors,
            "defaults": {"beam_width": DEFAULT_BEAM_WIDTH, "max_moves": DEFAULT_MAX_MOVES},
            "limits": {"beam_width": BEAM_WIDTH_RANGE, "max_moves": MAX_MOVES_RANGE},
        }
        return render_template("index.html", config=config)

    @app.post("/api/recognize")
    def api_recognize():
        upload = request.files.get("image")
        if upload is None:
            return _error("画像ファイルが送られていません", 400)
        try:
            image = load_image(upload.read())
        except ValueError as exc:
            return _error(str(exc), 400)

        rect = None
        if all(k in request.form for k in ("left", "top", "right", "bottom")):
            try:
                rect = BoardRect(*(int(float(request.form[k])) for k in ("left", "top", "right", "bottom")))
            except ValueError:
                return _error("盤面の位置の指定が不正です", 400)
            if rect.width < B.COLS or rect.height < B.ROWS:
                return _error("盤面の範囲が小さすぎます", 400)

        return jsonify(recognize(image, rect).to_dict())

    @app.post("/api/solve")
    def api_solve():
        payload = request.get_json(silent=True) or {}
        try:
            board = B.validate(payload.get("board") or [])
            beam_width = _bounded_int(payload.get("beam_width", DEFAULT_BEAM_WIDTH), BEAM_WIDTH_RANGE, "ビーム幅")
            max_moves = _bounded_int(payload.get("max_moves", DEFAULT_MAX_MOVES), MAX_MOVES_RANGE, "最大手数")
        except (TypeError, ValueError) as exc:
            return _error(str(exc), 400)

        def events():
            try:
                for event in solve_iter(board, max_moves=max_moves, beam_width=beam_width):
                    if isinstance(event, Progress):
                        yield _line({
                            "type": "progress",
                            "depth": event.depth,
                            "max_moves": event.max_moves,
                            "best_combos": event.best_combos,
                            "best_moves": event.best_moves,
                            "elapsed": round(event.elapsed, 3),
                        })
                    else:
                        yield _line({"type": "result", **_result_dict(event)})
            except Exception as exc:  # ストリーム開始後はステータスコードを変えられないのでイベントで通知
                app.logger.exception("solve failed")
                yield _line({"type": "error", "error": f"探索中にエラーが発生しました: {exc}"})

        return Response(
            stream_with_context(events()),
            mimetype="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.errorhandler(413)
    def too_large(_):
        return _error(f"画像が大きすぎます (上限 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB)", 413)

    return app


def _bounded_int(value: Any, bounds, label: str) -> int:
    lo, hi = bounds
    number = int(value)
    if not lo <= number <= hi:
        raise ValueError(f"{label}は {lo}〜{hi} の範囲で指定してください")
    return number


def _error(message: str, status: int):
    return jsonify({"error": message}), status


def _line(obj: Dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False) + "\n"


def _result_dict(result: SolveResult) -> Dict[str, Any]:
    return {
        "board": list(result.board),
        "route": result.route,
        "directions": result.directions,
        "start": {"row": result.start[0], "col": result.start[1]},
        "moves": result.moves,
        "combos": result.combos,
        "max_possible": result.max_possible,
        "elapsed": round(result.elapsed, 3),
        "beam_width": result.beam_width,
        "max_moves": result.max_moves,
        "searched_depth": result.searched_depth,
        "moved_board": list(result.moved_board),
        "cascade": [
            {
                "board": list(step.board),
                "combos": [{"color": c.color, "cells": list(c.cells)} for c in step.combos],
                "after": list(step.after),
            }
            for step in result.cascade
        ],
    }
