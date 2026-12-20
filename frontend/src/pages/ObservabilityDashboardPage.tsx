import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Loader2,
  MessageSquare,
  RefreshCw,
  Search,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";

import { api } from "../api/client";
import type { ObservabilityLogItem, ObservabilitySummary } from "../types/api";

type RatingFilter = "all" | "up" | "down" | "with_comments";

export const ObservabilityDashboardPage: React.FC = () => {
  const [summary, setSummary] = useState<ObservabilitySummary | null>(null);
  const [logs, setLogs] = useState<ObservabilityLogItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [ratingFilter, setRatingFilter] = useState<RatingFilter>("all");
  const [search, setSearch] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumData, logData] = await Promise.all([
        api.getObservabilitySummary(),
        api.getObservabilityLogs({
          rating_filter: ratingFilter,
          search: search.trim() || undefined,
          limit: 50,
          offset: 0,
        }),
      ]);
      setSummary(sumData);
      setLogs(logData.items);
      setTotal(logData.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load observability data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [ratingFilter]);

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void loadData();
  };

  return (
    <div className="cosmic-bg min-h-screen px-4 py-8 text-slate-100 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <Link
              to="/admin"
              className="mb-2 inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-amber-300"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Admin Dashboard
            </Link>
            <h1 className="flex items-center gap-2.5 text-2xl font-bold text-white">
              <Activity className="h-6 w-6 text-amber-400" />
              RAG Observability &amp; User Feedback
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Live stream of user queries, AI responses, ratings, and mistake reports from your Polity Tutor platform.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:border-amber-400/50 hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
            {error}
          </div>
        )}

        {summary && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-xs text-slate-400">Total User Queries</div>
              <div className="mt-1 text-2xl font-bold text-white">{summary.total_queries}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="text-xs text-slate-400">Satisfaction Rate</div>
              <div className="mt-1 text-2xl font-bold text-amber-300">{summary.satisfaction_rate}%</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="flex items-center gap-1.5 text-xs text-emerald-400">
                <ThumbsUp className="h-3.5 w-3.5" />
                Thumbs Up
              </div>
              <div className="mt-1 text-2xl font-bold text-emerald-300">{summary.thumbs_up_count}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="flex items-center gap-1.5 text-xs text-rose-400">
                <ThumbsDown className="h-3.5 w-3.5" />
                Thumbs Down
              </div>
              <div className="mt-1 text-2xl font-bold text-rose-300">{summary.thumbs_down_count}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
              <div className="flex items-center gap-1.5 text-xs text-amber-400">
                <AlertTriangle className="h-3.5 w-3.5" />
                Mistake Reports
              </div>
              <div className="mt-1 text-2xl font-bold text-white">{summary.mistake_reports_count}</div>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: "all", label: "All Queries" },
                { id: "down", label: "Thumbs Down" },
                { id: "with_comments", label: "With Mistake Comments" },
                { id: "up", label: "Thumbs Up" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setRatingFilter(tab.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  ratingFilter === tab.id
                    ? "bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/50"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSearchSubmit} className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search responses or comments..."
                className="w-60 rounded-lg border border-slate-700 bg-slate-950/70 py-1.5 pl-8 pr-3 text-xs text-slate-200 placeholder-slate-500 focus:border-amber-400/60 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              Search
            </button>
          </form>
        </div>

        <div className="text-xs text-slate-400">Showing {logs.length} of {total} logged responses</div>

        {loading ? (
          <div className="flex items-center justify-center py-16 text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-amber-400" />
            Loading observability logs...
          </div>
        ) : logs.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-center text-sm text-slate-400">
            No matching query logs found yet.
          </div>
        ) : (
          <div className="space-y-3">
            {logs.map((item) => {
              const isExpanded = !!expandedIds[item.message_id];
              return (
                <div
                  key={item.message_id}
                  className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 transition hover:border-slate-700"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 text-xs text-slate-400">
                        <MessageSquare className="h-3.5 w-3.5 text-amber-400" />
                        <span>{new Date(item.created_at).toLocaleString()}</span>
                        <span>•</span>
                        <span>{item.source_count} sources</span>
                        {!item.is_grounded && (
                          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                            Ungrounded
                          </span>
                        )}
                      </div>
                      <div className="text-sm font-medium text-white">
                        {item.user_query || "(No preceding user query found)"}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {item.rating === "up" && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 text-xs font-medium text-emerald-300 ring-1 ring-emerald-500/30">
                          <ThumbsUp className="h-3 w-3" /> Helpful
                        </span>
                      )}
                      {item.rating === "down" && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 px-2.5 py-1 text-xs font-medium text-rose-300 ring-1 ring-rose-500/30">
                          <ThumbsDown className="h-3 w-3" /> Not Accurate
                        </span>
                      )}
                      {!item.rating && (
                        <span className="rounded-full bg-slate-800 px-2.5 py-1 text-xs text-slate-400">
                          Unrated
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => toggleExpand(item.message_id)}
                        className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                        aria-label="Toggle response details"
                      >
                        {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>

                  {item.comment && (
                    <div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                      <span className="font-semibold text-amber-300">User Mistake / Feedback: </span>
                      {item.comment}
                    </div>
                  )}

                  {isExpanded && (
                    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs leading-relaxed text-slate-300 whitespace-pre-wrap">
                      {item.assistant_response}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
