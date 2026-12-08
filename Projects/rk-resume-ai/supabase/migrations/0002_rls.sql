-- RK Resume AI: Row Level Security and private storage. Run after 0001_schema.sql.
--
-- Model: the FastAPI backend uses the service role (which bypasses RLS) AND checks ownership itself.
-- RLS is the second line of defence: it guarantees that anyone using the public/anon API with their own session token can
-- only ever see their own rows, and can NEVER write money-related tables (wallets, payments, orders, entitlements...).

alter table public.profiles            enable row level security;
alter table public.resumes             enable row level security;
alter table public.resume_versions     enable row level security;
alter table public.resume_analyses     enable row level security;
alter table public.job_descriptions    enable row level security;
alter table public.job_matches         enable row level security;
alter table public.naukri_profiles     enable row level security;
alter table public.generated_documents enable row level security;
alter table public.ai_generations      enable row level security;
alter table public.orders              enable row level security;
alter table public.payments            enable row level security;
alter table public.credit_wallets      enable row level security;
alter table public.credit_transactions enable row level security;
alter table public.subscriptions       enable row level security;
alter table public.user_entitlements   enable row level security;
alter table public.jobs                enable row level security;
alter table public.pricing_plans       enable row level security;
alter table public.audit_logs          enable row level security;
alter table public.admin_roles         enable row level security;
alter table public.webhook_events      enable row level security;

-- Defence in depth: the browser roles get no default table privileges beyond what is granted below.
revoke all on all tables in schema public from anon, authenticated;

-- ---------------------------------------------------------------- read-only own rows (auth.uid() = user_id)
do $$
declare t text;
begin
  foreach t in array array['resume_analyses','job_matches','generated_documents','ai_generations','orders','payments','credit_wallets','credit_transactions','subscriptions','user_entitlements','jobs']
  loop
    execute format('grant select on public.%I to authenticated', t);
    execute format('drop policy if exists "own rows: read" on public.%I', t);
    execute format('create policy "own rows: read" on public.%I for select to authenticated using (auth.uid() = user_id)', t);
  end loop;
end $$;

-- ---------------------------------------------------------------- own rows, read + write (non-financial content)
do $$
declare t text;
begin
  foreach t in array array['resumes','resume_versions','job_descriptions','naukri_profiles']
  loop
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('drop policy if exists "own rows: read" on public.%I', t);
    execute format('drop policy if exists "own rows: insert" on public.%I', t);
    execute format('drop policy if exists "own rows: update" on public.%I', t);
    execute format('drop policy if exists "own rows: delete" on public.%I', t);
    execute format('create policy "own rows: read" on public.%I for select to authenticated using (auth.uid() = user_id)', t);
    execute format('create policy "own rows: insert" on public.%I for insert to authenticated with check (auth.uid() = user_id)', t);
    execute format('create policy "own rows: update" on public.%I for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id)', t);
    execute format('create policy "own rows: delete" on public.%I for delete to authenticated using (auth.uid() = user_id)', t);
  end loop;
end $$;

-- profiles: a user reads their own row and may change ONLY full_name (status is server-controlled)
grant select on public.profiles to authenticated;
grant update (full_name) on public.profiles to authenticated;
drop policy if exists "profile: read own" on public.profiles;
drop policy if exists "profile: update own" on public.profiles;
create policy "profile: read own"   on public.profiles for select to authenticated using (auth.uid() = id);
create policy "profile: update own" on public.profiles for update to authenticated using (auth.uid() = id) with check (auth.uid() = id);

-- pricing plans are public to read; only the server changes them
grant select on public.pricing_plans to anon, authenticated;
drop policy if exists "plans: public read" on public.pricing_plans;
create policy "plans: public read" on public.pricing_plans for select to anon, authenticated using (active);

-- audit_logs, admin_roles, webhook_events: no policy for browser roles at all => completely inaccessible to them.
-- credit_wallets, credit_transactions, orders, payments, subscriptions, user_entitlements, jobs, ai_generations:
-- SELECT only (above). No INSERT/UPDATE/DELETE policy exists, so a client can never grant itself credits or a plan.

-- ---------------------------------------------------------------- new users get a profile, wallet and entitlement
create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email, full_name)
  values (new.id, coalesce(new.email,''), coalesce(new.raw_user_meta_data->>'full_name', new.raw_user_meta_data->>'name', ''))
  on conflict (id) do nothing;
  insert into public.credit_wallets (user_id) values (new.id) on conflict do nothing;
  insert into public.user_entitlements (user_id) values (new.id) on conflict do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------- private storage buckets + object policies
insert into storage.buckets (id, name, public, file_size_limit)
values ('user-resumes','user-resumes',false,10485760), ('generated-resumes','generated-resumes',false,10485760), ('analysis-reports','analysis-reports',false,10485760)
on conflict (id) do update set public = false;

-- Object path is  {user_uuid}/{item_uuid}/{file}.  A signed-in user may read/delete only objects under their own uuid.
-- Uploads and signed download URLs are made by the backend (service role) after it verifies ownership.
do $$
declare b text;
begin
  foreach b in array array['user-resumes','generated-resumes','analysis-reports']
  loop
    execute format('drop policy if exists "%s: owner read" on storage.objects', b);
    execute format('drop policy if exists "%s: owner delete" on storage.objects', b);
    execute format($p$create policy "%s: owner read" on storage.objects for select to authenticated using (bucket_id = %L and (storage.foldername(name))[1] = auth.uid()::text)$p$, b, b);
    execute format($p$create policy "%s: owner delete" on storage.objects for delete to authenticated using (bucket_id = %L and (storage.foldername(name))[1] = auth.uid()::text)$p$, b, b);
  end loop;
end $$;
