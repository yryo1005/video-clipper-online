"""YouTubeクリッパーを起動する（Windows / Mac 共通）。追加のインストールは不要。"""
import functools
import http.server
import socket
import webbrowser
from pathlib import Path

PORT = 8321  # 変えると、保存済みのクリップが見えなくなる
URL = f"http://localhost:{PORT}/clipper.html"
PUBLIC = Path(__file__).resolve().parent / "public"  # 公開するファイルだけを配信する


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        """URLをファイルの場所に直す。引数: str（URLのパス）、戻り値: str。以前からのURLでも同じ画面を開く。"""
        if path.split("?")[0] == "/clipper.html":
            path = "/index.html"
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # 差し替えた画面をすぐ反映する
        super().end_headers()

    def log_message(self, *args):
        pass


def already_running() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def main() -> None:
    if already_running():
        print("すでに起動しているので、ブラウザだけ開きます:", URL)
        webbrowser.open(URL)
        return
    handler = functools.partial(Handler, directory=str(PUBLIC))
    with http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler) as server:
        print("起動しました:", URL)
        print("終了するには、この画面を閉じるか Ctrl+C を押してください。")
        webbrowser.open(URL)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
