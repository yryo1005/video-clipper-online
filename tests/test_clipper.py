"""public/index.html の動作を，YouTubeの代役のプレーヤーを使って確かめるテスト．"""
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from start_clipper import PUBLIC, Handler  # noqa: E402

KEY = "yt-clipper.v1"
V1, V2 = "aaaaaaaaaaa", "bbbbbbbbbbb"

# 本物と同じく，シークと動画の切り替えの直後は古い値を返す
FAKE_API = """
window.YT = { PlayerState: { ENDED: 0, PLAYING: 1, PAUSED: 2 }, Player: class {
  constructor(id, o) { window.fake = this; this.o = o; this.base = 0; this.at = performance.now(); this.state = 2;
    this.seeks = []; this.vol = null; this.len = 0; this.v = null;
    setTimeout(() => o.events.onReady(), 10);
    setInterval(() => { if (this.state === 1 && !this.moving && this.raw() >= this.len) { this.base = this.len; this.set(0); } }, 10); }
  raw() { return this.base + (this.state === 1 ? (performance.now() - this.at) / 1000 : 0); }
  set(s) { this.base = this.raw(); this.at = performance.now(); this.state = s; this.o.events.onStateChange({ data: s }); }
  loadVideoById(x) { this.pending = x.videoId;
    setTimeout(() => { this.v = x.videoId; this.len = x.videoId === 'aaaaaaaaaaa' ? 20 : 30; this.base = x.startSeconds;
      this.at = performance.now(); this.state = 1; this.o.events.onStateChange({ data: 1 }); }, 150); }
  seekTo(t) { this.seeks.push(t); this.moving = true; setTimeout(() => { this.moving = false; this.base = t; this.at = performance.now(); }, 120); }
  getCurrentTime() { return Math.min(this.raw(), this.len); }
  getDuration() { return this.len; }
  getVideoData() { return { video_id: this.v, title: '動画<b>' + this.v }; }
  getPlayerState() { return this.state; }
  playVideo() { if (this.state !== 1) this.set(1); }
  pauseVideo() { if (this.state === 1) this.set(2); }
  setPlaybackRate() {} setVolume(v) { this.vol = v; } unMute() {}
} };
window.onYouTubeIframeAPIReady();
"""


@pytest.fixture(scope="session")
def base_url():
    """開発用サーバーと同じ設定で，空きポートに配信する．戻り値: str（URL）．"""
    handler = functools.partial(Handler, directory=str(PUBLIC))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://localhost:{server.server_port}/clipper.html"
    server.shutdown()


