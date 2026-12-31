# Order 001：Web版YouTubeクリッパーの引き継ぎと，ローカル版UIの踏襲

## 解釈と進め方
- 引き継ぎ資料（末尾に全文）を本プロジェクトの仕様として扱う．「次の作業」は上から1つずつ進め，1つ終わるごとにユーザーが動作を確認する．
- 追加指示（原文）
  > ファイルはルートに置きました
  > https://github.com/yryo1005/video-clipper
  > ↑がローカル版でこのUIや機能を基本的には踏襲したい
  > Cloudflare pagesの予定
- 今回の範囲は，ローカル版のUIと機能の踏襲，および「次の作業」1番のJSONの書き出しと読み込みとする．
- ローカル版と引き継ぎ資料が食い違う点は，引き継ぎ資料の決定事項を優先する．動画の取得，mp4の書き出し，波形表示は作らない．矢印キーの移動量は0.1秒のままとする．
- 公開先はCloudflare Pagesに決定した．公開作業は5番で行う．
- Supabaseの準備，ログイン，公開は今回行わない．

## 引き継ぎ資料（全文）

# YouTubeクリッパー

YouTube動画の開始・終了時刻を決め、公式の埋め込みプレーヤーでその範囲をループ再生するサイト。
最終目標は、ログインしたユーザーが自分のクリップを作成・閲覧できる公開サイト。

ユーザーとのやり取り、画面の文言、コードのコメントは日本語で書く。

## 決定事項

- **動画は取得も保存もしない。** 保存するのは動画IDと時刻などの文字データだけ。yt-dlpやffmpegでの取り込み・切り出しは追加しない（YouTubeの規約と、クラウドからの取得がbot扱いされる問題のため）。mp4が必要な用途は、別のデスクトップアプリ `video-clipper` が担う。
- **構成は静的HTML + Supabase。** 動画を保存しないので、Next.jsとR2は使わない。画面が増えて管理しづらくなったら、移行をユーザーに提案する。
- 波形表示は作らない。埋め込みプレーヤーからは音声データを取れない。

## 現状

ログインなしの試作が完成済み。ユーザーが実物のYouTubeで試し、問題ないことを確認した。

| ファイル | 役割 |
|---|---|
| `clipper.html` | 画面・スタイル・処理のすべて。外部ライブラリなし |
| `start_clipper.py` | 開発用のローカルサーバー。Python標準ライブラリのみ |

起動：`python3 start_clipper.py`（Windowsは `py start_clipper.py`）→ http://localhost:8321/clipper.html

- `clipper.html` を直接（`file://`）開くと、YouTubeがエラー153で再生を拒否する。必ずサーバー経由で開く。
- ポート8321を変えない。今のクリップはlocalStorageにあり、URL（ポートを含む）が変わると見えなくなる。

### データ形式

localStorageのキーは `yt-clipper.v1`。

```json
{ "clips": [{ "id": "…", "v": "動画ID", "title": "動画名", "name": "クリップ名", "s": 10.0, "e": 12.5, "at": 1790000000000 }],
  "loop": true, "rate": 1 }
```

`s` と `e` は秒（小数第2位まで）、`at` は作成日時（ミリ秒）。形式を変えるときは、既存のデータを読めるようにする。

## 再生とループの注意点

プレーヤー標準の `end` は再生を止めるだけ、`loop` は動画全体の繰り返しなので、どちらも使わない。`tick()` が40msごとに再生位置を見て、終了位置で `seek(start)` する。変更するときは次を壊さない。

- **移動は必ず `seek()` を通す。** `seekTo` の直後は `getCurrentTime()` が古い位置を返す。`seek()` は移動が済むまで判定を止め、シークの連発を防いでいる。
- **戻すのは、再生で終了位置を通過したときだけ。** ユーザーが自分で範囲外へ移動したときは戻さない。戻すと、終了位置を後ろへ延ばせなくなる。
- **終了位置が動画の末尾の場合**は `ENDED` イベントでループする。`tick()` だけでは戻らない。
- **動画の切り替え直後**は、前の動画の長さが返ることがある。`getVideoData().video_id` を確かめてから長さを使う。
- **新しい動画を読み込んだら、開始と終了の両方をリセットする。**
- 終了を決めたら1秒前へ移動し、つなぎ目をすぐ確認できるようにする（意図した仕様）。

