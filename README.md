# TNPSC Polity AI — RAG Tutor & Authentic PYQ Practice Platform

A production-ready, Retrieval-Augmented Generation (RAG) Indian Polity tutor and Previous Year Questions (PYQ) practice application built specifically for **TNPSC aspirants** (Group 1, Group 2, Group 2A, Group 4, and extensible to History, Geography, Economics, and General Science).

---

## Architecture Overview

1. **Frontend (`frontend/`)** — React 19 + TypeScript + Vite + Tailwind CSS
   - **Student AI Chatbot (`/`)**: ChatGPT-style interface with chat history, follow-up context, comparison tables, expandable textbook citations (Book, Edition, Chapter, Page #), and related authentic TNPSC PYQs.
   - **Interactive PYQ Practice Arena (`/practice`)**: Single-question drill & multi-question test modes filterable by Exam, Year, Subject, and Topic, with live scoring, verified answers, explanations, and completion summaries.
   - **Protected Admin Portal (`/admin/login`, `/admin`)**: Owner-only dashboard to upload/replace textbook editions, upload PYQ papers, monitor indexing status, reprocess or delete documents, and review/verify flagged PYQs.

2. **Backend (`backend/`)** — Python 3.12 + FastAPI + SQLAlchemy 2.0 + PyMuPDF + SlowAPI
   - **Backend-Enforced RBAC**: All `/api/admin/*` routes require a valid JWT for an `admin` account. There is no public admin registration.
   - **Modular AI Providers (`app/providers/`)**: Pluggable `LLMProvider` and `EmbeddingProvider` interfaces defaulting to **Google Gemini** (`gemini-2.5-flash` + `gemini-embedding-001`), easily swappable to OpenAI or local models via `.env`.
   - **Two Strictly Separated Knowledge Bases**:
     - **Textbook KB** (`documents`, `document_versions`, `document_chunks`): Versioned so uploading a new edition of M. Laxmikanth atomically deactivates old chunks without mixing editions.
     - **PYQ KB** (`question_papers`, `pyq_questions`, `question_options`, `question_answers`, `question_topics`, `question_sources`): Parses individual structured questions with deduplication, multi-subject classification, missing-key (`Answer not verified`) handling, and conflict flagging.
   - **Parallel Retrieval + Grounding Guard**: Queries Textbook vector search and PYQ hybrid (vector + full-text + metadata) search in parallel, sanitizes retrieved chunks against prompt injection, and refuses to hallucinate when context is missing.

3. **Database** — PostgreSQL 17 + `pgvector` (provisioned on Supabase project `tnpsc-polity-ai`, ref `iugrytqtszzbycluofwo`)
   - SQL migration script stored in `backend/app/db/migrations/001_initial_schema.sql`.
   - HNSW cosine indexes on both textbook chunks and PYQ embeddings, GIN full-text index on PYQs, and Row-Level Security enabled on all public tables.

---

## Quick Start

### 1. Configure Backend Environment

Copy `backend/.env.example` to `backend/.env` and fill in:
- `DATABASE_URL`: Your Supabase PostgreSQL connection string (from Supabase Dashboard → Project `tnpsc-polity-ai` → **Connect** → Session Pooler or Direct URI; use `postgresql+psycopg://...`).
- `GEMINI_API_KEY`: Your Google Gemini API key (free tier available at [Google AI Studio](https://aistudio.google.com/apikey)).
- `JWT_SECRET_KEY`: Any long random string.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: Your private owner login credentials.

### 2. Run the Backend API

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Health check: `http://127.0.0.1:8000/api/health`
Interactive API Docs: `http://127.0.0.1:8000/docs`

### 3. Run the Frontend

```powershell
cd frontend
npm.cmd run dev
```

Open `http://localhost:5173` in your browser!
- Student Chatbot: `http://localhost:5173/`
- PYQ Practice Arena: `http://localhost:5173/practice`
- Admin Dashboard: `http://localhost:5173/admin/login`

---

## Running Automated Tests & Evaluation

```powershell
backend\.venv\Scripts\pytest.exe backend\tests -v
```

Tests verify:
- Backend RBAC enforcement (401/403 on admin routes for students & anonymous users)
- Full PDF extraction → chapter-aware chunking → embedding → retrieval → exact citations
- Prompt-injection sanitization inside retrieved chunks
- Strict refusal when topics are not in uploaded study materials
- Edition replacement without mixing outdated chunks
- PYQ parsing, multi-subject classification, deduplication, missing-key & conflict flagging, parallel Textbook+PYQ retrieval, and practice test score calculation
- Representative Indian Polity evaluation dataset (`backend/tests/eval_dataset.json`)