@pytest.fixture(scope="session")
def browser():
    """Chromiumを起動する．戻り値: Browser．"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    """代役のプレーヤーを使うページを開く．戻り値: Page．JavaScriptの例外があれば失敗させる．"""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    context.route("**/iframe_api", lambda r: r.fulfill(content_type="text/javascript", body=FAKE_API))
    context.route("**/i.ytimg.com/**", lambda r: r.abort())
    context.route("https://*.supabase.co/**", lambda r: r.abort())
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base_url)
    yield pg
    context.close()
    assert not errors


def seed(pg, clips, **extra):
    """保存データを入れて読み直す．引数: Page，list[dict]，任意の設定．戻り値: None．"""
    pg.evaluate("([k, d]) => localStorage.setItem(k, JSON.stringify(d))", [KEY, {"clips": clips, "loop": True, "rate": 1, **extra}])
    pg.reload()


def stored(pg):
    """保存データを読む．引数: Page．戻り値: dict．"""
    return json.loads(pg.evaluate("k => localStorage.getItem(k)", KEY) or '{"clips": []}')


def clip(**kw):
    """試作と同じ形式のクリップを作る．引数: 上書きする項目．戻り値: dict．"""
    return {"id": "c1", "v": V1, "title": "動画A", "name": "クリップ 1", "s": 2.0, "e": 4.0, "at": 1790000000000, **kw}


def load(pg, video=V1):
    """動画を読み込み，操作できるまで待つ．引数: Page，動画ID．戻り値: None．"""
    pg.fill("#url", video)
    pg.click("#open button")
    length = "0:20.00" if video == V1 else "0:30.00"
    pg.wait_for_function("n => document.getElementById('te').value === n", arg=length)


def pause_at(pg, t):
    """停止して指定の秒へ移動する．引数: Page，float．戻り値: None．"""
    pg.evaluate("t => { fake.pauseVideo(); fake.base = t; }", t)
    pg.wait_for_timeout(120)


def import_json(pg, data):
    """JSONを読み込ませ，通知の文言を返す．引数: Page，strまたはdict．戻り値: str．"""
    text = data if isinstance(data, str) else json.dumps(data)
    pg.evaluate("document.getElementById('toast').hidden = true")
    pg.set_input_files("#file", {"name": "a.json", "mimeType": "application/json", "buffer": text.encode()})
    pg.wait_for_selector("#toast:not([hidden])")
    return pg.inner_text("#toast span")


def test_loop_middle_and_tail(page):
    """途中の範囲と，末尾で終わる範囲の両方がループする．"""
    seed(page, [clip(s=2.0, e=3.0), clip(id="c2", name="x", s=19.0, e=20.0)])
    page.click(".folder button")
    for i, start in ((0, 2), (1, 19)):
        page.locator(".clip .play").nth(i).click()
        page.wait_for_function("!document.getElementById('ctl').disabled")
        page.wait_for_timeout(300)
        page.evaluate("fake.seeks = []")
        page.wait_for_timeout(2800)
        seeks = page.evaluate("fake.seeks")
        assert set(seeks) == {start} and 2 <= len(seeks) <= 3


def test_can_leave_range_and_extend_end(page):
    """範囲外へ移動しても戻されず，Oで終了を延ばせる．"""
    load(page)
    page.fill("#te", "5")
    page.press("#te", "Enter")
    box = page.locator("#pos").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 13)
    page.wait_for_timeout(700)
    assert page.evaluate("fake.getCurrentTime()") > 10
    page.keyboard.press("o")
    assert page.input_value("#te").startswith("0:10.")
    page.wait_for_timeout(200)
    assert page.evaluate("fake.seeks.at(-1)") == pytest.approx(9.7, abs=0.4)


def test_new_video_resets_range(page):
    """別の動画を読み込むと範囲が全体に戻る．"""
    load(page)
    page.fill("#ts", "3")
    page.press("#ts", "Enter")
    load(page, V2)
    assert (page.input_value("#ts"), page.input_value("#te")) == ("0:00.00", "0:30.00")


def test_bar_clicks_use_current_time(page):
    """範囲バーは押した場所ではなく再生位置を使い，つまみはドラッグできる．"""
    load(page)
    pause_at(page, 6)
    box = page.locator("#bar").bounding_box()
    x, y, w = box["x"], box["y"] + box["height"] / 2, box["width"]
    page.mouse.click(x + w * 0.8, y)
    assert page.input_value("#ts") == "0:06.00"
    page.wait_for_timeout(300)
    pause_at(page, 12)
    page.mouse.click(x + w * 0.1, y, button="right")
    assert page.input_value("#te") == "0:12.00"
    page.mouse.move(x + w * 0.6, y)
    page.mouse.down()
    page.mouse.move(x + w * 0.75, y, steps=5)
    page.mouse.up()
    assert page.input_value("#te") == "0:15.00"
    assert page.input_value("#ts") == "0:06.00"


def test_save_numbers_and_advances(page):
    """保存すると番号が付き，次の範囲へ進み，再読み込み後も残る．"""
    seed(page, [clip(name="クリップ 1", s=0)])
    load(page)
    page.fill("#te", "5")
    page.press("#te", "Enter")
    page.click("#save")
    assert (page.input_value("#ts"), page.input_value("#te")) == ("0:05.00", "0:20.00")
    assert stored(page)["clips"][1]["name"] == "002"
    page.click("#save")  # 末尾まで保存したときは進まない
    assert (page.input_value("#ts"), page.input_value("#name")) == ("0:05.00", "003")
    page.reload()
    assert "動画A (3)" in page.inner_text("#list")


def test_rename_trash_restore_delete(page):
    """右クリックのメニューで，名前変更・ゴミ箱・復元・完全削除ができる．"""
    seed(page, [clip(), clip(id="c2", name="b", s=5, e=6)])
    page.click(".folder", button="right")
    page.click("text=動画名を変更")
    page.keyboard.type("新しい名前")
    page.keyboard.press("Enter")
    assert {c["title"] for c in stored(page)["clips"]} == {"新しい名前"}
    page.click(".folder button")
    page.click(".clip >> nth=0", button="right")
    page.click("text=✏ 名前を変更")
    page.keyboard.type("<img src=x>")
    page.keyboard.press("Enter")
    assert stored(page)["clips"][0]["name"] == "<img src=x>"
    assert page.locator(".clip img").count() == 0
    page.click(".clip .more >> nth=0")
    page.click("text=ゴミ箱へ移動")
    assert "ゴミ箱 (1)" in page.inner_text("#list")
    page.click("#toast button")
    assert all("del" not in c for c in stored(page)["clips"])
    page.click(".folder .more")
    page.click("text=すべてゴミ箱へ移動")
    page.on("dialog", lambda d: d.accept())
    page.click(".folder .more")
    page.click("text=ゴミ箱を空にする")
    assert stored(page)["clips"] == []


def test_old_trash_is_purged(page):
    """30日を過ぎたゴミ箱のクリップだけが消える．"""
    now = page.evaluate("Date.now()")
    seed(page, [clip(), clip(id="c2", **{"del": now - 31 * 86400000}), clip(id="c3", **{"del": now - 86400000})])
    assert [c["id"] for c in stored(page)["clips"]] == ["c1", "c3"]


def test_export_import_round_trip(page):
    """書き出したファイルを空の状態で読み込むと元に戻り，2回目は飛ばす．"""
    clips = [clip(), clip(id="c2", v=V2, title="動画B", name="b", s=1.25, e=9.99)]
    seed(page, clips)
    with page.expect_download() as d:
        page.click("#export")
    text = Path(d.value.path()).read_text(encoding="utf-8")
    seed(page, [])
    assert import_json(page, text) == "2件を追加しました"
    assert stored(page)["clips"] == clips
    assert "登録済みの2件" in import_json(page, text)
    assert stored(page)["clips"] == clips


def test_import_restores_trashed(page):
    """ゴミ箱にあるクリップを読み込むと，重複せず元に戻る．"""
    seed(page, [clip(**{"del": page.evaluate("Date.now()")})])
    assert "1件をゴミ箱から戻しました" in import_json(page, {"clips": [clip()]})
    assert stored(page)["clips"] == [clip()]


@pytest.mark.parametrize("bad", [
    "{", "null", {"x": 1}, {"version": 2, "clips": []}, {"clips": [None]},
    {"clips": [clip(id="n"), clip(v="../evil")]}, {"clips": [clip(e=1)]}, {"clips": [clip(s=-1)]},
    {"clips": [clip(s="1")]}, {"clips": [clip(name=" ")]},
])
def test_bad_import_changes_nothing(page, bad):
    """不正なファイルは全体を拒否し，データを変えない．"""
    seed(page, [clip()])
    assert import_json(page, bad).startswith("読み込めませんでした")
    assert stored(page)["clips"] == [clip()]


def test_failed_write_is_not_shown_as_saved(page):
    """保存に失敗したら，画面にも残さずエラーを出す．"""
    page.evaluate("() => { Storage.prototype.setItem = () => { throw new Error('full'); }; }")
    assert import_json(page, {"clips": [clip()]}) == "ブラウザに保存できませんでした"
    assert page.locator(".folder").count() == 0


def test_volume_is_kept(page):
    """音量が保存され，次に開いたときプレーヤーへ反映される．"""
    load(page)
    page.locator("#vol").fill("30")
    page.reload()
    load(page)
    assert page.evaluate("fake.vol") == 30


def test_no_horizontal_overflow_on_phone(page):
    """スマートフォンの幅で横にはみ出さない．"""
    page.set_viewport_size({"width": 360, "height": 740})
    seed(page, [clip(title="長い名前" * 30, name="x" * 200)])
    page.click(".folder button")
    load(page)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


def test_only_public_files_are_served(page, base_url):
    """公開用のファイルだけが配信され，設定ファイルなどは見えない．"""
    root = base_url.rsplit("/", 1)[0]
    codes = {path: page.request.get(root + path).status for path in ("/", "/clipper.html", "/tokens.json", "/document.md", "/../tokens.json")}
    assert codes == {"/": 200, "/clipper.html": 200, "/tokens.json": 404, "/document.md": 404, "/../tokens.json": 404}


def test_privacy_policy(page):
    """トップページからプライバシーポリシーを開いて戻れ，スマートフォンの幅に収まる．"""
    page.set_viewport_size({"width": 360, "height": 740})
    page.click("footer >> text=プライバシーポリシー")
    page.wait_for_selector("h1:has-text('プライバシーポリシー')")
    text = page.inner_text("body")
    for word in ("YouTube API Services", "メールアドレス", "Supabase", "Cloudflare", "削除"):
        assert word in text
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.click("text=YouTubeクリッパーに戻る")
    page.wait_for_selector("#url")


@pytest.mark.parametrize("width, height", [(1366, 640), (1920, 940), (1000, 700), (375, 700)])
def test_menu_stays_on_screen(page, width, height):
    """メニューを続けて開いても，項目の文字まで画面内に収まる．"""
    page.set_viewport_size({"width": width, "height": height})
    clips = [clip(id=f"c{i}", name=str(i), s=i, e=i + 1) for i in range(30)]
    seed(page, clips + [clip(id="t", **{"del": page.evaluate("Date.now()")})])
    page.click("text=ゴミ箱 (1)")
    page.click(".folder button >> nth=0")
    for target in (".clip .more >> nth=0", ".folder .more >> nth=0", ".folder .more >> nth=0", ".clip .more >> nth=20", ".clip .more >> nth=-1"):
        page.locator(target).scroll_into_view_if_needed()
        page.wait_for_timeout(100)
        page.click(target)
        box = page.evaluate("""() => { const m = document.getElementById('menu'), r = m.getBoundingClientRect(); return {
            open: !m.hidden, inside: r.left >= 0 && r.top >= 0 && r.right <= document.documentElement.clientWidth && r.bottom <= innerHeight,
            text: [...m.children].every(c => c.scrollWidth <= c.clientWidth && c.getBoundingClientRect().right <= r.right) }; }""")
        assert box == {"open": True, "inside": True, "text": True}, target
        page.keyboard.press("Escape")


@pytest.mark.parametrize("width, height", [(1280, 600), (1366, 640), (1920, 940), (1000, 700)])
def test_desktop_needs_no_scroll(page, width, height):
    """PCの画面では，クリップが多くても，ページをスクロールせずに操作できる．"""
    page.set_viewport_size({"width": width, "height": height})
    seed(page, [clip(id=f"c{i}", name=str(i), s=i / 10, e=5) for i in range(40)])
    page.click(".folder button")
    page.click(".clip button >> nth=0")  # 「上書き保存」も出ている状態
    page.wait_for_function("!document.getElementById('ctl').disabled")
    assert page.evaluate("document.getElementById('save').getBoundingClientRect().bottom") <= height
    assert page.evaluate("document.documentElement.scrollHeight") <= height
    assert page.evaluate("(() => { const l = document.getElementById('list'); return l.scrollHeight > l.clientHeight; })()")
    assert page.locator("#screen").bounding_box()["height"] >= 200


@pytest.mark.parametrize("width, height", [(360, 740), (950, 700), (1160, 700), (1280, 600), (1920, 940)])
def test_edges_are_single_rows(page, width, height):
    """開始と終了の操作がそれぞれ横一列に並び，文字が欠けず，ボタンが今の位置を使う．"""
    page.set_viewport_size({"width": width, "height": height})
    load(page)
    page.fill("#ts", "1:02:03.45")
    result = page.evaluate("""() => [...document.querySelectorAll('.edge > div')].map(row => {
        const kids = [...row.children], r = row.getBoundingClientRect();
        const mid = kids.map(k => { const b = k.getBoundingClientRect(); return Math.round(b.top + b.height / 2); });
        return { count: kids.length, line: new Set(mid).size === 1, inside: kids.at(-1).getBoundingClientRect().right <= r.right,
          full: kids.every(k => k.scrollWidth <= k.clientWidth) }; })""")
    assert result == [{"count": 6, "line": True, "inside": True, "full": True}] * 2
    page.fill("#ts", "0")
    page.press("#ts", "Enter")
    page.wait_for_timeout(300)
    pause_at(page, 6)
    page.click("#setS")
    page.wait_for_timeout(300)
    pause_at(page, 12)
    page.click("#setE")
    assert (page.input_value("#ts"), page.input_value("#te")) == ("0:06.00", "0:12.00")


@pytest.mark.parametrize("width, height", [(360, 640), (1000, 700), (1920, 940)])
def test_help(page, width, height):
    """使い方を開閉でき，開いている間は動画を操作せず，画面内に収まる．"""
    page.set_viewport_size({"width": width, "height": height})
    load(page)
    page.wait_for_selector("#login:not([hidden])")
    a, b = page.locator("#helpOpen").bounding_box(), page.locator("#account").bounding_box()
    assert a["x"] + a["width"] <= b["x"] and abs(a["y"] + a["height"] / 2 - b["y"] - b["height"] / 2) < 2
    start = page.input_value("#te")
    page.click("#helpOpen")
    box = page.locator("#help").bounding_box()
    assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= height
    assert page.evaluate("document.getElementById('help').scrollWidth <= document.getElementById('help').clientWidth")
    page.keyboard.press("o")
    assert page.input_value("#te") == start
    page.keyboard.press("Escape")
    assert not page.is_visible("#help")
    page.click("#helpOpen")
    page.click("#helpClose")
    assert not page.is_visible("#help")
    page.click("#helpOpen")
    page.mouse.click(3, 3)
    assert not page.is_visible("#help")
    page.keyboard.press("o")
    assert page.input_value("#te") != start
    assert page.evaluate("document.documentElement.scrollWidth") <= width
