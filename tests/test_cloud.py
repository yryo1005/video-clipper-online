"""画面とローカルのSupabaseをつなぎ，アカウントへの保存を確かめるテスト．"""
import json

import pytest

from test_clipper import KEY, V1, V2, base_url, browser, clip, import_json, load, page, seed, stored  # noqa: F401
from test_database import api, call, env, row, users  # noqa: F401

REMOTE = "https://dcbazogpyarmcjchxzpe.supabase.co"
SESSION_KEY = "sb-dcbazogpyarmcjchxzpe-auth-token"


@pytest.fixture
def net(page, env):
    """本番あての通信をローカルのSupabaseへ向ける．戻り値: dict（fail を変えると表への通信が失敗する．writes は書き込みの回数）．"""
    state = {"fail": None, "writes": 0}

    def handle(route):
        """引数: Route．戻り値: None．"""
        req = route.request
        is_table = "/rest/v1/" in req.url
        if is_table and state["fail"] == "offline":
            return route.abort()
        if is_table and state["fail"] and req.method != "OPTIONS":
            return route.fulfill(status=state["fail"], headers={"Access-Control-Allow-Origin": "*"}, json={"message": "x", "code": "x"})
        state["writes"] += is_table and req.method == "POST"
        headers = {**req.headers, "apikey": env["PUBLISHABLE_KEY"]}
        headers.pop("host", None)
        route.fulfill(response=route.fetch(url=req.url.replace(REMOTE, env["API_URL"]), headers=headers))

    page.context.route(REMOTE + "/**", handle)
    return state


def login(pg, user, wait="アカウント"):
    """利用者としてログインした状態で開き直す．引数: Page，dict，待つ文言．戻り値: None．"""
    session = {"access_token": user["token"], "refresh_token": "x", "token_type": "bearer", "expires_in": 3600,
               "expires_at": pg.evaluate("Math.floor(Date.now() / 1000) + 3600"),
               "user": {"id": user["id"], "email": "a@example.com", "aud": "authenticated"}}
    pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [SESSION_KEY, json.dumps(session)])
    pg.reload()
    pg.wait_for_function("!document.getElementById('list').textContent.includes('読み込み中')")
    pg.wait_for_selector(f"text=保存先：{wait}")


def rows(api, user):
    """表の中身を作成順に読む．戻り値: list[dict]．"""
    status, r = api("GET", user, "?order=created_at,id")
    assert status == 200
    return r


def toast(pg, text):
    """通知が出るまで待つ．引数: Page，str．戻り値: None．"""
    pg.wait_for_selector(f"#toast:has-text('{text}')")


def test_full_flow(page, net, api, users):
    """保存，上書き，名前変更，ゴミ箱，復元，完全削除がアカウントに反映される．"""
    page.on("dialog", lambda d: d.accept())
    login(page, users[0])
    load(page)
    page.fill("#te", "5")
    page.press("#te", "Enter")
    page.click("#save")
    toast(page, "「001」を保存しました")
    r = rows(api, users[0])[0]
    assert (r["video_id"], r["name"], r["start_sec"], r["end_sec"]) == (V1, "001", 0, 5)
    assert page.input_value("#ts") == "0:05.00"
    assert stored(page)["clips"] == []

    page.click(".clip .play")
    page.fill("#name", "<i>改名")
    page.fill("#te", "4")
    page.press("#te", "Enter")
    page.click("#over")
    toast(page, "上書きしました")
    assert (rows(api, users[0])[0]["name"], rows(api, users[0])[0]["end_sec"]) == ("<i>改名", 4)

    page.click(".clip .more")
    page.click("text=✏ 名前を変更")
    page.keyboard.type("b")
    page.keyboard.press("Enter")
    page.wait_for_selector(".clip.on .play:has-text('b')")
    assert rows(api, users[0])[0]["name"] == "b"

    page.click(".clip .more")
    page.click("text=ゴミ箱へ移動")
    toast(page, "ゴミ箱へ移動しました")
    assert rows(api, users[0])[0]["deleted_at"]
    page.reload()
    page.click("text=ゴミ箱 (1)")
    page.click(".clip .more")
    page.click("#menu >> text='元に戻す'")
    toast(page, "元に戻しました")
    assert rows(api, users[0])[0]["deleted_at"] is None

    page.click(".folder .more")
    page.click("text=すべてゴミ箱へ移動")
    toast(page, "ゴミ箱へ移動しました")
    page.click(".folder .more")
    page.click("text=ゴミ箱を空にする")
    toast(page, "完全に削除しました")
    assert rows(api, users[0]) == []


def test_two_accounts_are_separate(page, net, api, users):
    """別のアカウントのクリップは画面に出ない．"""
    api("POST", users[0], body=row(video_title="Aの動画"))
    login(page, users[1])
    assert "Aの動画" not in page.inner_text("#list")
    login(page, users[0])
    assert "Aの動画 (1)" in page.inner_text("#list")
    page.click("#logout")
    page.wait_for_selector("text=保存先：このブラウザ")
    assert "Aの動画" not in page.inner_text("#list")


