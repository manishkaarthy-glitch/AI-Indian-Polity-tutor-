import React, { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, ChevronDown, ChevronUp } from "lucide-react";
import type { SourceReference } from "../../types/api";

interface Props {
  sources: SourceReference[];
}

export const CitationCard: React.FC<Props> = ({ sources }) => {
  const [expanded, setExpanded] = useState(false);

  if (!sources || sources.length === 0) return null;

  return (
    <div className="mt-4 rounded-xl border border-emerald-400/25 bg-emerald-500/10 p-3.5">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between text-left"
      >
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-emerald-300">
          <BookOpen className="h-4 w-4 text-emerald-400" />
          <span>Verified Textbook Citations ({sources.length})</span>
        </div>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-emerald-300" />
        ) : (
          <ChevronDown className="h-4 w-4 text-emerald-300" />
        )}
      </button>

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {sources.map((src, idx) =>
          src.page_number ? (
            <Link
              key={src.chunk_id || idx}
              to={`/search?tab=page&page=${src.page_number}`}
              title={`Open Page ${src.page_number} in Page Reader`}
              className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-[#0A1D1B] px-2.5 py-1 text-xs font-medium text-emerald-100 transition hover:border-amber-400/60 hover:bg-emerald-950/90"
            >
              <span>{src.book_name}</span>
              {src.edition && <span className="text-emerald-400">({src.edition})</span>}
              {src.chapter_name && <span className="text-slate-300">• {src.chapter_name}</span>}
              <span className="font-bold text-amber-300 underline decoration-amber-400/50 underline-offset-2">
                p.{src.page_number}
              </span>
            </Link>
          ) : (
            <span
              key={src.chunk_id || idx}
              className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-[#0A1D1B] px-2.5 py-1 text-xs font-medium text-emerald-100"
            >
              <span>{src.book_name}</span>
              {src.edition && <span className="text-emerald-400">({src.edition})</span>}
              {src.chapter_name && <span className="text-slate-300">• {src.chapter_name}</span>}
            </span>
          )
        )}
      </div>

      {expanded && (
        <div className="mt-3 space-y-2 border-t border-emerald-400/20 pt-3">
          {sources.map((src, idx) => (
            <div
              key={src.chunk_id || idx}
              className="rounded-lg border border-white/10 bg-[#081320] p-2.5 text-xs text-slate-300"
            >
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2 font-semibold text-white">
                <span>
                  {src.book_name} {src.edition ? `— ${src.edition}` : ""}{" "}
                  {src.chapter_name ? `| ${src.chapter_name}` : ""}{" "}
                  {src.page_number ? `| Page ${src.page_number}` : ""}
                </span>
                {typeof src.relevance_score === "number" && (
                  <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[11px] font-bold text-emerald-300">
                    {Math.round(src.relevance_score * 100)}% match
                  </span>
                )}
              </div>
              {src.excerpt && <p className="italic text-slate-400">&ldquo;{src.excerpt}&rdquo;</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
