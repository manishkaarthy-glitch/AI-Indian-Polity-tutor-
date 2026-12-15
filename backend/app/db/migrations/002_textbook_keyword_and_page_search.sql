-- =============================================================================
-- Migration 002: Full-Text Keyword Search (GIN) & Fast Exact Page Lookup
-- =============================================================================

ALTER TABLE public.document_chunks
    ADD COLUMN IF NOT EXISTS search_tsv TSVECTOR
    GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(chapter_name, '') || ' ' || coalesce(content, ''))
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_document_chunks_search_tsv
    ON public.document_chunks USING gin (search_tsv);

CREATE INDEX IF NOT EXISTS idx_document_chunks_version_page
    ON public.document_chunks (version_id, page_start, page_end, chunk_index);
