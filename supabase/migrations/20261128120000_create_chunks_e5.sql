create table public.chunks_e5 (
    id text primary key,
    embedding extensions.vector(384) not null,
    text text not null,
    metadata uuid not null unique references public.metadata (id)
);

alter table public.chunks_e5 enable row level security;
