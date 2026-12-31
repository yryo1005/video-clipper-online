# Order 005：Cloudflare Pagesでの公開の準備

## 指示（原文）
> 別のアカウントにしたら元のアカウントのクリップは消えました
> https://github.com/yryo1005/video-clipper-online
> にアップロードした
> stargazyguys.comのドメインをcloudflareに持っているからDNSしたい

## 解釈と進め方
- 本番のSupabaseで，2つのアカウントのクリップが分かれていることは，ユーザーが確認済みである．
- 「次の作業」5番の公開へ進む．公開方法は，アップロード先のGitHubリポジトリとCloudflare Pagesの連携とする．
- `stargazyguys.com` 本体はすでに使われているため，サブドメイン `clipper.stargazyguys.com` を候補とする．既存のDNSレコードは変更しない．
- 公開するファイルだけを `public/` に分ける．Cloudflare，Google，Supabaseの管理画面の設定はユーザーが行う．