つなぎ目のわずかなずれや一瞬の停止は、埋め込みプレーヤーの制約として許容する。

### キー操作

`Space` 再生・停止、`I` 開始、`O` 終了、`←` `→` 0.1秒移動（`Shift` で1秒）。

- 日本語入力がオンでも効くように、`e.key` ではなく `e.code` で判定する。
- 映像をクリックするとキー入力がiframeに取られる。マウスが映像の外へ出たときにフォーカスを戻している。

## 次の作業

上から順に進め、1つ終わるごとにユーザーに動作を確認してもらう。

1. **クリップの書き出しと読み込み（JSON）**：localStorageのデータは公開後のURLに引き継がれないため、先に作る。
2. **Supabaseの準備**：下のSQLを `supabase/migrations/` に置いて適用する。
3. **ログイン**：方式は未定。始める前にユーザーに確認する（候補：メールのリンク、Googleログイン）。
4. **保存先の切り替え**：`readDb` / `writeDb` と、`db.clips` を書き換えている箇所（保存・上書き・名前変更・削除・元に戻す）を置き換える。通信に失敗したら、保存できたように見せずエラーを表示する。`loop` と `rate` はlocalStorageのままでよい。
5. **公開**：Cloudflare Pagesなどの静的サイト向けサービスを使う。公開先は未定なので、ユーザーに確認する。

クリップの共有機能は未定。求められるまで作らない。

## データベース

```sql
create table public.clips (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  video_id    text not null check (video_id ~ '^[A-Za-z0-9_-]{11}$'),
  video_title text not null default '' check (char_length(video_title) <= 300),
  name        text not null check (char_length(name) between 1 and 200),
  start_sec   numeric(9, 2) not null check (start_sec >= 0),
  end_sec     numeric(9, 2) not null,
  created_at  timestamptz not null default now(),
  check (end_sec > start_sec)
);

create index clips_user_video_idx on public.clips (user_id, video_id);

alter table public.clips enable row level security;

revoke all on public.clips from anon, authenticated;
grant select, insert, update, delete on public.clips to authenticated;

create policy "自分のクリップを読む" on public.clips
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "自分のクリップを作る" on public.clips
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "自分のクリップを変更する" on public.clips
  for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "自分のクリップを削除する" on public.clips
  for delete to authenticated using ((select auth.uid()) = user_id);
```

試作のデータとの対応：`v` → `video_id`、`title` → `video_title`、`s` → `start_sec`、`e` → `end_sec`、`at` → `created_at`。試作の `id` はUUIDではないので、移行時は新しく振る。

## 守ること

- **RLSを無効にしない。** テーブルを増やすときも、必ずRLSとポリシーを同時に作る。
- **秘密キーをHTMLやGitに入れない。** ブラウザで使うのは公開用のキー（publishable、旧anon）だけ。secret（旧service_role）はRLSを無視できるため使わない。
- **ユーザーが入力した文字と動画名は `textContent` で表示する。** `innerHTML` に入れない。
- 動画ファイルや一時ファイルをコミットしない。

## 変更後の確認

実際のYouTube動画で、次を確かめる。

- 途中の範囲と、動画の末尾で終わる範囲の両方がループする
- ループ中でも範囲の外へ移動でき、`O` で終了を延ばせる
- 別の動画を読み込むと範囲が全体に戻る
- 再読み込みしてもクリップが残っている
- スマートフォンの幅で横にはみ出さない

ログインを入れた後は、**2つのアカウント**で、互いのクリップが見えず、変更も削除もできないことを確かめる。ログアウト中に何も読めないことも確かめる。
