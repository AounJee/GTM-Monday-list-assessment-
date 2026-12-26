-- Monday List: tables for the signal pipeline (B1 and B2).
-- Run this once in the Supabase SQL editor. It is safe to run again.
--
-- Every table carries agency_id, so many agencies can share one database.
-- Row level security is on with no public policies: only the secret key,
-- used by the pipeline and the review page's server, can read or write.

create table if not exists agencies (
  id uuid primary key default gen_random_uuid(),
  name text not null unique,
  created_at timestamptz not null default now()
);

-- Clients the agency must not contact for 12 months after the last fee.
create table if not exists protected_clients (
  id uuid primary key default gen_random_uuid(),
  agency_id uuid not null references agencies(id),
  company_name text not null,
  last_fee_date date not null,          -- last day of the month when only a month is known
  date_confirmed boolean not null default true,
  unique (agency_id, company_name)
);

create table if not exists companies (
  id uuid primary key default gen_random_uuid(),
  agency_id uuid not null references agencies(id),
  name text not null,
  sector text not null,
  hq text not null,
  ats text not null check (ats in ('ashby', 'greenhouse', 'lever')),
  slug text not null,
  unique (agency_id, ats, slug)
);

-- One row per job posting. A posting that disappears is marked closed, never deleted.
create table if not exists postings (
  id uuid primary key default gen_random_uuid(),
  agency_id uuid not null references agencies(id),
  company_id uuid not null references companies(id),
  source_id text not null,              -- the job board's own id for the posting
  title text not null,
  location text not null default '',
  team text not null default '',
  url text not null default '',
  posted_at timestamptz,
  content_hash text not null,           -- hash of the fields the classifier sees
  status text not null default 'open' check (status in ('open', 'closed')),
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  closed_at timestamptz,
  unique (company_id, source_id)
);

-- One row per posting and content hash, so a posting is paid for once
-- and classified again only if its title, location or team changes.
create table if not exists classifications (
  posting_id uuid not null references postings(id),
  agency_id uuid not null references agencies(id),
  content_hash text not null,
  method text not null check (method in ('keyword', 'model')),
  is_placeable boolean not null,        -- a Senior or Staff ML or Data Engineer, before geography
  role_family text not null default '', -- ml_engineer, data_engineer or other
  level text not null default '',
  reason text not null default '',
  model text not null default '',
  input_tokens int not null default 0,
  output_tokens int not null default 0,
  created_at timestamptz not null default now(),
  primary key (posting_id, content_hash)
);

-- Added after the first version of this file; harmless if the column is already there.
alter table classifications add column if not exists level text not null default '';

-- One row per company per week: its list, its signal and, for the top 20,
-- the contact and first message. Written by the pipeline.
create table if not exists accounts (
  id uuid primary key default gen_random_uuid(),
  agency_id uuid not null references agencies(id),
  company_id uuid not null references companies(id),
  week_start date not null,             -- the Monday the list is delivered
  list text not null check (list in ('open_role', 'other_signal', 'no_signal')),
  signal text not null default '',
  signal_date date,
  source_url text not null default '',
  open_roles int not null default 0,
  protected_until date,                 -- set while a protected client is off limits
  rank int,                             -- 1 to 20 for the top accounts, otherwise empty
  score numeric,
  score_reason text not null default '',
  contact_name text not null default '',
  contact_title text not null default '',
  contact_reason text not null default '',
  check_first text not null default '',
  message text not null default '',
  message_hash text not null default '',
  updated_at timestamptz not null default now(),
  unique (agency_id, company_id, week_start)
);

-- The owner's decisions on the review page. The pipeline never writes here,
-- so a run cannot change a decision, a comment or a rewrite.
-- message_hash records the message the owner was looking at, so the page can
-- show when the message has changed since.
create table if not exists decisions (
  id uuid primary key default gen_random_uuid(),
  agency_id uuid not null references agencies(id),
  account_id uuid not null references accounts(id),
  action text not null check (action in ('approve', 'send_back', 'rewrite')),
  comment text not null default '',
  rewrite text not null default '',
  message_hash text not null,
  decided_by text not null,
  decided_at timestamptz not null default now()
);

alter table agencies enable row level security;
alter table protected_clients enable row level security;
alter table companies enable row level security;
alter table postings enable row level security;
alter table classifications enable row level security;
alter table accounts enable row level security;
alter table decisions enable row level security;

-- Let the secret key (the service_role) use the tables through the API.
-- Nothing is granted to the public roles, so the publishable key cannot read them.
grant usage on schema public to service_role;
grant select, insert, update, delete
  on agencies, protected_clients, companies, postings, classifications, accounts, decisions
  to service_role;

-- Northbeam Talent and its protected clients, from the launch brief.
insert into agencies (name) values ('Northbeam Talent') on conflict (name) do nothing;

insert into protected_clients (agency_id, company_name, last_fee_date, date_confirmed)
select a.id, v.company_name, v.last_fee_date, v.date_confirmed
from agencies a,
     (values ('Orbit Freight', date '2026-03-31', true),
             ('Copperline',    date '2026-06-30', false),  -- Alex still has to confirm this date
             ('Halden Bank',   date '2025-09-30', true)) as v(company_name, last_fee_date, date_confirmed)
where a.name = 'Northbeam Talent'
on conflict (agency_id, company_name) do nothing;
