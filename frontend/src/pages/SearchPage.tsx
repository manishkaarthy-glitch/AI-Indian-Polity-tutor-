import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  BookMarked,
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  FileSearch,
  Hash,
  Layers,
  Loader2,
  Search,
  Sparkles,
} from "lucide-react";

import { api } from "../api/client";
import { AppLayout } from "../components/layout/AppLayout";
import type { ChapterSummary, KeywordHit, PageContent } from "../types/api";

type ActiveTab = "keywords" | "page" | "chapters";

const SAMPLE_KEYWORDS = [
  "Article 32",
  "Basic Structure",
  "Regulating Act of 1773",
  "Money Bill",
  "Sarkaria Commission",
  "Preamble",
  "Article 368",
  "Anti-Defection Law",
];

const QUICK_PAGES = [
  { page: 25, label: "p.25 Historical Background" },
  { page: 85, label: "p.85 Preamble" },
  { page: 127, label: "p.127 Fundamental Rights" },
  { page: 174, label: "p.174 DPSP" },
  { page: 198, label: "p.198 Basic Structure" },
  { page: 276, label: "p.276 President" },
];

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function renderHighlightedText(text: string, terms: string[], rawQuery: string): React.ReactNode {
  const candidates = Array.from(
    new Set(
      [rawQuery.trim(), ...terms]
        .map((t) => t.trim())
        .filter((t) => t.length >= 2)
    )
  ).sort((a, b) => b.length - a.length);

  if (candidates.length === 0) return text;
  const pattern = new RegExp(`(${candidates.map(escapeRegExp).join("|")})`, "gi");
  const parts = text.split(pattern);

  return parts.map((part, idx) => {
    const isMatch = candidates.some((c) => c.toLowerCase() === part.toLowerCase());
    if (isMatch) {
      return (
        <mark
          key={idx}
          className="rounded bg-amber-400/25 px-1 py-0.5 font-semibold text-amber-200 ring-1 ring-amber-400/40"
        >
          {part}
        </mark>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const SearchPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialTab = (searchParams.get("tab") as ActiveTab) || "keywords";
  const [activeTab, setActiveTab] = useState<ActiveTab>(
    ["keywords", "page", "chapters"].includes(initialTab) ? initialTab : "keywords"
  );

  // Keyword Search State
  const [keywordInput, setKeywordInput] = useState(searchParams.get("q") || "");
  const [pageFrom, setPageFrom] = useState("");
  const [pageTo, setPageTo] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [lastQuery, setLastQuery] = useState("");
  const [totalHits, setTotalHits] = useState(0);
  const [hits, setHits] = useState<KeywordHit[]>([]);
  const [expandedChunks, setExpandedChunks] = useState<Record<string, boolean>>({});

  // Page Reader State
  const initialPage = Number(searchParams.get("page")) || 127;
  const [pageInput, setPageInput] = useState(String(initialPage));
  const [loadingPage, setLoadingPage] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);
  const [pageData, setPageData] = useState<PageContent | null>(null);
  const [copiedPage, setCopiedPage] = useState(false);

  // Chapters Index State
  const [chapters, setChapters] = useState<ChapterSummary[]>([]);
  const [loadingChapters, setLoadingChapters] = useState(false);
  const [chaptersError, setChaptersError] = useState<string | null>(null);
  const [chapterFilter, setChapterFilter] = useState("");

  const switchTab = (tab: ActiveTab, extraParams?: Record<string, string>) => {
    setActiveTab(tab);
    const next = new URLSearchParams(searchParams);
    next.set("tab", tab);
    if (extraParams) {
      Object.entries(extraParams).forEach(([k, v]) => {
        if (v) next.set(k, v);
        else next.delete(k);
      });
    }
    setSearchParams(next, { replace: true });
  };

  const runKeywordSearch = async (queryOverride?: string) => {
    const q = (queryOverride ?? keywordInput).trim();
    if (q.length < 2) {
      setSearchError("Please enter at least 2 characters to search.");
      return;
    }
    setKeywordInput(q);
    setSearching(true);
    setSearchError(null);
    setExpandedChunks({});

    const next = new URLSearchParams(searchParams);
    next.set("tab", "keywords");
    next.set("q", q);
    setSearchParams(next, { replace: true });

    try {
      const fromNum = pageFrom.trim() ? Number(pageFrom) : null;
      const toNum = pageTo.trim() ? Number(pageTo) : null;
      const res = await api.searchKeywords({
        q,
        page_from: fromNum && fromNum >= 1 ? fromNum : null,
        page_to: toNum && toNum >= 1 ? toNum : null,
        limit: 25,
      });
      setLastQuery(res.query);
      setTotalHits(res.total_hits);
      setHits(res.results);
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Keyword search failed.");
    } finally {
      setSearching(false);
    }
  };

  const loadBookPage = async (pageNum: number) => {
    if (!Number.isFinite(pageNum) || pageNum < 1 || pageNum > 5000) {
      setPageError("Please enter a valid page number between 1 and 5000.");
      return;
    }
    setPageInput(String(pageNum));
    setLoadingPage(true);
    setPageError(null);
    setCopiedPage(false);

    const next = new URLSearchParams(searchParams);
    next.set("tab", "page");
    next.set("page", String(pageNum));
    setSearchParams(next, { replace: true });

    try {
      const data = await api.getBookPage(pageNum);
      setPageData(data);
    } catch (err) {
      setPageError(err instanceof Error ? err.message : "Could not load that textbook page.");
    } finally {
      setLoadingPage(false);
    }
  };

  const loadChapters = async () => {
    if (chapters.length > 0 || loadingChapters) return;
    setLoadingChapters(true);
    setChaptersError(null);
    try {
      const list = await api.listChapters();
      setChapters(list);
    } catch (err) {
      setChaptersError(err instanceof Error ? err.message : "Could not load chapters.");
    } finally {
      setLoadingChapters(false);
    }
  };

  // Sync URL query params on mount or direct navigation (e.g. from CitationCard or Global Search)
  useEffect(() => {
    const tabParam = (searchParams.get("tab") as ActiveTab) || "keywords";
    const qParam = searchParams.get("q");
    const pageParam = searchParams.get("page");

    if (tabParam === "page") {
      setActiveTab("page");
      const num = Number(pageParam) || 127;
      if (!pageData || pageData.page_number !== num) {
        loadBookPage(num);
      }
    } else if (tabParam === "chapters") {
      setActiveTab("chapters");
      loadChapters();
    } else {
      setActiveTab("keywords");
      if (qParam && qParam !== lastQuery) {
        setKeywordInput(qParam);
        runKeywordSearch(qParam);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams.get("tab"), searchParams.get("q"), searchParams.get("page")]);

  // Preload chapters when switching to chapters tab
  useEffect(() => {
    if (activeTab === "chapters") {
      loadChapters();
    } else if (activeTab === "page" && !pageData && !loadingPage) {
      loadBookPage(Number(pageInput) || 127);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab]);

  const filteredChapters = useMemo(() => {
    const q = chapterFilter.trim().toLowerCase();
    if (!q) return chapters;
    return chapters.filter(
      (c) =>
        c.chapter_name.toLowerCase().includes(q) ||
        String(c.page_start).includes(q) ||
        String(c.page_end).includes(q)
    );
  }, [chapters, chapterFilter]);

  const handleExplainPage = (pageNum: number) => {
    navigate("/chat", {
      state: {
        initialQuery: `Explain page ${pageNum} of Laxmikanth Indian Polity completely.`,
      },
    });
  };

  const handleExplainHit = (hit: KeywordHit) => {
    const label = hit.chapter_name ? `${hit.chapter_name}, Page ${hit.page_start}` : `Page ${hit.page_start}`;
    navigate("/chat", {
      state: {
        initialQuery: `Explain "${lastQuery || keywordInput}" from ${label} in Laxmikanth Indian Polity completely.`,
      },
    });
  };

  const handleExplainChapter = (chapter: ChapterSummary) => {
    navigate("/chat", {
      state: {
        initialQuery: `Explain ${chapter.chapter_name} from Laxmikanth Indian Polity with key TNPSC points.`,
      },
    });
  };

  const handleCopyPage = async () => {
    if (!pageData?.content) return;
    try {
      await navigator.clipboard.writeText(pageData.content);
      setCopiedPage(true);
      setTimeout(() => setCopiedPage(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  return (
    <AppLayout hideSearch>
      <div className="mx-auto w-full max-w-6xl space-y-5 px-3 py-5 sm:px-6 sm:py-6">
        {/* Hero Header */}
        <section className="relative overflow-hidden rounded-3xl border border-indigo-400/25 bg-gradient-to-br from-[#12183E] via-[#0E1433] to-[#1A1238] p-5 shadow-2xl sm:p-7">
          <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-amber-400/10 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-20 left-1/3 h-56 w-56 rounded-full bg-violet-500/15 blur-3xl" />

          <div className="relative z-10 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full border border-amber-400/30 bg-amber-400/15 px-3 py-1 text-xs font-semibold text-amber-200">
                <FileSearch className="h-3.5 w-3.5 text-amber-300" />
                Laxmikanth 8th Edition • Full-Text &amp; Page Explorer
              </div>
              <h1 className="mt-3 text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
                Keyword Search &amp;{" "}
                <span className="bg-gradient-to-r from-amber-300 via-yellow-400 to-orange-400 bg-clip-text text-transparent">
                  Exact Page Explainer
                </span>
              </h1>
              <p className="mt-1.5 max-w-2xl text-xs leading-relaxed text-slate-300 sm:text-sm">
                Search any Article, Act, Amendment, or Committee across all 1,198 pages — or jump
                directly to any page number and ask the AI Tutor to explain the entire page completely.
              </p>
            </div>

            {/* Mode Switch Tabs */}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => switchTab("keywords")}
                className={`inline-flex min-h-[42px] items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition sm:text-sm ${
                  activeTab === "keywords"
                    ? "bg-gradient-to-r from-amber-400 to-orange-400 text-slate-950 shadow-lg shadow-amber-500/25"
                    : "border border-white/15 bg-white/5 text-slate-200 hover:bg-white/10"
                }`}
              >
                <Search className="h-4 w-4" />
                Keyword Search
              </button>
              <button
                type="button"
                onClick={() => switchTab("page")}
                className={`inline-flex min-h-[42px] items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition sm:text-sm ${
                  activeTab === "page"
                    ? "bg-gradient-to-r from-amber-400 to-orange-400 text-slate-950 shadow-lg shadow-amber-500/25"
                    : "border border-white/15 bg-white/5 text-slate-200 hover:bg-white/10"
                }`}
              >
                <BookOpen className="h-4 w-4" />
                Page Reader
              </button>
              <button
                type="button"
                onClick={() => switchTab("chapters")}
                className={`inline-flex min-h-[42px] items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition sm:text-sm ${
                  activeTab === "chapters"
                    ? "bg-gradient-to-r from-amber-400 to-orange-400 text-slate-950 shadow-lg shadow-amber-500/25"
                    : "border border-white/15 bg-white/5 text-slate-200 hover:bg-white/10"
                }`}
              >
                <Layers className="h-4 w-4" />
                Chapters Index
              </button>
            </div>
          </div>
        </section>

        {/* TAB 1: KEYWORD SEARCH */}
        {activeTab === "keywords" && (
          <div className="space-y-5">
            <section className="glass-card p-4 sm:p-5">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  runKeywordSearch();
                }}
                className="space-y-3"
              >
                <div className="flex flex-col gap-2.5 sm:flex-row">
                  <div className="relative flex-1">
                    <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <input
                      type="text"
                      value={keywordInput}
                      onChange={(e) => setKeywordInput(e.target.value)}
                      placeholder="Search exact keyword, article, act, or case (e.g., Article 32, Sarkaria Commission)..."
                      className="w-full rounded-xl border border-white/15 bg-[#0A0F29] py-3 pl-10 pr-4 text-sm text-white placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/25"
                    />
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="number"
                      min={1}
                      max={5000}
                      value={pageFrom}
                      onChange={(e) => setPageFrom(e.target.value)}
                      placeholder="From p."
                      aria-label="Filter from page"
                      className="w-24 rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-3 text-xs text-white placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none sm:text-sm"
                    />
                    <input
                      type="number"
                      min={1}
                      max={5000}
                      value={pageTo}
                      onChange={(e) => setPageTo(e.target.value)}
                      placeholder="To p."
                      aria-label="Filter to page"
                      className="w-24 rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-3 text-xs text-white placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none sm:text-sm"
                    />
                    <button
                      type="submit"
                      disabled={searching}
                      className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-600 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-600/30 transition hover:brightness-110 disabled:opacity-50"
                    >
                      {searching ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Search className="h-4 w-4" />
                      )}
                      <span>Search</span>
                    </button>
                  </div>
                </div>

                {/* Quick Keyword Suggestions */}
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Try:
                  </span>
                  {SAMPLE_KEYWORDS.map((kw) => (
                    <button
                      key={kw}
                      type="button"
                      onClick={() => runKeywordSearch(kw)}
                      className="rounded-full border border-white/10 bg-white/[0.05] px-3 py-1 text-xs font-medium text-slate-200 transition hover:border-amber-400/50 hover:bg-amber-400/15 hover:text-amber-200"
                    >
                      {kw}
                    </button>
                  ))}
                </div>
              </form>

              {searchError && (
                <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-xs font-medium text-rose-200">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  {searchError}
                </div>
              )}
            </section>

            {/* Results List */}
            {searching ? (
              <div className="glass-card flex items-center justify-center py-16 text-sm text-slate-300">
                <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-amber-400" />
                Searching across all indexed Laxmikanth pages...
              </div>
            ) : lastQuery ? (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                  <p className="text-xs font-semibold text-slate-300 sm:text-sm">
                    Found <span className="font-extrabold text-amber-300">{totalHits}</span>{" "}
                    matching passage{totalHits === 1 ? "" : "s"} for{" "}
                    <span className="text-white">&ldquo;{lastQuery}&rdquo;</span>
                    {hits.length < totalHits ? ` (showing top ${hits.length})` : ""}
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      navigate("/chat", {
                        state: { initialQuery: `Explain ${lastQuery} from Laxmikanth Indian Polity.` },
                      })
                    }
                    className="inline-flex items-center gap-1.5 rounded-full border border-amber-400/40 bg-amber-400/15 px-3.5 py-1.5 text-xs font-bold text-amber-200 transition hover:bg-amber-400/25"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Ask AI Tutor about &ldquo;{lastQuery}&rdquo;
                  </button>
                </div>

                {hits.length === 0 ? (
                  <div className="glass-card p-8 text-center">
                    <p className="text-sm font-semibold text-white">
                      No exact passages matched &ldquo;{lastQuery}&rdquo;.
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      Try a shorter constitutional term (e.g., &ldquo;Article 21&rdquo;, &ldquo;Writs&rdquo;,
                      &ldquo;Finance Commission&rdquo;) or clear the page range filter.
                    </p>
                  </div>
                ) : (
                  hits.map((hit) => {
                    const isExpanded = Boolean(expandedChunks[hit.chunk_id]);
                    const pageLabel =
                      hit.page_start === hit.page_end
                        ? `Page ${hit.page_start}`
                        : `Pages ${hit.page_start}–${hit.page_end}`;
                    return (
                      <article
                        key={hit.chunk_id}
                        className="glass-card p-4 transition hover:border-indigo-400/40 sm:p-5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-400/20 px-2.5 py-1 text-xs font-extrabold text-amber-300 ring-1 ring-amber-400/35">
                              <Hash className="h-3 w-3" />
                              {pageLabel}
                            </span>
                            {hit.chapter_name && (
                              <span className="rounded-full border border-indigo-400/30 bg-indigo-500/15 px-2.5 py-1 text-xs font-semibold text-indigo-200">
                                {hit.chapter_name}
                              </span>
                            )}
                            <span className="text-[11px] text-slate-400">
                              {hit.book_name} ({hit.edition})
                            </span>
                          </div>
                          <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
                            {Math.round(hit.match_score * 100)}% relevance
                          </span>
                        </div>

                        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-200">
                          {renderHighlightedText(
                            isExpanded ? hit.content : hit.snippet,
                            hit.matched_terms,
                            lastQuery
                          )}
                        </p>

                        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedChunks((prev) => ({
                                ...prev,
                                [hit.chunk_id]: !prev[hit.chunk_id],
                              }))
                            }
                            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-300 hover:text-white"
                          >
                            {isExpanded ? (
                              <>
                                <ChevronUp className="h-3.5 w-3.5" /> Collapse passage
                              </>
                            ) : (
                              <>
                                <ChevronDown className="h-3.5 w-3.5" /> Read full passage
                              </>
                            )}
                          </button>

                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                setActiveTab("page");
                                loadBookPage(hit.page_start);
                              }}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-100 transition hover:border-indigo-400/60 hover:bg-indigo-500/20"
                            >
                              <BookOpen className="h-3.5 w-3.5 text-indigo-300" />
                              Open Page {hit.page_start}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleExplainHit(hit)}
                              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-amber-400 to-orange-400 px-3 py-1.5 text-xs font-extrabold text-slate-950 shadow-sm transition hover:brightness-110"
                            >
                              <Sparkles className="h-3.5 w-3.5" />
                              Explain with AI Tutor
                            </button>
                          </div>
                        </div>
                      </article>
                    );
                  })
                )}
              </div>
            ) : (
              <div className="glass-card grid gap-4 p-5 sm:grid-cols-3 sm:p-6">
                <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                  <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-xl bg-amber-400/20 text-amber-300">
                    <Search className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-bold text-white">Exact Term &amp; Phrase Match</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Locate every occurrence of any Article (e.g., Article 300-A), Commission, or
                    Supreme Court case across all 95 chapters instantly.
                  </p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                  <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/20 text-indigo-300">
                    <BookOpen className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-bold text-white">Jump to Any Page Number</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Switch to Page Reader or type &ldquo;Explain page 127&rdquo; in AI Chat Tutor to
                    read and master an entire textbook page step-by-step.
                  </p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                  <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-300">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-bold text-white">100% Grounded AI Breakdown</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Every page explanation stays strictly faithful to Laxmikanth 8th Edition with
                    zero hallucination and automatic TNPSC PYQ matching.
                  </p>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: EXACT PAGE READER & AI EXPLAINER */}
        {activeTab === "page" && (
          <div className="space-y-5">
            <section className="glass-card p-4 sm:p-5">
              <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    loadBookPage(Number(pageInput));
                  }}
                  className="flex flex-wrap items-center gap-2"
                >
                  <label htmlFor="page-jump-input" className="text-xs font-bold text-slate-300">
                    Go to PDF Page:
                  </label>
                  <input
                    id="page-jump-input"
                    type="number"
                    min={1}
                    max={5000}
                    value={pageInput}
                    onChange={(e) => setPageInput(e.target.value)}
                    className="w-28 rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2 text-sm font-bold text-white focus:border-amber-400 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={loadingPage}
                    className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-600 px-4 py-2 text-xs font-bold text-white shadow-md transition hover:brightness-110 disabled:opacity-50"
                  >
                    {loadingPage ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                    Open Page
                  </button>
                </form>

                {pageData && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={!pageData.prev_page || loadingPage}
                      onClick={() => pageData.prev_page && loadBookPage(pageData.prev_page)}
                      className="inline-flex min-h-[38px] items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <ArrowLeft className="h-3.5 w-3.5" />
                      {pageData.prev_page ? `Page ${pageData.prev_page}` : "Prev"}
                    </button>
                    <span className="text-xs font-semibold text-slate-400">
                      Range: p.{pageData.min_page}–{pageData.max_page}
                    </span>
                    <button
                      type="button"
                      disabled={!pageData.next_page || loadingPage}
                      onClick={() => pageData.next_page && loadBookPage(pageData.next_page)}
                      className="inline-flex min-h-[38px] items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {pageData.next_page ? `Page ${pageData.next_page}` : "Next"}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* Quick Page Jump Pills */}
              <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-white/10 pt-3">
                <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Quick Jump:
                </span>
                {QUICK_PAGES.map((item) => (
                  <button
                    key={item.page}
                    type="button"
                    onClick={() => loadBookPage(item.page)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      pageData?.page_number === item.page
                        ? "border-amber-400/70 bg-amber-400/20 text-amber-200"
                        : "border-white/10 bg-white/[0.05] text-slate-200 hover:border-amber-400/40 hover:bg-amber-400/10"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              {pageError && (
                <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-xs font-medium text-rose-200">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  {pageError}
                </div>
              )}
            </section>

            {loadingPage ? (
              <div className="glass-card flex items-center justify-center py-16 text-sm text-slate-300">
                <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-amber-400" />
                Loading textbook page...
              </div>
            ) : pageData ? (
              pageData.has_content ? (
                <div className="space-y-4">
                  {/* Prominent Explain Entire Page CTA */}
                  <div className="flex flex-col gap-3 rounded-2xl border border-amber-400/35 bg-gradient-to-r from-amber-500/15 via-indigo-600/20 to-violet-600/20 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-amber-400 px-2.5 py-0.5 text-xs font-extrabold text-slate-950">
                          Page {pageData.page_number}
                        </span>
                        {pageData.chapter_name && (
                          <span className="text-sm font-bold text-white">
                            {pageData.chapter_name}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-300">
                        {pageData.book_name} ({pageData.edition}) • {pageData.chunks_count} indexed
                        passage{pageData.chunks_count === 1 ? "" : "s"}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleExplainPage(pageData.page_number)}
                      className="inline-flex min-h-[44px] shrink-0 items-center justify-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-yellow-400 to-orange-400 px-5 py-2.5 text-xs font-extrabold text-slate-950 shadow-lg shadow-amber-500/30 transition hover:scale-[1.02] hover:brightness-110 sm:text-sm"
                    >
                      <Sparkles className="h-4 w-4" />
                      Explain Entire Page {pageData.page_number} with AI Tutor
                      <ArrowRight className="h-4 w-4" />
                    </button>
                  </div>

                  {/* Extracted Page Text */}
                  <article className="glass-card p-5 sm:p-6">
                    <div className="mb-4 flex items-center justify-between border-b border-white/10 pb-3">
                      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
                        <BookMarked className="h-4 w-4 text-emerald-400" />
                        Extracted Textbook Content — Page {pageData.page_number}
                      </div>
                      <button
                        type="button"
                        onClick={handleCopyPage}
                        className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:bg-white/10 hover:text-white"
                      >
                        {copiedPage ? (
                          <>
                            <Check className="h-3.5 w-3.5 text-emerald-400" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5" /> Copy Page Text
                          </>
                        )}
                      </button>
                    </div>
                    <div className="whitespace-pre-line text-sm leading-7 text-slate-200">
                      {pageData.content}
                    </div>
                  </article>
                </div>
              ) : (
                <div className="glass-card border-amber-400/30 p-6 sm:p-8">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-400/15 text-amber-300 ring-1 ring-amber-400/30">
                      <AlertCircle className="h-5 w-5" />
                    </div>
                    <div className="space-y-3">
                      <h2 className="text-base font-bold text-white">
                        No Extractable Text on PDF Page {pageData.page_number}
                      </h2>
                      <p className="text-sm leading-relaxed text-slate-300">
                        {pageData.notice}
                      </p>
                      <div className="flex flex-wrap gap-2 pt-1">
                        {pageData.prev_page && (
                          <button
                            type="button"
                            onClick={() => loadBookPage(pageData.prev_page!)}
                            className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs font-semibold text-white hover:bg-white/10"
                          >
                            <ArrowLeft className="h-3.5 w-3.5" />
                            Jump to Page {pageData.prev_page}
                          </button>
                        )}
                        {pageData.next_page && (
                          <button
                            type="button"
                            onClick={() => loadBookPage(pageData.next_page!)}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-amber-400 to-orange-400 px-4 py-2 text-xs font-extrabold text-slate-950 shadow-md hover:brightness-110"
                          >
                            Jump to Next Content Page ({pageData.next_page})
                            <ArrowRight className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )
            ) : null}
          </div>
        )}

        {/* TAB 3: CHAPTERS INDEX */}
        {activeTab === "chapters" && (
          <div className="space-y-4">
            <section className="glass-card flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={chapterFilter}
                  onChange={(e) => setChapterFilter(e.target.value)}
                  placeholder="Filter chapters by title or page number (e.g., Fundamental, Parliament, 127)..."
                  className="w-full rounded-xl border border-white/15 bg-[#0A0F29] py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-slate-400 focus:border-indigo-400 focus:outline-none"
                />
              </div>
              <div className="text-xs font-semibold text-slate-300">
                Showing <span className="text-amber-300">{filteredChapters.length}</span> of{" "}
                {chapters.length} indexed chapters
              </div>
            </section>

            {chaptersError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-950/60 px-4 py-3 text-xs font-medium text-rose-200">
                {chaptersError}
              </div>
            )}

            {loadingChapters ? (
              <div className="glass-card flex items-center justify-center py-16 text-sm text-slate-300">
                <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-amber-400" />
                Loading indexed chapters...
              </div>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {filteredChapters.map((ch) => (
                  <div
                    key={`${ch.chapter_name}-${ch.page_start}`}
                    className="glass-card flex flex-col justify-between p-4 transition hover:border-amber-400/40"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-[11px] font-extrabold text-amber-300">
                          Pages {ch.page_start}–{ch.page_end}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {ch.chunk_count} sections
                        </span>
                      </div>
                      <h3 className="mt-2.5 text-sm font-bold leading-snug text-white">
                        {ch.chapter_name}
                      </h3>
                      <p className="mt-1 text-[11px] text-slate-400">
                        {ch.book_name} • {ch.edition}
                      </p>
                    </div>

                    <div className="mt-4 flex gap-2 border-t border-white/10 pt-3">
                      <button
                        type="button"
                        onClick={() => {
                          setActiveTab("page");
                          loadBookPage(ch.page_start);
                        }}
                        className="flex-1 rounded-lg border border-white/15 bg-white/5 px-2.5 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-indigo-400/60 hover:bg-indigo-500/20"
                      >
                        Read p.{ch.page_start}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleExplainChapter(ch)}
                        className="flex-1 rounded-lg bg-gradient-to-r from-indigo-500 to-violet-600 px-2.5 py-1.5 text-xs font-bold text-white transition hover:brightness-110"
                      >
                        Explain with AI
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </AppLayout>
  );
};
