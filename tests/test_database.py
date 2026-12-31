"""ローカルのSupabaseで，clips表の権限と入力の制約を確かめるテスト．"""
import json
import subprocess
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / ".tools" / "supabase"


def call(method, url, key, token=None, body=None):
    """APIを呼ぶ．引数: str，str，str，strまたはNone，JSONにできる値．戻り値: (int, 応答のJSONまたはNone)．"""
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    return status, json.loads(raw) if raw else None


@pytest.fixture(scope="module")
def env():
    """起動中のローカル環境の接続先を読む．戻り値: dict．起動していなければ飛ばす．"""
    if not CLI.exists():
        pytest.skip("Supabase CLIが無い")
    r = subprocess.run([str(CLI), "status", "-o", "json"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    if r.returncode or "{" not in r.stdout:
        pytest.skip("ローカルのSupabaseが起動していない")
    data = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
    assert data["API_URL"].startswith("http://127.0.0.1:"), "ローカル以外では実行しない"
    return data


@pytest.fixture
def users(env):
    """使い捨ての利用者を2人作り，終わったら消す．戻り値: list[dict]（id，token）．"""
    made = []
    for _ in range(2):
        body = {"email": f"{uuid.uuid4().hex}@example.com", "password": uuid.uuid4().hex}
        status, r = call("POST", env["API_URL"] + "/auth/v1/signup", env["PUBLISHABLE_KEY"], body=body)
        assert status == 200, r
        made.append({"id": r["user"]["id"], "token": r["access_token"]})
    yield made
    for u in made:
        call("DELETE", f"{env['API_URL']}/auth/v1/admin/users/{u['id']}", env["SERVICE_ROLE_KEY"], env["SERVICE_ROLE_KEY"])


@pytest.fixture
def api(env):
    """clips表を呼ぶ関数を返す．戻り値: Callable[[method, user, query, body], (int, 応答)]．"""
    def run(method, user, query="", body=None):
        """引数: str，dictまたはNone，str，dict．戻り値: (int, 応答)．"""
        url = env["REST_URL"].rstrip("/") + "/clips" + query
        return call(method, url, env["PUBLISHABLE_KEY"], user and user["token"], body)
    return run


def row(**kw):
    """正しいクリップを作る．引数: 上書きする列．戻り値: dict．"""
    return {"video_id": "aaaaaaaaaaa", "video_title": "動画", "name": "001", "start_sec": 1.25, "end_sec": 2.5, **kw}


def test_owner_can_use_own_clips(api, users):
    """本人は作成，閲覧，ゴミ箱への移動，削除ができる．"""
    a = users[0]
    status, r = api("POST", a, body=row())
    assert status == 201
    assert (r[0]["user_id"], r[0]["start_sec"], r[0]["deleted_at"]) == (a["id"], 1.25, None)
    q = "?id=eq." + r[0]["id"]
    status, r = api("PATCH", a, q, {"name": "x", "deleted_at": "2026-12-31T00:00:00Z"})
    assert status == 200 and r[0]["name"] == "x" and r[0]["deleted_at"]
    assert len(api("GET", a)[1]) == 1
    assert len(api("DELETE", a, q)[1]) == 1
    assert api("GET", a) == (200, [])


def test_other_user_cannot_touch(api, users):
    """他人のクリップは見えず，変更も削除も，他人名義での作成や譲渡もできない．"""
    a, b = users
    clip = api("POST", a, body=row())[1][0]
    q = "?id=eq." + clip["id"]
    assert api("GET", b) == (200, [])
    assert api("PATCH", b, q, {"name": "盗用"}) == (200, [])
    assert api("DELETE", b, q) == (200, [])
    assert api("POST", b, body=row(user_id=a["id"]))[0] == 403
    assert api("PATCH", a, q, {"user_id": b["id"]})[0] == 403
    assert api("GET", a)[1] == [clip]


def test_logged_out_cannot_do_anything(api, users):
    """ログアウト中は何もできない．"""
    clip = api("POST", users[0], body=row())[1][0]
    q = "?id=eq." + clip["id"]
    for method, query, body in (("GET", "", None), ("POST", "", row()), ("PATCH", q, {"name": "x"}), ("DELETE", q, None)):
        assert api(method, None, query, body)[0] == 401, method
    assert api("GET", users[0])[1] == [clip]


def test_bad_values_are_rejected(api, users):
    """不正な値は登録できない．"""
    bad = [{"video_id": "../evil"}, {"name": ""}, {"name": "x" * 201}, {"video_title": "x" * 301},
           {"start_sec": -1}, {"end_sec": 1.25}, {"end_sec": None}]
    for kw in bad:
        assert api("POST", users[0], body=row(**kw))[0] == 400, kw
    assert api("GET", users[0]) == (200, [])


def test_deleting_user_deletes_clips(env, api, users):
    """利用者を消すと，その人のクリップも消える．"""
    api("POST", users[0], body=row())
    key = env["SERVICE_ROLE_KEY"]
    assert call("DELETE", f"{env['API_URL']}/auth/v1/admin/users/{users[0]['id']}", key, key)[0] == 200
    assert api("GET", users[0]) == (200, [])


def test_delete_own_account(env, api, users):
    """本人だけが自分のアカウントを削除でき，クリップも消える．未ログインでは実行できない．"""
    a, b = users
    for u in users:
        api("POST", u, body=row())
    url, key = env["REST_URL"].rstrip("/") + "/rpc/delete_own_account", env["PUBLISHABLE_KEY"]
    assert call("POST", url, key, body={})[0] == 401
    assert call("POST", url, key, a["token"], {})[0] == 204
    admin = env["SERVICE_ROLE_KEY"]
    assert call("GET", f"{env['API_URL']}/auth/v1/admin/users/{a['id']}", admin, admin)[0] == 404
    assert api("GET", a) == (200, [])
    assert api("POST", a, body=row())[0] == 409  # 残った通行証では保存できない
    assert len(api("GET", b)[1]) == 1
