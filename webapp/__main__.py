"""Web アプリを起動する: python -m webapp"""

from __future__ import annotations

import argparse
import threading
import webbrowser

from .app import create_app


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m webapp", description="PuzzleSearch のローカル Web アプリを起動します。")
    parser.add_argument("--host", default="127.0.0.1", help="待ち受けるアドレス (既定: 127.0.0.1)")
    # macOS は 5000 番を AirPlay レシーバーが使っていることが多いので 8000 番を既定にする
    parser.add_argument("--port", type=int, default=8000, help="ポート番号 (既定: 8000)")
    parser.add_argument("--open", action="store_true", help="起動後にブラウザを開く")
    parser.add_argument("--debug", action="store_true", help="Flask のデバッグモード (コード変更で自動再起動)")
    args = parser.parse_args(argv)

    url = f"http://{args.host}:{args.port}/"
    print(f"PuzzleSearch: {url} をブラウザで開いてください (終了は Ctrl+C)")
    if args.open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    create_app().run(host=args.host, port=args.port, debug=args.debug, threaded=True)


if __name__ == "__main__":
    main()
