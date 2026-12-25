-- Run this file in Supabase SQL Editor.
-- The automation uses the service-role key only in GitHub Actions secrets.
-- Streamlit must also be protected with DASHBOARD_PASSWORD.

create table if not exists public.linkedin_posts (
  slug text primary key,
  title text not null,
  source_url text,
  post_text text not null default '',
  quality_score integer,
  quality_approved boolean not null default false,
  quality_review jsonb not null default '{}'::jsonb,
  image_url text,
  status text not null default 'draft' check (status in ('draft','published')),
  post_urn text,
  published_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists linkedin_posts_published_at_idx
  on public.linkedin_posts (published_at desc);
create index if not exists linkedin_posts_status_idx
  on public.linkedin_posts (status);

create table if not exists public.linkedin_manual_metrics (
  id bigint generated always as identity primary key,
  post_slug text not null references public.linkedin_posts(slug) on delete cascade,
  impressions bigint not null default 0 check (impressions >= 0),
  members_reached bigint not null default 0 check (members_reached >= 0),
  reactions bigint not null default 0 check (reactions >= 0),
  comments bigint not null default 0 check (comments >= 0),
  reposts bigint not null default 0 check (reposts >= 0),
  source text not null default 'manual_linkedin_analytics_entry'
    check (source = 'manual_linkedin_analytics_entry'),
  notes text not null default '',
  recorded_at timestamptz not null default now()
);

create index if not exists linkedin_manual_metrics_post_idx
  on public.linkedin_manual_metrics (post_slug, recorded_at desc);

-- No public/anon access. Service-role key is used only by trusted server-side code.
alter table public.linkedin_posts enable row level security;
alter table public.linkedin_manual_metrics enable row level security;

revoke all on public.linkedin_posts from anon, authenticated;
revoke all on public.linkedin_manual_metrics from anon, authenticated;

-- Create a private dashboard login password in Streamlit secrets.
-- Create the Storage bucket separately as PRIVATE if you prefer authenticated
-- signed URLs. This implementation expects a PUBLIC bucket named linkedin-assets
-- so images can render in Streamlit; do not upload sensitive content there.

-- Public image bucket for generated post artwork. The dashboard password protects
-- dashboard records; image URLs are public, so only use this for public post art.
insert into storage.buckets (id, name, public)
values ('linkedin-assets', 'linkedin-assets', true)
on conflict (id) do update set public = true;

-- Explicit Data API grants required by newer Supabase projects.
grant usage on schema public to service_role;
grant select, insert, update, delete on table public.linkedin_posts to service_role;
grant select, insert, update, delete on table public.linkedin_manual_metrics to service_role;
grant usage, select on all sequences in schema public to service_role;
