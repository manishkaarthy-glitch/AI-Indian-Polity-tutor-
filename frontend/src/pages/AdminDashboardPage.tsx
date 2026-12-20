import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Edit3,
  FileText,
  Loader2,
  LogOut,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import { api } from "../api/client";
import { AppLayout } from "../components/layout/AppLayout";
import { useAuth } from "../context/AuthContext";
import type {
  AdminStats,
  DocumentItem,
  PYQQuestionDetail,
  QuestionPaper,
} from "../types/api";

const SUBJECT_OPTIONS = [
  "Indian Polity",
  "History",
  "Geography",
  "Economics",
  "General Science",
  "General Studies",
];

const POLITY_TOPICS = [
  "Constitution",
  "Preamble",
  "Fundamental Rights",
  "Fundamental Duties",
  "DPSP",
  "Parliament",
  "President",
  "Prime Minister",
  "Judiciary",
  "Constitutional Amendments",
  "Federalism",
  "Local Government",
  "Constitutional Bodies",
  "Uncategorized",
];

const EXAM_OPTIONS = [
  "TNPSC Group 1",
  "TNPSC Group 2",
  "TNPSC Group 2A",
  "TNPSC Group 4",
  "Other TNPSC Exam",
];

export const AdminDashboardPage: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState<"books" | "pyq_papers" | "pyq_review">("books");
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [papers, setPapers] = useState<QuestionPaper[]>([]);
  const [questions, setQuestions] = useState<PYQQuestionDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [bookFile, setBookFile] = useState<File | null>(null);
  const [bookTitle, setBookTitle] = useState("Indian Polity");
  const [bookAuthor, setBookAuthor] = useState("M. Laxmikanth");
  const [bookSubject, setBookSubject] = useState("Indian Polity");
  const [bookEdition, setBookEdition] = useState("8th Edition");
  const [targetDocId, setTargetDocId] = useState<string>("");
  const [uploadingBook, setUploadingBook] = useState(false);

  const [pyqFile, setPyqFile] = useState<File | null>(null);
  const [pyqTitle, setPyqTitle] = useState("TNPSC Group 1 Prelims");
  const [pyqExam, setPyqExam] = useState("TNPSC Group 1");
  const [pyqStage, setPyqStage] = useState("Prelims");
  const [pyqYear, setPyqYear] = useState(new Date().getFullYear() - 1);
  const [uploadingPyq, setUploadingPyq] = useState(false);

  const [statusFilter, setStatusFilter] = useState<string>("");
  const [searchFilter, setSearchFilter] = useState<string>("");
  const [editingQ, setEditingQ] = useState<PYQQuestionDetail | null>(null);
  const [editText, setEditText] = useState("");
  const [editCorrectOpt, setEditCorrectOpt] = useState("");
  const [editExplanation, setEditExplanation] = useState("");
  const [editSubject, setEditSubject] = useState("Indian Polity");
  const [editTopic, setEditTopic] = useState("Fundamental Rights");
  const [editStatus, setEditStatus] = useState<"verified" | "unverified" | "needs_review" | "conflict">("verified");
  const [savingEdit, setSavingEdit] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [s, docs, pprs, qs] = await Promise.all([
        api.getAdminStats(),
        api.listDocuments(),
        api.listPyqPapers(),
        api.listPyqQuestions({ verification_status: statusFilter, search: searchFilter }),
      ]);
      setStats(s);
      setDocuments(docs);
      setPapers(pprs);
      setQuestions(qs);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to load admin data.",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const refreshQuestions = async (st = statusFilter, q = searchFilter) => {
    try {
      const qs = await api.listPyqQuestions({ verification_status: st, search: q });
      setQuestions(qs);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to filter questions.",
      });
    }
  };

  const handleBookUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bookFile) {
      setBanner({ type: "error", text: "Please select a PDF file to upload." });
      return;
    }
    setUploadingBook(true);
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append("file", bookFile);
      fd.append("title", bookTitle);
      fd.append("author", bookAuthor);
      fd.append("subject", bookSubject);
      fd.append("version_label", bookEdition);
      if (targetDocId) fd.append("document_id", targetDocId);
      const created = await api.uploadDocument(fd);
      const st = created.active_version?.status;
      setBanner({
        type: st === "indexed" ? "success" : "error",
        text:
          st === "indexed"
            ? `Indexed "${created.title}" (${created.active_version?.version_label}) — ${created.active_version?.page_count} pages, ${created.active_version?.chunk_count} chunks.`
            : `Upload finished with status "${st}": ${created.active_version?.error_message || "check logs"}`,
      });
      setBookFile(null);
      setTargetDocId("");
      await loadAll();
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Textbook upload failed.",
      });
    } finally {
      setUploadingBook(false);
    }
  };

  const handlePyqUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pyqFile) {
      setBanner({ type: "error", text: "Please select a PYQ PDF file." });
      return;
    }
    setUploadingPyq(true);
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append("file", pyqFile);
      fd.append("title", pyqTitle);
      fd.append("exam_name", pyqExam);
      fd.append("exam_stage", pyqStage);
      fd.append("exam_year", String(pyqYear));
      const created = await api.uploadPyqPaper(fd);
      setBanner({
        type: created.status === "indexed" ? "success" : "error",
        text:
          created.status === "indexed"
            ? `Indexed "${created.title}" — ${created.total_questions} questions (${created.verified_questions} verified, ${created.flagged_questions} flagged).`
            : `PYQ extraction failed: ${created.error_message || "check PDF format"}`,
      });
      setPyqFile(null);
      await loadAll();
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof Error ? err.message : "PYQ upload failed.",
      });
    } finally {
      setUploadingPyq(false);
    }
  };

  const openEditor = (q: PYQQuestionDetail) => {
    setEditingQ(q);
    setEditText(q.question_text);
    setEditCorrectOpt(q.correct_option || "");
    setEditExplanation(q.explanation || "");
    setEditSubject(q.subject);
    setEditTopic(q.topic);
    setEditStatus(q.verification_status);
  };

  const handleSaveQuestionEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingQ) return;
    setSavingEdit(true);
    try {
      await api.updatePyqQuestion(editingQ.id, {
        question_text: editText,
        correct_option: editCorrectOpt || null,
        explanation: editExplanation || null,
        is_answer_verified: editStatus === "verified" && !!editCorrectOpt,
        subject: editSubject,
        topic: editTopic,
        verification_status: editStatus,
      });
      setEditingQ(null);
      setBanner({ type: "success", text: "PYQ record updated and re-indexed." });
      await loadAll();
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save PYQ changes.",
      });
    } finally {
      setSavingEdit(false);
    }
  };

  const statusBadge = (status: string) => {
    const map: Record<string, string> = {
      indexed: "bg-emerald-500/20 text-emerald-300",
      verified: "bg-emerald-500/20 text-emerald-300",
      processing: "bg-sky-500/20 text-sky-300",
      pending: "bg-white/10 text-slate-300",
      unverified: "bg-white/10 text-slate-300",
      needs_review: "bg-amber-500/20 text-amber-300",
      conflict: "bg-rose-500/20 text-rose-300",
      failed: "bg-rose-500/20 text-rose-300",
    };
    return (
      <span
        className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase ${
          map[status] || "bg-white/10 text-slate-300"
        }`}
      >
        {status.replace("_", " ")}
      </span>
    );
  };

  return (
    <AppLayout
      hideSearch
      customHeaderRight={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => navigate("/admin/observability")}
            className="inline-flex h-9 items-center gap-1.5 rounded-full bg-amber-500/20 px-3.5 text-xs font-bold text-amber-300 ring-1 ring-amber-500/40 hover:bg-amber-500/30"
          >
            Observability
          </button>
          <button
            type="button"
            onClick={() => {
              logout();
              navigate("/admin/login");
            }}
            className="inline-flex h-9 items-center gap-1.5 rounded-full bg-rose-600/80 px-3.5 text-xs font-bold text-white hover:bg-rose-600"
          >
            <LogOut className="h-3.5 w-3.5" /> Logout
          </button>
        </div>
      }
    >
      <div className="mx-auto w-full max-w-7xl px-3 py-5 sm:px-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-6 w-6 text-amber-400" />
            <div>
              <h1 className="text-xl font-extrabold text-white">
                Knowledge Base <span className="text-amber-300">Admin Console</span>
              </h1>
              <p className="text-xs text-slate-400">Signed in as {user?.email}</p>
            </div>
          </div>
        </div>

        {banner && (
          <div
            className={`mb-5 flex items-center justify-between rounded-xl border px-4 py-3 text-sm font-medium ${
              banner.type === "success"
                ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-200"
                : "border-rose-500/40 bg-rose-950/60 text-rose-200"
            }`}
          >
            <span>{banner.text}</span>
            <button type="button" onClick={() => setBanner(null)}>
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {stats && (
          <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="glass-card p-4">
              <div className="text-xs font-semibold text-slate-400">Uploaded Textbooks</div>
              <div className="mt-1 flex items-baseline justify-between">
                <span className="text-2xl font-extrabold text-white">{stats.total_documents}</span>
                <span className="text-xs font-semibold text-emerald-400">
                  {stats.indexed_documents} indexed
                </span>
              </div>
            </div>
            <div className="glass-card p-4">
              <div className="text-xs font-semibold text-slate-400">Active Textbook Chunks</div>
              <div className="mt-1 flex items-baseline justify-between">
                <span className="text-2xl font-extrabold text-indigo-300">
                  {stats.total_active_chunks}
                </span>
                <span className="text-xs font-semibold text-rose-400">
                  {stats.failed_documents} failed
                </span>
              </div>
            </div>
            <div className="glass-card p-4">
              <div className="text-xs font-semibold text-slate-400">PYQ Papers &amp; Records</div>
              <div className="mt-1 flex items-baseline justify-between">
                <span className="text-2xl font-extrabold text-amber-300">
                  {stats.total_pyq_questions}
                </span>
                <span className="text-xs font-semibold text-slate-300">
                  {stats.total_pyq_papers} papers
                </span>
              </div>
            </div>
            <div className="glass-card p-4">
              <div className="text-xs font-semibold text-slate-400">PYQ Verification</div>
              <div className="mt-1 flex items-baseline justify-between">
                <span className="text-2xl font-extrabold text-emerald-300">
                  {stats.verified_pyq_questions}
                </span>
                <span className="text-xs font-semibold text-amber-300">
                  {stats.flagged_pyq_questions} flagged
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Responsive Scrollable Tabs */}
        <div className="mb-6 flex gap-2 overflow-x-auto border-b border-white/10 pb-3 sm:flex-wrap">
          <button
            type="button"
            onClick={() => setTab("books")}
            className={`inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-xs font-bold transition sm:text-sm ${
              tab === "books"
                ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white shadow-md"
                : "border border-white/10 bg-white/5 text-slate-300 hover:bg-white/10"
            }`}
          >
            <BookOpen className="h-4 w-4" /> Textbook Knowledge Base
          </button>
          <button
            type="button"
            onClick={() => setTab("pyq_papers")}
            className={`inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-xs font-bold transition sm:text-sm ${
              tab === "pyq_papers"
                ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white shadow-md"
                : "border border-white/10 bg-white/5 text-slate-300 hover:bg-white/10"
            }`}
          >
            <FileText className="h-4 w-4" /> PYQ Question Papers
          </button>
          <button
            type="button"
            onClick={() => setTab("pyq_review")}
            className={`inline-flex shrink-0 items-center gap-2 rounded-full px-4 py-2 text-xs font-bold transition sm:text-sm ${
              tab === "pyq_review"
                ? "bg-gradient-to-r from-violet-600 to-indigo-600 text-white shadow-md"
                : "border border-white/10 bg-white/5 text-slate-300 hover:bg-white/10"
            }`}
          >
            <AlertTriangle className="h-4 w-4" /> PYQ Review ({questions.length})
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-20 text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-amber-400" /> Loading dashboard...
          </div>
        ) : tab === "books" ? (
          <div className="grid gap-6 lg:grid-cols-3">
            <form onSubmit={handleBookUpload} className="glass-card p-5">
              <h2 className="text-base font-bold text-white">Upload Textbook / New Edition</h2>
              <p className="mt-1 text-xs text-slate-400">
                New editions atomically deactivate older chunks so versions never mix.
              </p>

              <div className="mt-4 space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    Update Existing Book (Optional)
                  </label>
                  <select
                    value={targetDocId}
                    onChange={(e) => {
                      const val = e.target.value;
                      setTargetDocId(val);
                      const matched = documents.find((d) => d.id === val);
                      if (matched) {
                        setBookTitle(matched.title);
                        setBookAuthor(matched.author);
                        setBookSubject(matched.subject);
                      }
                    }}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  >
                    <option value="">+ Add as a New Book</option>
                    {documents.map((d) => (
                      <option key={d.id} value={d.id}>
                        New Edition of: {d.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">Title</label>
                  <input
                    required
                    value={bookTitle}
                    onChange={(e) => setBookTitle(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-300">Author</label>
                    <input
                      value={bookAuthor}
                      onChange={(e) => setBookAuthor(e.target.value)}
                      className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-300">
                      Edition
                    </label>
                    <input
                      required
                      value={bookEdition}
                      onChange={(e) => setBookEdition(e.target.value)}
                      className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">Subject</label>
                  <select
                    value={bookSubject}
                    onChange={(e) => setBookSubject(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  >
                    {SUBJECT_OPTIONS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    PDF File (Max 50 MB)
                  </label>
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => setBookFile(e.target.files?.[0] || null)}
                    className="w-full rounded-xl border border-dashed border-white/20 bg-[#0A0F29] p-2.5 text-xs text-slate-300"
                  />
                </div>

                <button
                  type="submit"
                  disabled={uploadingBook}
                  className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 px-4 py-2.5 text-sm font-extrabold text-slate-950 shadow-md hover:brightness-110 disabled:opacity-40"
                >
                  {uploadingBook ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Indexing PDF...
                    </>
                  ) : (
                    <>
                      <Upload className="h-4 w-4" /> Upload &amp; Index Textbook
                    </>
                  )}
                </button>
              </div>
            </form>

            <div className="glass-card p-5 lg:col-span-2">
              <h2 className="mb-4 text-base font-bold text-white">
                Managed Study Materials ({documents.length})
              </h2>
              {documents.length === 0 ? (
                <p className="py-10 text-center text-sm text-slate-400">
                  No textbooks uploaded yet. Upload M. Laxmikanth 8th Edition to power the RAG tutor.
                </p>
              ) : (
                <div className="space-y-3">
                  {documents.map((doc) => {
                    const active = doc.active_version;
                    return (
                      <div
                        key={doc.id}
                        className="rounded-xl border border-white/10 bg-white/[0.03] p-4"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex items-center gap-2">
                              <h3 className="text-sm font-bold text-white">{doc.title}</h3>
                              {active && statusBadge(active.status)}
                            </div>
                            <p className="mt-0.5 text-xs text-slate-400">
                              {doc.author} • {doc.subject} • Edition:{" "}
                              <strong className="text-amber-300">
                                {active?.version_label || "None"}
                              </strong>
                            </p>
                          </div>
                          <div className="flex gap-1.5">
                            {active && (
                              <button
                                type="button"
                                onClick={async () => {
                                  await api.reprocessDocumentVersion(doc.id, active.id);
                                  await loadAll();
                                }}
                                className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-white/10"
                              >
                                <RefreshCw className="h-3.5 w-3.5" /> Reprocess
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={async () => {
                                if (!confirm(`Delete "${doc.title}"?`)) return;
                                await api.deleteDocument(doc.id);
                                await loadAll();
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
                            >
                              <Trash2 className="h-3.5 w-3.5" /> Delete
                            </button>
                          </div>
                        </div>
                        {active && (
                          <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-400">
                            <span>Pages: {active.page_count}</span>
                            <span>Chunks: {active.chunk_count}</span>
                            <span>File: {active.file_name}</span>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        ) : tab === "pyq_papers" ? (
          <div className="grid gap-6 lg:grid-cols-3">
            <form onSubmit={handlePyqUpload} className="glass-card p-5">
              <h2 className="text-base font-bold text-white">Upload TNPSC PYQ Paper</h2>
              <p className="mt-1 text-xs text-slate-400">
                Extracts individual questions, options, answer keys, conflicts, and topics.
              </p>

              <div className="mt-4 space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    Paper Title
                  </label>
                  <input
                    required
                    value={pyqTitle}
                    onChange={(e) => setPyqTitle(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    Examination
                  </label>
                  <select
                    value={pyqExam}
                    onChange={(e) => setPyqExam(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  >
                    {EXAM_OPTIONS.map((ex) => (
                      <option key={ex} value={ex}>
                        {ex}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-300">Stage</label>
                    <select
                      value={pyqStage}
                      onChange={(e) => setPyqStage(e.target.value)}
                      className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                    >
                      <option value="Prelims">Prelims</option>
                      <option value="Mains">Mains</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-300">Year</label>
                    <input
                      type="number"
                      min={1990}
                      max={2035}
                      required
                      value={pyqYear}
                      onChange={(e) => setPyqYear(Number(e.target.value))}
                      className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                    />
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    PYQ PDF Document
                  </label>
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => setPyqFile(e.target.files?.[0] || null)}
                    className="w-full rounded-xl border border-dashed border-white/20 bg-[#0A0F29] p-2.5 text-xs text-slate-300"
                  />
                </div>
                <button
                  type="submit"
                  disabled={uploadingPyq}
                  className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-4 py-2.5 text-sm font-extrabold text-slate-950 shadow-md hover:brightness-110 disabled:opacity-40"
                >
                  {uploadingPyq ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Extracting PYQs...
                    </>
                  ) : (
                    <>
                      <Upload className="h-4 w-4" /> Upload &amp; Extract PYQs
                    </>
                  )}
                </button>
              </div>
            </form>

            <div className="glass-card p-5 lg:col-span-2">
              <h2 className="mb-4 text-base font-bold text-white">
                Uploaded Question Papers ({papers.length})
              </h2>
              {papers.length === 0 ? (
                <p className="py-10 text-center text-sm text-slate-400">
                  No PYQ papers uploaded yet.
                </p>
              ) : (
                <div className="space-y-3">
                  {papers.map((paper) => (
                    <div
                      key={paper.id}
                      className="rounded-xl border border-white/10 bg-white/[0.03] p-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="text-sm font-bold text-white">{paper.title}</h3>
                            {statusBadge(paper.status)}
                          </div>
                          <p className="mt-0.5 text-xs text-slate-400">
                            {paper.exam_name} ({paper.exam_stage}) • {paper.exam_year} •{" "}
                            {paper.page_count} pages
                          </p>
                        </div>
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              await api.reprocessPyqPaper(paper.id);
                              await loadAll();
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-white/10"
                          >
                            <RefreshCw className="h-3.5 w-3.5" /> Reprocess
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              if (!confirm(`Delete "${paper.title}"?`)) return;
                              await api.deletePyqPaper(paper.id);
                              await loadAll();
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Delete
                          </button>
                        </div>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-300">
                        <span>Questions: {paper.total_questions}</span>
                        <span className="text-emerald-300">Verified: {paper.verified_questions}</span>
                        <span className="text-amber-300">Flagged: {paper.flagged_questions}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="glass-card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-bold text-white">
                PYQ Records &amp; Verification Queue
              </h2>
              <div className="flex flex-wrap gap-2">
                <select
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    refreshQuestions(e.target.value, searchFilter);
                  }}
                  className="rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-1.5 text-xs font-semibold text-white"
                >
                  <option value="">All Statuses</option>
                  <option value="conflict">Conflict</option>
                  <option value="needs_review">Needs Review</option>
                  <option value="unverified">Unverified</option>
                  <option value="verified">Verified</option>
                </select>
                <input
                  value={searchFilter}
                  onChange={(e) => {
                    setSearchFilter(e.target.value);
                    refreshQuestions(statusFilter, e.target.value);
                  }}
                  placeholder="Search question text..."
                  className="rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
                />
              </div>
            </div>

            {questions.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-400">
                No PYQ records match this filter.
              </p>
            ) : (
              <div className="space-y-3">
                {questions.map((q) => (
                  <div
                    key={q.id}
                    className="rounded-xl border border-white/10 bg-white/[0.03] p-4"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        {statusBadge(q.verification_status)}
                        <span className="font-bold text-amber-300">
                          {q.exam_name} {q.exam_year} • Q.{q.question_number}
                        </span>
                        <span className="rounded bg-white/10 px-2 py-0.5 text-slate-300">
                          {q.subject} › {q.topic}
                        </span>
                      </div>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEditor(q)}
                          className="inline-flex items-center gap-1 rounded-lg bg-indigo-500/20 px-2.5 py-1 text-xs font-semibold text-indigo-200 hover:bg-indigo-500/35"
                        >
                          <Edit3 className="h-3.5 w-3.5" /> Review / Edit
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            if (!confirm("Delete this PYQ?")) return;
                            await api.deletePyqQuestion(q.id);
                            await loadAll();
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 px-2.5 py-1 text-xs font-semibold text-rose-300 hover:bg-rose-500/30"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    <p className="text-sm font-medium text-white">{q.question_text}</p>
                    <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400">
                      <span>
                        Key: <strong className="text-slate-200">{q.answer_display}</strong>
                      </span>
                      {q.original_page_number && <span>Page {q.original_page_number}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Modal */}
      {editingQ && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleSaveQuestionEdit}
            className="glass-card max-h-[90vh] w-full max-w-2xl overflow-y-auto p-6"
          >
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-bold text-white">
                Verify &amp; Edit PYQ — {editingQ.exam_name} {editingQ.exam_year} (Q.
                {editingQ.question_number})
              </h3>
              <button type="button" onClick={() => setEditingQ(null)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-300">
                  Question Text
                </label>
                <textarea
                  rows={3}
                  required
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">
                    Correct Option
                  </label>
                  <select
                    value={editCorrectOpt}
                    onChange={(e) => setEditCorrectOpt(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  >
                    <option value="">Not Verified</option>
                    {["A", "B", "C", "D", "E"].map((opt) => (
                      <option key={opt} value={opt}>
                        Option ({opt})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">Subject</label>
                  <select
                    value={editSubject}
                    onChange={(e) => setEditSubject(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  >
                    {SUBJECT_OPTIONS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-300">Topic</label>
                  <input
                    list="polity-topic-suggestions"
                    value={editTopic}
                    onChange={(e) => setEditTopic(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                  />
                  <datalist id="polity-topic-suggestions">
                    {POLITY_TOPICS.map((t) => (
                      <option key={t} value={t} />
                    ))}
                  </datalist>
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-300">Status</label>
                <select
                  value={editStatus}
                  onChange={(e) =>
                    setEditStatus(
                      e.target.value as "verified" | "unverified" | "needs_review" | "conflict"
                    )
                  }
                  className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                >
                  <option value="verified">Verified</option>
                  <option value="unverified">Unverified</option>
                  <option value="needs_review">Needs Review</option>
                  <option value="conflict">Conflict</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-300">
                  Explanation
                </label>
                <textarea
                  rows={3}
                  value={editExplanation}
                  onChange={(e) => setEditExplanation(e.target.value)}
                  className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm text-white"
                />
              </div>
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingQ(null)}
                className="rounded-full border border-white/15 px-4 py-2 text-xs font-semibold text-slate-300"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingEdit}
                className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500 px-5 py-2 text-xs font-extrabold text-slate-950 hover:brightness-110 disabled:opacity-40"
              >
                {savingEdit ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                Save &amp; Verify
              </button>
            </div>
          </form>
        </div>
      )}
    </AppLayout>
  );
};