def test_copy_from_browser(page, net, api, users):
    """ブラウザのクリップをコピーでき，元のデータは残り，2回は聞かれない．"""
    old = [clip(), clip(id="c2", v=V2, name="b", s=1.25, e=9.994), clip(id="c3", name="ゴミ", **{"del": page.evaluate("Date.now()")})]
    seed(page, old)
    login(page, users[0])
    page.click("text=このブラウザの2件をアカウントへコピー")
    toast(page, "2件を追加しました")
    r = rows(api, users[0])
    assert sorted((x["video_id"], x["name"], x["end_sec"]) for x in r) == [(V1, "クリップ 1", 4), (V2, "b", 9.99)]
    assert all(x["created_at"].startswith("2026-09-21") for x in r)
    assert [{k: v for k, v in c.items() if k != "up"} for c in stored(page)["clips"]] == old
    page.reload()
    page.wait_for_selector(".folder")
    assert page.locator("text=アカウントへコピー").count() == 0


@pytest.mark.parametrize("fail, message", [("offline", "通信を確認して"), (500, "通信を確認して"), (401, "ログインし直して")])
def test_failed_save_is_not_shown(page, net, api, users, fail, message):
    """通信に失敗したら，保存したように見せず，範囲と元のデータを残す．"""
    seed(page, [clip()])
    api("POST", users[0], body=row(video_id=V2, video_title="残る動画"))
    login(page, users[0])
    load(page)
    page.fill("#te", "5")
    page.press("#te", "Enter")
    net["fail"] = fail
    page.click("#save")
    toast(page, message)
    assert page.input_value("#te") == "0:05.00"
    page.click(".folder .more")
    page.click("text=すべてゴミ箱へ移動")
    page.wait_for_timeout(200)
    assert "残る動画 (1)" in page.inner_text("#list") and "ゴミ箱" not in page.inner_text("#list")
    page.click("text=1件をアカウントへコピー")
    page.wait_for_timeout(200)
    assert "up" not in stored(page)["clips"][0]
    net["fail"] = None
    page.click("#save")
    toast(page, "保存しました")
    assert len(rows(api, users[0])) == 2


def test_load_failure_and_retry(page, net, api, users):
    """読み込みに失敗したら知らせ，保存を止め，再試行できる．"""
    api("POST", users[0], body=row(video_title="Aの動画"))
    net["fail"] = "offline"
    login(page, users[0])
    page.wait_for_selector("text=読み込めませんでした")
    load(page)
    page.click("#save")
    toast(page, "保存できません")
    net["fail"] = None
    page.click("text=もう一度読み込む")
    page.wait_for_selector("text=Aの動画 (1)")
    assert stored(page)["clips"] == []


def test_rename_then_save_and_double_click(page, net, api, users):
    """動画名の変更直後に保存しても新しい名前になり，連打しても1件だけ増える．"""
    api("POST", users[0], body=row(video_id=V1, video_title="旧"))
    login(page, users[0])
    load(page)
    page.fill("#vname", "新")
    page.fill("#te", "5")
    page.evaluate("() => { const b = document.getElementById('save'); b.click(); b.click(); }")
    toast(page, "保存しました")
    page.wait_for_timeout(300)
    r = rows(api, users[0])
    assert [x["video_title"] for x in r] == ["新", "新"] and net["writes"] == 1


def test_many_clips_and_old_trash(page, net, api, users):
    """1000件を超えても全件を読み，30日を過ぎたゴミ箱だけを消す．"""
    api("POST", users[0], body=[row(name=str(i)) for i in range(1203)])
    api("POST", users[0], body=[row(name="古", deleted_at="2020-01-01T00:00:00Z")])
    login(page, users[0])
    assert "動画 (1203)" in page.inner_text("#list") and "ゴミ箱" not in page.inner_text("#list")
    page.click(".folder .more")
    page.click("text=すべてゴミ箱へ移動")
    toast(page, "ゴミ箱へ移動しました")
    page.reload()
    page.wait_for_selector("text=ゴミ箱 (1203)")


def test_import_into_account(page, net, api, users):
    """JSONをアカウントへ読み込め，2回目は飛ばす．"""
    login(page, users[0])
    assert import_json(page, {"clips": [clip()]}) == "1件を追加しました"
    assert "登録済みの1件" in import_json(page, {"clips": [clip()]})
    assert len(rows(api, users[0])) == 1


def test_delete_account(page, net, api, users):
    """「削除」と入力したときだけ削除し，失敗したら知らせる．ブラウザ内のクリップは残る．"""
    seed(page, [clip()])
    api("POST", users[0], body=row(video_title="Aの動画"))
    login(page, users[0])
    answers = [None, "はい", "削除", "削除"]

    def answer(dialog):
        """引数: Dialog．戻り値: None．"""
        text = answers.pop(0)
        dialog.dismiss() if text is None else dialog.accept(text)

    def press():
        """メニューから削除を選ぶ．戻り値: None．"""
        page.click("#who")
        page.click("text=アカウントを削除 >> visible=true")

    page.on("dialog", answer)
    press()
    press()
    toast(page, "削除しませんでした")
    net["fail"] = "offline"
    press()
    toast(page, "削除できませんでした")
    assert page.is_visible("#logout") and len(rows(api, users[0])) == 1
    net["fail"] = None
    press()
    toast(page, "アカウントを削除しました")
    page.wait_for_selector("text=保存先：このブラウザ")
    assert rows(api, users[0]) == [] and stored(page)["clips"] == [clip()]
    page.reload()
    page.wait_for_selector("#login:not([hidden])")
