# Order 003：Googleログイン

## 指示（原文）
> NEXT_PUBLIC_SUPABASE_URL=https://dcbazogpyarmcjchxzpe.supabase.co
> NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=（公開用のキー．`clipper.html` に記載）
>
> Googleでよいです

## 解釈と進め方
- 本番のSupabaseへSQLが適用されたため，「次の作業」3番のログインへ進む．方式はGoogleログインに決定した．
- 構成は静的HTMLのままとし，Next.jsは使わない．キーは公開用なので `clipper.html` に直接書く．
- 今回の範囲はログインとログアウトまでとする．クリップの保存先はlocalStorageのままとし，4番で切り替える．
- Google CloudとSupabaseの管理画面の設定はユーザーが行う．動作確認はローカルで行う．
