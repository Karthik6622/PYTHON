-- RK Resume AI: schema. Run in the Supabase SQL editor (or `supabase db push`), then run 0002_rls.sql.
-- profiles.id equals auth.users.id. All user-owned tables reference profiles with ON DELETE CASCADE.

create extension if not exists pgcrypto;

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null default '',
  full_name text not null default '',
  status text not null default 'active' check (status in ('active','suspended','deleted')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.pricing_plans (
  id text primary key,
  name text not null,
  price_inr integer not null default 0 check (price_inr >= 0),
  credits integer not null default 0 check (credits >= 0),
  tier integer not null default 0,
  features jsonb not null default '[]',
  expiry_days integer not null default 365,
  active boolean not null default true,
  sort_order integer not null default 0
);

create table if not exists public.resumes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  original_filename text not null,
  storage_path text not null,
  file_type text not null check (file_type in ('pdf','docx')),
  size_bytes integer not null default 0,
  parsed_content jsonb not null default '{}',
  structured jsonb,
  source text not null default 'upload',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.resume_versions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  resume_id uuid references public.resumes(id) on delete cascade,
  title text not null default 'Untitled resume',
  template text not null default 'classic_ats',
  content jsonb not null default '{}',
  kind text not null default 'draft',
  version_no integer not null default 1,
  history jsonb not null default '[]',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.resume_analyses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  resume_id uuid not null references public.resumes(id) on delete cascade,
  mode text not null default 'basic',
  score integer not null check (score between 0 and 100),
  score_breakdown jsonb not null default '{}',
  recommendations jsonb not null default '{}',
  job_description_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.job_descriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  title text not null default '',
  text text not null,
  requirements jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.job_matches (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  resume_id uuid not null references public.resumes(id) on delete cascade,
  job_description_id uuid not null references public.job_descriptions(id) on delete cascade,
  score integer not null check (score between 0 and 100),
  result jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.naukri_profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  resume_id uuid not null references public.resumes(id) on delete cascade,
  options jsonb not null default '{}',
  sections jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.generated_documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  kind text not null,
  filename text not null,
  storage_path text not null,
  content_type text not null,
  size_bytes integer not null default 0,
  source_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.ai_generations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references public.profiles(id) on delete set null,
  operation text not null,
  model text not null default '',
  prompt_version text not null default '',
  status text not null default 'ok',
  prompt_tokens integer not null default 0,
  completion_tokens integer not null default 0,
  cost_usd numeric(12,6) not null default 0,
  latency_ms integer not null default 0,
  error text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.orders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  plan_id text not null references public.pricing_plans(id),
  razorpay_order_id text not null unique,
  amount_paise integer not null check (amount_paise > 0),
  currency text not null default 'INR',
  credits integer not null default 0,
  status text not null default 'created',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.payments (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  order_id uuid not null references public.orders(id) on delete cascade,
  razorpay_payment_id text not null unique,
  amount_paise integer not null,
  currency text not null default 'INR',
  method text not null default '',
  status text not null default 'pending' check (status in ('created','pending','paid','failed','refunded','partially_refunded')),
  refunded_paise integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.credit_wallets (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  balance integer not null default 0 check (balance >= 0),   -- the database itself refuses a negative balance
  free_ats_remaining integer not null default 2 check (free_ats_remaining >= 0),
  expires_at timestamptz,
  updated_at timestamptz not null default now()
);

create table if not exists public.credit_transactions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  operation_type text not null,
  credit_change integer not null,
  reference_id text not null,
  balance_after integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_credit_ref unique (user_id, operation_type, reference_id)  -- one ledger row per reference: no double charge or grant
);

create table if not exists public.subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  plan_id text not null references public.pricing_plans(id),
  status text not null default 'active',
  expires_at timestamptz,
  order_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.user_entitlements (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  tier integer not null default 0,
  plan_id text not null default 'free',
  updated_at timestamptz not null default now()
);

create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  actor_id uuid,
  action text not null,
  target text not null default '',
  detail jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.admin_roles (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  role text not null default 'admin',
  created_at timestamptz not null default now()
);

create table if not exists public.webhook_events (
  event_id text primary key,            -- idempotency key
  event_type text not null,
  processed boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  kind text not null,
  payload jsonb not null default '{}',
  status text not null default 'queued' check (status in ('queued','running','done','failed')),
  result jsonb,
  error text not null default '',
  charged integer not null default 0,
  attempts integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- indexes for frequent queries
create index if not exists ix_resumes_user on public.resumes(user_id, created_at desc);
create index if not exists ix_versions_user on public.resume_versions(user_id, updated_at desc);
create index if not exists ix_versions_resume on public.resume_versions(resume_id);
create index if not exists ix_analyses_user on public.resume_analyses(user_id, created_at desc);
create index if not exists ix_analyses_resume on public.resume_analyses(resume_id);
create index if not exists ix_jd_user on public.job_descriptions(user_id);
create index if not exists ix_matches_user on public.job_matches(user_id, created_at desc);
create index if not exists ix_naukri_user on public.naukri_profiles(user_id, created_at desc);
create index if not exists ix_docs_user on public.generated_documents(user_id, created_at desc);
create index if not exists ix_ai_user on public.ai_generations(user_id, created_at desc);
create index if not exists ix_orders_user on public.orders(user_id);
create index if not exists ix_payments_user on public.payments(user_id, created_at desc);
create index if not exists ix_credit_tx_user on public.credit_transactions(user_id, created_at desc);
create index if not exists ix_jobs_status on public.jobs(status, created_at);
create index if not exists ix_jobs_user on public.jobs(user_id);
create index if not exists ix_audit_created on public.audit_logs(created_at desc);

-- keep updated_at fresh
create or replace function public.touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;

do $$
declare t text;
begin
  foreach t in array array['profiles','resumes','resume_versions','resume_analyses','job_descriptions','job_matches','naukri_profiles','generated_documents','orders','payments','credit_wallets','subscriptions','user_entitlements','jobs']
  loop
    execute format('drop trigger if exists trg_touch on public.%I', t);
    execute format('create trigger trg_touch before update on public.%I for each row execute function public.touch_updated_at()', t);
  end loop;
end $$;

-- seed the default one-time credit packages (configurable later by an admin)
insert into public.pricing_plans (id,name,price_inr,credits,tier,expiry_days,sort_order,features) values
 ('free','Free',0,0,0,0,0,'["2 basic ATS analyses","Basic improvement suggestions","Limited resume storage","No premium downloads"]'),
 ('starter','Starter',49,5,1,365,1,'["5 premium AI operations","Detailed ATS analysis","Job matching","Limited optimized resume downloads (PDF)"]'),
 ('professional','Professional',149,20,2,365,2,'["20 premium AI operations","AI Resume Optimizer","Naukri Profile Generator","Premium templates","PDF and DOCX downloads"]'),
 ('premium','Premium',299,50,3,365,3,'["50 premium AI operations","All AI features","Advanced job matching","Resume version history","Premium document generation"]')
on conflict (id) do nothing;
