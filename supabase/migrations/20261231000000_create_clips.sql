-- クリップを保存する表。動画そのものは保存しない
create table public.clips (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  video_id    text not null check (video_id ~ '^[A-Za-z0-9_-]{11}$'),
  video_title text not null default '' check (char_length(video_title) <= 300),
  name        text not null check (char_length(name) between 1 and 200),
  start_sec   numeric(9, 2) not null check (start_sec >= 0),
  end_sec     numeric(9, 2) not null,
  created_at  timestamptz not null default now(),
  deleted_at  timestamptz, -- ゴミ箱へ移した日時。通常のクリップは null
  check (end_sec > start_sec)
);

create index clips_user_video_idx on public.clips (user_id, video_id);

-- 自分のクリップだけを扱えるようにする。無効にしないこと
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
