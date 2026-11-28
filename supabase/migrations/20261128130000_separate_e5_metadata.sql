-- Serialize with corpus indexing while moving the metadata referenced by E5.
select pg_advisory_xact_lock(510024195);

create table public.metadata_e5 (
    like public.metadata including defaults including constraints
);

alter table public.metadata_e5 add primary key (id);
create index metadata_e5_document_chunk_idx
    on public.metadata_e5 (document_id, chunk_index);
alter table public.metadata_e5 enable row level security;

insert into public.metadata_e5 (
    id, document_id, chunk_index, section, chunking_strategy,
    embedding_provider, embedding_model, embedding_model_version, active
)
select m.id, m.document_id, m.chunk_index, m.section, m.chunking_strategy,
       m.embedding_provider, m.embedding_model, m.embedding_model_version, m.active
from public.metadata m
join public.chunks_e5 c on c.metadata = m.id;

alter table public.chunks_e5
    drop constraint chunks_e5_metadata_fkey,
    add constraint chunks_e5_metadata_fkey
        foreign key (metadata) references public.metadata_e5 (id);

delete from public.metadata m
using public.metadata_e5 e
where e.id = m.id;
