-- =============================================================================
-- TNPSC Polity AI — Initial PostgreSQL + pgvector Schema
-- Covers Prompt 1 (Core Textbook RAG + RBAC + Chat) and Prompt 2 (PYQ KB + Practice)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;

-- -----------------------------------------------------------------------------
-- 1. USERS & ROLE-BASED ACCESS CONTROL
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'student')),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_users_role ON public.users (role);

-- -----------------------------------------------------------------------------
-- 2. TEXTBOOK KNOWLEDGE BASE (Strictly Separate from PYQ KB)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT 'M. Laxmikanth',
    subject TEXT NOT NULL DEFAULT 'Indian Polity',
    description TEXT,
    active_version_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_documents_subject ON public.documents (subject);

CREATE TABLE IF NOT EXISTS public.document_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    version_label TEXT NOT NULL,
    file_name TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    file_hash TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'indexed', 'failed')),
    error_message TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    uploaded_by UUID REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_document_versions_document_id ON public.document_versions (document_id);
CREATE INDEX IF NOT EXISTS idx_document_versions_status ON public.document_versions (status);
CREATE INDEX IF NOT EXISTS idx_document_versions_uploaded_by ON public.document_versions (uploaded_by);
CREATE UNIQUE INDEX IF NOT EXISTS uq_document_versions_active_per_doc
    ON public.document_versions (document_id)
    WHERE is_active = true;

ALTER TABLE public.documents
    DROP CONSTRAINT IF EXISTS fk_documents_active_version;
ALTER TABLE public.documents
    ADD CONSTRAINT fk_documents_active_version
    FOREIGN KEY (active_version_id) REFERENCES public.document_versions(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS public.document_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    version_id UUID NOT NULL REFERENCES public.document_versions(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    chapter_name TEXT,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    embedding extensions.vector(768),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_document_chunks_document_id ON public.document_chunks (document_id);
CREATE INDEX IF NOT EXISTS idx_document_chunks_version_id ON public.document_chunks (version_id);
CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw
    ON public.document_chunks
    USING hnsw (embedding extensions.vector_cosine_ops);

-- -----------------------------------------------------------------------------
-- 3. CHAT SESSIONS, MESSAGES & PROVENANCE CITATIONS
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.chat_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_id TEXT NOT NULL,
    user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    title TEXT NOT NULL DEFAULT 'New Polity Chat',
    subject_filter TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chat_sessions_client_id ON public.chat_sessions (client_id);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_id ON public.chat_sessions (user_id);

CREATE TABLE IF NOT EXISTS public.chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    structured_payload JSONB,
    related_pyq_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session_id ON public.chat_messages (session_id, created_at);

CREATE TABLE IF NOT EXISTS public.message_source_references (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES public.chat_messages(id) ON DELETE CASCADE,
    document_id UUID REFERENCES public.documents(id) ON DELETE SET NULL,
    version_id UUID REFERENCES public.document_versions(id) ON DELETE SET NULL,
    chunk_id UUID REFERENCES public.document_chunks(id) ON DELETE SET NULL,
    book_name TEXT NOT NULL,
    edition TEXT,
    chapter_name TEXT,
    page_number INTEGER,
    excerpt TEXT,
    relevance_score DOUBLE PRECISION
);

CREATE INDEX IF NOT EXISTS idx_msg_refs_message_id ON public.message_source_references (message_id);
CREATE INDEX IF NOT EXISTS idx_msg_refs_document_id ON public.message_source_references (document_id);
CREATE INDEX IF NOT EXISTS idx_msg_refs_version_id ON public.message_source_references (version_id);
CREATE INDEX IF NOT EXISTS idx_msg_refs_chunk_id ON public.message_source_references (chunk_id);

-- -----------------------------------------------------------------------------
-- 4. PREVIOUS YEAR QUESTIONS (PYQ) KNOWLEDGE BASE (Dedicated & Separate)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.question_papers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    exam_name TEXT NOT NULL DEFAULT 'TNPSC Group 1',
    exam_stage TEXT NOT NULL DEFAULT 'Prelims',
    exam_year INTEGER NOT NULL,
    file_name TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    file_hash TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    total_questions INTEGER NOT NULL DEFAULT 0,
    verified_questions INTEGER NOT NULL DEFAULT 0,
    flagged_questions INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'indexed', 'failed')),
    error_message TEXT,
    uploaded_by UUID REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_question_papers_exam ON public.question_papers (exam_name, exam_year);
CREATE INDEX IF NOT EXISTS idx_question_papers_uploaded_by ON public.question_papers (uploaded_by);

