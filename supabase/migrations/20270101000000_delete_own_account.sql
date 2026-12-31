-- 本人が自分のアカウントを削除する。クリップも外部キーの設定で一緒に消える
-- auth.users は利用者の権限では消せないため、作成者の権限で実行する。対象は必ず auth.uid() に限る
create function public.delete_own_account() returns void
  language sql security definer set search_path = ''
  as $$ delete from auth.users where id = (select auth.uid()) $$;

revoke all on function public.delete_own_account() from public, anon;
grant execute on function public.delete_own_account() to authenticated;
