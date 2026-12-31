# YouTubeクリッパー（Web版）

YouTube動画の開始時刻と終了時刻を決め，公式の埋め込みプレーヤーでその範囲をループ再生するサイトである．動画は取得も保存もせず，動画IDや時刻などの文字データだけを扱う．画面と操作は，デスクトップ版の[video-clipper](https://github.com/yryo1005/video-clipper)を踏襲する．仕様の全文は[order_001.md](.orders/order_001.md)にある．クリップは，ログイン中はSupabaseのアカウントに，未ログインのときはブラウザのlocalStorageに保存する．

## ファイルの役割

| ファイル | 役割 |
|---|---|
| `public/` | 公開するファイルだけを置くフォルダ．Cloudflare Pagesはここだけを配信する |
| `public/index.html` | 画面，スタイル，処理のすべて |
| `public/privacy.html` | プライバシーポリシー．扱う情報，外部サービス，問い合わせ先を変えたときは，あわせて更新する |
| `public/_headers` | Cloudflare Pagesが応答に付けるヘッダーの設定 |
| `public/vendor/supabase-2.121.0.js` | ログインと通信に使うSupabaseの公式ライブラリ（MITライセンス）．npmの配布物をそのまま置く |
| `start_clipper.py` | 開発用のローカルサーバー．Python標準ライブラリのみを使う |
| `tests/test_clipper.py` | 代役のプレーヤーを使う自動テスト |
| `tests/test_list.py` | 検索と連続再生のテスト |
| `tests/test_login.py` | 代役のSupabaseを使うログインのテスト |
| `tests/test_cloud.py` | 画面とローカルのSupabaseをつなぐ保存のテスト．起動していなければ飛ばす |
| `tests/test_database.py` | ローカルのSupabaseを使う権限のテスト．起動していなければ飛ばす |
| `supabase/migrations/` | データベースの表と権限を作るSQL |
| `supabase/config.jsonc` | ローカルのSupabaseの設定 |
| `.tools/supabase` | Supabase CLI．Gitには含めない |
| `requirements_test.txt` | テスト用の仮想環境 `.venv_test` のライブラリ |
| `.orders/`，`.reports/` | 指示と作業報告 |

## 実行方法

```bash
python3 start_clipper.py   # Windowsでは py start_clipper.py
```

http://localhost:8321/clipper.html を開く．開発用サーバーは，このURLで `public/index.html` を返す．`index.html` を直接開くとYouTubeが再生を拒否する．クリップはURLごとに保存されるため，ポート8321は変えない．

自動テストは次のように実行する．

```bash
uv venv --python 3.12 .venv_test
uv pip install --python .venv_test/bin/python -r requirements_test.txt
.venv_test/bin/playwright install chromium
.venv_test/bin/python -m pytest tests
```

## データベース

ローカルのSupabaseはDockerで動く．CLIは[公式の配布ページ](https://github.com/supabase/cli/releases)から取得し，`.tools/supabase` に置く．

```bash
.tools/supabase start -x studio,imgproxy,realtime,storage-api,edge-runtime,logflare,vector,postgres-meta,mailpit
.venv_test/bin/python -m pytest tests/test_database.py tests/test_cloud.py
.tools/supabase stop
```

本番のプロジェクトへは次の手順で適用する．

```bash
.tools/supabase login
.tools/supabase link --project-ref {プロジェクトのID}
.tools/supabase db push --remote
```

適用済みのSQLは書き換えず，変更するときは `supabase/migrations/` に新しいファイルを加える．表を増やすときは，行単位のアクセス制御(Row Level Security，RLS)とポリシーを同時に作る．

| localStorage | `public.clips` |
|---|---|
| `id` | `id`．移行時にUUIDを新しく振る |
| `v`，`title`，`name` | `video_id`，`video_title`，`name` |
| `s`，`e` | `start_sec`，`end_sec` |
| `at`，`del` | `created_at`，`deleted_at` |

## ログイン

Googleログインを使う．接続先のURLと公開用のキーは `public/index.html` の `SB_URL` と `SB_KEY` に書く．ログインしなくても，再生やブラウザへの保存は使える．ブラウザのクリップは，ログイン後に一覧のボタンでアカウントへコピーできる．元のデータは残る．ログインの処理は `initAuth()`，`login()`，`logout()`，`drawAccount()` にある．アカウントの削除は `deleteAccount()` が行い，データベースの関数 `delete_own_account()` を呼ぶ．この関数は本人のアカウントだけを削除し，クリップも一緒に消える．

| 設定する場所 | 項目 | 値 |
|---|---|---|
| Google Cloud | 承認済みのJavaScript生成元 | `http://localhost:8321` と `https://clipper.stargazyguys.com` |
| Google Cloud | 承認済みのリダイレクトURI | `https://dcbazogpyarmcjchxzpe.supabase.co/auth/v1/callback` |
| Supabaseの Sign In / Providers | Google | クライアントIDとクライアントシークレット |
| Supabaseの URL Configuration | Site URL | `https://clipper.stargazyguys.com/` |
| Supabaseの URL Configuration | Redirect URLs | `https://clipper.stargazyguys.com/` と `http://localhost:8321/clipper.html` |

クライアントシークレットはSupabaseの管理画面だけに入力し，HTMLやGitには入れない．

## 公開

GitHubリポジトリをCloudflare Pagesに連携し，`main` ブランチへのpushで自動的に公開する．

| Cloudflare Pagesの設定 | 値 |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Build command | `exit 0` |
| Build output directory | `public` |
| Custom domain | `clipper.stargazyguys.com` |

データベースの変更は自動では適用されないため，画面を公開する前に `supabase db push --remote` を実行する．

## 処理の関係

```mermaid
flowchart LR
  URL[URLの入力] --> openVideo
  List[クリップ一覧] --> openVideo
  openVideo --> Player[YouTubeプレーヤー]
  Player --> tick["tick（40msごと）"]
  tick -->|終了位置を通過| seek
  Player -->|ENDED| seek
  Range[setStart / setEnd] --> seek --> Player
  Ops[saveClip / overwrite / rename / trash / restore / delete] --> commit
  File[JSONファイル] --> parseClips --> addClips --> commit
  commit -->|未ログイン| LS[(localStorage)]
  commit -->|ログイン中| DB[(Supabase)]
  Auth[ログインの状態] --> openStore --> fetchClips --> DB
  LS -->|copyToCloud| commit
  LS --> exportClips --> File
  DB --> exportClips
```

再生位置の移動は必ず `seek()` を通す．連続再生は `playing` が状態を持ち，クリップの終わりで `playNext()` が次の選択中のクリップを開く．選択は保存せず，ページを開き直すと消える．クリップの変更は必ず `commit()` を通す．`commit()` は変更を順番に処理し，保存できた分だけを画面に反映する．失敗したときはエラーを表示する．`store` が今の保存先を表し，アカウントを読み込めていない間は保存を受け付けない．ほかの端末での変更は，ページを再読み込みすると反映される．

## データ形式

localStorageのキーは `yt-clipper.v1` である．`loop`，`rate`，`vol` はログイン中もここに保存する．

```json
{ "clips": [{ "id": "…", "v": "動画ID", "title": "動画名", "name": "クリップ名", "s": 10.0, "e": 12.5, "at": 1790000000000, "del": 1790000000000 }],
  "loop": true, "rate": 1, "vol": 50 }
```

`del` はゴミ箱へ移した日時であり，通常のクリップには無い．`del` から30日を過ぎたクリップは，次に画面を開いたときに削除される．`up` はアカウントへコピー済みの印である．`del` と `vol` を持たない試作のデータもそのまま読める．

書き出すファイルは `{ "app": "yt-clipper", "version": 1, "clips": [...] }` であり，ゴミ箱のクリップは含まない．読み込みでは1件でも不正な値があると全体を拒否する．IDが同じクリップ，または動画，名前，範囲がすべて同じクリップは登録済みとみなし，今のデータを優先する．

## デスクトップ版との対応

| デスクトップ版 | Web版 |
|---|---|
| Download | URLの読み込み |
| Currentバー，波形バー | 再生位置のバー，範囲バー．波形は表示しない |
| 範囲バーの左クリックと右クリック | 今の再生位置を開始または終了にする．つまみのドラッグも使える |
| EXPORT後の自動採番と次の範囲への移動 | クリップの保存時に同じ動作をする |
| 動画ごとのフォルダ，Rename，Trash | 右クリックまたは「⋯」のメニューで操作する |
| 音量，再生速度の保持 | 同じ |
| mp4の書き出し，ファイルの取り込み | 対象外 |

## 管理上の注意

`tokens.json`，仮想環境，動画ファイルはGitに含めない．ブラウザで使うSupabaseのキーは公開用のpublishableだけとし，secretはHTMLにもGitにも入れない．`public/` に置いたファイルは誰でも見られるため，公開してよいものだけを置く．