CREATE TABLE IF NOT EXISTS public.pyq_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_paper_id UUID NOT NULL REFERENCES public.question_papers(id) ON DELETE CASCADE,
    exam_name TEXT NOT NULL,
    exam_stage TEXT NOT NULL,
    exam_year INTEGER NOT NULL,
    question_number TEXT NOT NULL,
    question_text TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'unverified', 'needs_review', 'conflict')),
    review_notes TEXT,
    is_authentic_pyq BOOLEAN NOT NULL DEFAULT true,
    embedding extensions.vector(768),
    search_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', coalesce(question_text, ''))) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_pyq_dedupe UNIQUE (exam_name, exam_stage, exam_year, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_pyq_questions_paper_id ON public.pyq_questions (question_paper_id);
CREATE INDEX IF NOT EXISTS idx_pyq_questions_exam_year ON public.pyq_questions (exam_name, exam_year);
CREATE INDEX IF NOT EXISTS idx_pyq_questions_status ON public.pyq_questions (verification_status);
CREATE INDEX IF NOT EXISTS idx_pyq_questions_tsv ON public.pyq_questions USING gin (search_tsv);
CREATE INDEX IF NOT EXISTS idx_pyq_questions_embedding_hnsw
    ON public.pyq_questions
    USING hnsw (embedding extensions.vector_cosine_ops);

CREATE TABLE IF NOT EXISTS public.question_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id UUID NOT NULL REFERENCES public.pyq_questions(id) ON DELETE CASCADE,
    option_label TEXT NOT NULL,
    option_text TEXT NOT NULL,
    option_order INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_question_option_label UNIQUE (question_id, option_label)
);

CREATE INDEX IF NOT EXISTS idx_question_options_question_id ON public.question_options (question_id);

CREATE TABLE IF NOT EXISTS public.question_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id UUID NOT NULL UNIQUE REFERENCES public.pyq_questions(id) ON DELETE CASCADE,
    correct_option TEXT,
    explanation TEXT,
    answer_source TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT false,
    has_conflict BOOLEAN NOT NULL DEFAULT false,
    conflict_details TEXT,
    verified_by UUID REFERENCES public.users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_question_answers_verified_by ON public.question_answers (verified_by);

CREATE TABLE IF NOT EXISTS public.question_topics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id UUID NOT NULL UNIQUE REFERENCES public.pyq_questions(id) ON DELETE CASCADE,
    subject TEXT NOT NULL DEFAULT 'General Studies',
    topic TEXT NOT NULL DEFAULT 'Uncategorized',
    subtopic TEXT,
    confidence DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    is_admin_verified BOOLEAN NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS idx_question_topics_subject_topic ON public.question_topics (subject, topic);

CREATE TABLE IF NOT EXISTS public.question_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id UUID NOT NULL UNIQUE REFERENCES public.pyq_questions(id) ON DELETE CASCADE,
    question_paper_id UUID NOT NULL REFERENCES public.question_papers(id) ON DELETE CASCADE,
    source_document_name TEXT NOT NULL,
    original_page_number INTEGER,
    question_number TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_question_sources_paper_id ON public.question_sources (question_paper_id);

-- -----------------------------------------------------------------------------
-- 5. INTERACTIVE PRACTICE TESTS & STUDENT ATTEMPTS
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.student_test_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_id TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('single_practice', 'multi_test')),
    title TEXT NOT NULL,
    filter_criteria JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_questions INTEGER NOT NULL DEFAULT 0,
    answered_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    score_percentage DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'completed')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_student_test_attempts_client_id ON public.student_test_attempts (client_id);

CREATE TABLE IF NOT EXISTS public.student_test_responses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL REFERENCES public.student_test_attempts(id) ON DELETE CASCADE,
    question_id UUID NOT NULL REFERENCES public.pyq_questions(id) ON DELETE CASCADE,
    question_order INTEGER NOT NULL DEFAULT 0,
    selected_option TEXT,
    is_correct BOOLEAN,
    answered_at TIMESTAMPTZ,
    CONSTRAINT uq_attempt_question UNIQUE (attempt_id, question_id)
);

CREATE INDEX IF NOT EXISTS idx_student_test_responses_attempt_id ON public.student_test_responses (attempt_id);
CREATE INDEX IF NOT EXISTS idx_student_test_responses_question_id ON public.student_test_responses (question_id);

-- -----------------------------------------------------------------------------
-- 6. SECURITY HARDENING: ENABLE RLS ON ALL PUBLIC TABLES
-- Backend connects directly via privileged Postgres role; PostgREST anon/auth
-- clients have zero direct access to tables.
-- -----------------------------------------------------------------------------
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.message_source_references ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.question_papers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pyq_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.question_options ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.question_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.question_topics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.question_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_test_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_test_responses ENABLE ROW LEVEL SECURITY;
