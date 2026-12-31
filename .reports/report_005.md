# Report 005：Cloudflare Pagesでの公開の準備

## 実施内容
- 公開するファイルを `public/` に分けた．`clipper.html` は `public/index.html` に，`vendor/` は `public/vendor/` に移した．
- 開発用サーバーの配信対象も `public/` だけにした．これまでのURLはそのまま使える．
- 他サイトへの埋め込みを防ぐヘッダーなどを `public/_headers` に設定した．
- 公開に必要な各サービスの設定値を `document.md` にまとめた．

## 確認結果
- 自動テスト45件はすべて成功した．
- `tokens.json` や `document.md` は，開発用サーバーから配信されないことを確認した．
- Gitの管理対象と履歴に，`tokens.json` と既知の形式の秘密キーは見つからなかった．
- サブモジュールの7つのリポジトリはすべて公開されており，参照しているコミットも取得できる．
- `clipper.stargazyguys.com` は未使用である．`stargazyguys.com` 本体は `mawase.stargazyguys.com` への転送に使われている．

Cloudflare Pagesでの公開と，公開後のURLでの動作は未確認である．

## 未解決の論点
- Googleの設定がテスト中の状態では，テストユーザーだけがログインできる．
- 不特定の利用者に公開する場合，プライバシーポリシーの用意が必要になる可能性がある．

## 次に検討すべき作業
1. Cloudflare，Google，Supabaseの管理画面の設定
2. 公開後のURLでの再生，ログイン，保存の確認
3. 実機のスマートフォンでの確認
