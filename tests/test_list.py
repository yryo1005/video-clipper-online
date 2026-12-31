"""クリップの検索と連続再生を，YouTubeの代役のプレーヤーを使って確かめるテスト．"""
import pytest

from test_clipper import V1, V2, base_url, browser, clip, load, page, seed, stored  # noqa: F401


def three(pg):
    """2本の動画の3件を入れ，フォルダを開く．引数: Page．戻り値: None．一覧の順は V1の1，V1の末尾，V2の1．"""
    seed(pg, [clip(id="a", name="一", s=1, e=2, at=9), clip(id="b", name="末尾", s=19.2, e=20, at=8),
              clip(id="c", v=V2, title="別の動画 ABC", name="三", s=3, e=4, at=1)])
    for i in range(2):
        pg.locator(".folder .play").nth(i).click()


def record(pg, ms):
    """再生中のクリップ名の移り変わりを記録する．引数: Page，int．戻り値: list[str]．"""
    return pg.evaluate("""ms => new Promise(ok => { const log = [], t = setInterval(() => {
        const n = document.querySelector('.clip.on .play')?.firstChild.textContent;
        if (n && n !== log.at(-1)) log.push(n); }, 20); setTimeout(() => { clearInterval(t); ok(log); }, ms); })""", ms)


def test_plays_checked_in_order_and_repeats(page):
    """選択したものだけを一覧の順に，別の動画と末尾の範囲も含めて再生し，最初へ戻る．"""
    three(page)
    for box in page.locator(".clip input").all():
        box.check()
    page.click("#playAll")
    assert record(page, 5500)[:5] == ["一", "末尾", "三", "一", "末尾"]
    assert "停止" in page.inner_text("#playAll")
    page.locator(".clip input").nth(1).uncheck()
    assert "/ 2" in page.inner_text("#playAll")
    assert "末尾" not in record(page, 3000)[1:]


def test_stops_at_last_when_loop_is_off(page):
    """「範囲をループ」がオフなら，最後のクリップで止まる．"""
    three(page)
    page.locator(".clip input").nth(0).check()
    page.locator(".clip input").nth(2).check()
    page.click("#playAll")
    page.wait_for_function("!document.getElementById('ctl').disabled")
    page.uncheck("#loop")
    page.wait_for_function("document.getElementById('playAll').textContent.includes('連続再生') && !document.getElementById('playAll').textContent.includes('停止')", timeout=8000)
    assert page.evaluate("fake.getPlayerState()") == 2
    assert page.evaluate("fake.getCurrentTime()") == pytest.approx(4, abs=0.3)


def test_manual_choice_ends_list(page):
    """自分で別のクリップを開くと連続再生をやめ，その範囲をループする．"""
    three(page)
    page.check(".folder input >> nth=0")
    page.click("#playAll")
    page.wait_for_function("!document.getElementById('ctl').disabled")
    page.locator(".clip .play").nth(0).click()
    assert page.inner_text("#playAll").startswith("▶")
    assert record(page, 2500) == ["一"]


def test_unplayable_video_is_skipped(page):
    """再生できない動画は飛ばし，すべて再生できなければ止まる．"""
    three(page)
    page.check(".folder input >> nth=0")
    page.check(".folder input >> nth=1")
    page.click("#playAll")
    page.wait_for_function("!document.getElementById('ctl').disabled")
    page.evaluate("fake.o.events.onError({ data: 150 })")
    assert record(page, 300)[-1] == "末尾"
    for _ in range(2):
        page.evaluate("fake.o.events.onError({ data: 150 })")
    assert page.inner_text("#playAll") == "▶ 選択した3件を連続再生"


def test_folder_checkbox_and_trash(page):
    """フォルダのチェックでまとめて選択でき，ゴミ箱へ移したものは対象から外れる．"""
    three(page)
    page.check(".folder input >> nth=0")
    assert "2件" in page.inner_text("#playAll")
    page.uncheck(".clip input >> nth=0")
    assert page.evaluate("document.querySelector('.folder input').indeterminate")
    page.click(".clip .more >> nth=1")
    page.click("text=ゴミ箱へ移動")
    assert not page.is_visible("#playbar")
    page.check(".clip input >> nth=0")
    page.click("#uncheck")
    assert page.locator("#list input:checked").count() == 0


def test_checkbox_keeps_keyboard_shortcuts(page):
    """マウスで選択した後のSpaceは再生と停止に効き，キーボードで選択したときはフォーカスが残る．"""
    three(page)
    load(page)
    page.click(".clip input >> nth=0")
    page.keyboard.press("Space")
    assert page.evaluate("fake.getPlayerState()") == 2
    assert page.locator(".clip input:checked").count() == 1
    page.focus(".clip input >> nth=1")
    page.keyboard.press("Space")
    assert page.locator(".clip input:checked").count() == 2
    assert page.evaluate("document.activeElement.dataset.key") == "b"


@pytest.mark.parametrize("word, names", [
    ("末", ["末尾"]), ("ａｂｃ", ["三"]), ("別の 三", ["三"]), ("動画A", ["一", "末尾"]), ("動画A 三", []), ("<b>", []), ("", ["一", "末尾", "三"]),
])
def test_search(page, word, names):
    """動画名とクリップ名を検索でき，全角と半角，大文字と小文字を区別しない．"""
    three(page)
    page.fill("#search", word)
    assert [t.split("\n")[0] for t in page.locator(".clip .play").all_inner_texts()] == names
    assert ("一致するクリップがありません" in page.inner_text("#list")) == (not names)


def test_search_partial_folder(page):
    """一部だけ一致したとき，フォルダの選択は見えている分だけを対象にする．保存すると検索を終える．"""
    three(page)
    page.fill("#search", "末尾")
    assert "動画A (1 / 2)" in page.inner_text("#list")
    page.check(".folder input")
    assert "1件" in page.inner_text("#playAll")
    load(page)
    page.click("#save")
    assert page.input_value("#search") == "" and len(stored(page)["clips"]) == 4


def test_list_keeps_scroll_position(page):
    """長い一覧で下のクリップを選んでも，一覧の位置が先頭に戻らない．"""
    seed(page, [clip(id=f"c{i}", name=str(i), s=i / 10, e=9) for i in range(60)])
    page.click(".folder .play")
    page.locator(".clip .play").nth(50).scroll_into_view_if_needed()
    before = page.evaluate("document.getElementById('list').scrollTop")
    page.locator(".clip .play").nth(50).click()
    assert before > 500 and page.evaluate("document.getElementById('list').scrollTop") == before
