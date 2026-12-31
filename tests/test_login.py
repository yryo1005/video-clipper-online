"""ログインの画面を，Supabaseの代役を使って確かめるテスト．"""
import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest

from test_clipper import base_url, browser, clip, load, page, seed, stored  # noqa: F401

CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}


def make_session():
    """代役のログイン情報を作る．戻り値: dict．"""
    def part(d):
        """引数: dict．戻り値: str（JWTの一部分）．"""
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    exp = int(time.time()) + 3600
    user = {"id": "u1", "aud": "authenticated", "email": "<b>a@example.com", "app_metadata": {}, "user_metadata": {}, "created_at": "2026-01-01T00:00:00Z"}
    token = f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'sub': 'u1', 'exp': exp})}.{part({'x': 1})}"
    return {"access_token": token, "token_type": "bearer", "expires_in": 3600, "expires_at": exp, "refresh_token": "r", "user": user}


@pytest.fixture
def server(page):
    """代役のSupabaseを用意する．戻り値: dict（google，back，token_status を変えて応答を選ぶ．calls は呼び出しの記録）．"""
    state = {"google": True, "back": "code=abc", "token_status": 200, "calls": []}

    def handle(route):
        """引数: Route．戻り値: None．"""
        url = urlparse(route.request.url)
        state["calls"].append((url.path, parse_qs(url.query)))
        if route.request.method == "OPTIONS":
            return route.fulfill(status=204, headers=CORS)
        if url.path.endswith("/settings"):
            return route.fulfill(headers=CORS, json={"external": {"google": state["google"]}})
        if url.path.endswith("/authorize"):
            target = parse_qs(url.query)["redirect_to"][0] + "?" + state["back"]
            return route.fulfill(content_type="text/html", body=f"<script>location.replace({json.dumps(target)})</script>")
        if url.path.endswith("/token"):
            ok = state["token_status"] == 200
            return route.fulfill(status=state["token_status"], headers=CORS, json=make_session() if ok else {"code": "bad", "msg": "bad"})
        return route.fulfill(status=204, headers=CORS)

    page.context.route("https://*.supabase.co/**", handle)
    return state


def test_login_reload_logout(page, server):
    """ログインでき，再読み込み後も続き，ログアウトできる．クリップは変わらない．"""
    seed(page, [clip()])
    page.click("#login")
    page.wait_for_selector("#logout:not([hidden])")
    assert page.inner_text("#who") == "<b>a@example.com"
    assert "code=" not in page.url
    query = next(q for path, q in server["calls"] if path.endswith("/authorize"))
    assert query["provider"] == ["google"] and query["code_challenge"]
    assert query["redirect_to"] == [page.url]
    page.reload()
    page.wait_for_selector("#logout:not([hidden])")
    page.click("#logout")
    page.wait_for_selector("#login:not([hidden])")
    page.reload()
    page.wait_for_selector("#login:not([hidden])")
    assert stored(page)["clips"] == [clip()]


def test_provider_not_ready(page, server):
    """Googleログインが未設定なら，移動せずに知らせる．"""
    server["google"] = False
    page.click("#login")
    page.wait_for_selector("text=まだ設定されていません")
    assert not any(path.endswith("/authorize") for path, _ in server["calls"])


def test_offline_keeps_other_features(page):
    """サーバーに接続できなくても，ほかの機能は使える．"""
    page.click("#login")
    page.wait_for_selector("text=接続できませんでした")
    load(page)
    page.click("#save")
    assert len(stored(page)["clips"]) == 1


@pytest.mark.parametrize("back, status, message", [
    ("error=access_denied&error_description=x", 200, "ログインを中止しました"),
    ("error=server_error", 200, "ログインできませんでした"),
    ("code=abc", 400, "ログインできませんでした"),
])
def test_failed_login_is_reported(page, server, back, status, message):
    """ログインの中止と失敗を知らせ，URLを元に戻す．"""
    server.update(back=back, token_status=status)
    page.click("#login")
    page.wait_for_selector(f"text={message}")
    assert "?" not in page.url
    assert page.is_visible("#login")


def test_phone_width(page, server):
    """ログイン後もスマートフォンの幅で横にはみ出さない．"""
    page.set_viewport_size({"width": 360, "height": 740})
    page.click("#login")
    page.wait_for_selector("#logout:not([hidden])")
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    a, b = page.locator("#helpOpen").bounding_box(), page.locator("#who").bounding_box()
    assert a["x"] + a["width"] <= b["x"] and b["y"] < a["y"] + a["height"]  # 使い方はメールアドレスの左
