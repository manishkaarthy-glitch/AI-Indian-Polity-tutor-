import React, { useState } from "react";
import { Check, MessageSquareWarning, Send, ThumbsDown, ThumbsUp } from "lucide-react";

import { api } from "../../api/client";
import type { MessageFeedback } from "../../types/api";

interface ResponseFeedbackBarProps {
  messageId: string;
  initialFeedback?: MessageFeedback | null;
}

export const ResponseFeedbackBar: React.FC<ResponseFeedbackBarProps> = ({
  messageId,
  initialFeedback,
}) => {
  const [rating, setRating] = useState<"up" | "down" | null>(initialFeedback?.rating ?? null);
  const [comment, setComment] = useState<string>(initialFeedback?.comment ?? "");
  const [showCommentBox, setShowCommentBox] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [savedNotice, setSavedNotice] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const handleRating = async (nextRating: "up" | "down") => {
    setRating(nextRating);
    setError(null);
    if (nextRating === "down") {
      setShowCommentBox(true);
    }
    setSubmitting(true);
    try {
      await api.submitMessageFeedback(messageId, {
        rating: nextRating,
        comment: comment.trim() || undefined,
      });
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save feedback");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCommentSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rating && !comment.trim()) return;
    const effectiveRating = rating ?? "down";
    setRating(effectiveRating);
    setSubmitting(true);
    setError(null);
    try {
      await api.submitMessageFeedback(messageId, {
        rating: effectiveRating,
        comment: comment.trim(),
      });
      setSavedNotice(true);
      setShowCommentBox(false);
      setTimeout(() => setSavedNotice(false), 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit feedback");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-3 border-t border-slate-700/60 pt-2.5">
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
        <span>Was this response helpful?</span>
        <button
          type="button"
          disabled={submitting}
          onClick={() => handleRating("up")}
          aria-label="Thumbs up"
          className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 transition ${
            rating === "up"
              ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-300"
              : "border-slate-700 bg-slate-800/60 text-slate-300 hover:border-slate-600 hover:text-white"
          }`}
        >
          <ThumbsUp className="h-3.5 w-3.5" />
          <span>Helpful</span>
        </button>

        <button
          type="button"
          disabled={submitting}
          onClick={() => handleRating("down")}
          aria-label="Thumbs down"
          className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 transition ${
            rating === "down"
              ? "border-rose-500/60 bg-rose-500/15 text-rose-300"
              : "border-slate-700 bg-slate-800/60 text-slate-300 hover:border-slate-600 hover:text-white"
          }`}
        >
          <ThumbsDown className="h-3.5 w-3.5" />
          <span>Not accurate</span>
        </button>

        <button
          type="button"
          onClick={() => setShowCommentBox((prev) => !prev)}
          className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800/60 px-2 py-1 text-slate-300 transition hover:border-amber-500/50 hover:text-amber-300"
        >
          <MessageSquareWarning className="h-3.5 w-3.5" />
          <span>{comment.trim() ? "Edit mistake / feedback" : "Report mistake / feedback"}</span>
        </button>

        {savedNotice && (
          <span className="inline-flex items-center gap-1 text-emerald-400">
            <Check className="h-3.5 w-3.5" />
            Saved
          </span>
        )}
      </div>

      {showCommentBox && (
        <form onSubmit={handleCommentSubmit} className="mt-2.5 space-y-2">
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            rows={2}
            placeholder="Tell us how this response was or describe any factual/retrieval mistake..."
            className="w-full rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:border-amber-400/60 focus:outline-none"
          />
          <div className="flex items-center justify-between gap-2">
            {error ? <span className="text-xs text-rose-400">{error}</span> : <span />}
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowCommentBox(false)}
                className="rounded-md px-2.5 py-1 text-xs text-slate-400 hover:text-slate-200"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting || !comment.trim()}
                className="inline-flex items-center gap-1.5 rounded-md bg-amber-500/20 px-3 py-1 text-xs font-medium text-amber-300 ring-1 ring-amber-500/40 transition hover:bg-amber-500/30 disabled:opacity-50"
              >
                <Send className="h-3 w-3" />
                Submit Feedback
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
};
