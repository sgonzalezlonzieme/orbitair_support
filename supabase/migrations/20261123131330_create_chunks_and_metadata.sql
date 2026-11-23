create extension if not exists vector with schema extensions;

create table public.metadata (
    id uuid primary key default gen_random_uuid(),
    document_id text not null,
    chunk_index integer not null check (chunk_index >= 0),
    section text,
    chunking_strategy text not null,
    embedding_provider text not null,
    embedding_model text not null,
    embedding_model_version text
);

create index metadata_document_chunk_idx
    on public.metadata (document_id, chunk_index);

create table public.chunks (
    id text primary key,
    embedding extensions.vector(1536) not null,
    text text not null,
    metadata uuid not null unique references public.metadata (id)
);

alter table public.metadata enable row level security;
alter table public.chunks enable row level security;
