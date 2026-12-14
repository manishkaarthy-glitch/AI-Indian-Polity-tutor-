import React, { useState } from "react";
import {
  AlertCircle,
  Award,
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  PlayCircle,
} from "lucide-react";
import type { ExternalPYQTopic, PYQSummary } from "../../types/api";

interface Props {
  pyqs: PYQSummary[];
  externalTopics?: ExternalPYQTopic[];
  notice?: string | null;
  onPracticePyqs: (questionIds: string[]) => void;
}

export const PYQInlineCard: React.FC<Props> = ({
  pyqs,
  externalTopics = [],
  notice,
  onPracticePyqs,
}) => {
  const [revealedIds, setRevealedIds] = useState<Record<string, boolean>>({});

  const hasLocal = pyqs && pyqs.length > 0;
  const hasExternal = externalTopics && externalTopics.length > 0;

  if (!hasLocal && !hasExternal && !notice) return null;

  const toggleReveal = (id: string) => {
    setRevealedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="mt-4 space-y-3">
      {/* 1. Local Verified PYQ Knowledge Base Cards */}
      {hasLocal ? (
        <div className="rounded-xl border border-amber-400/30 bg-amber-500/10 p-3.5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Award className="h-4 w-4 text-amber-400" />
              <span className="text-xs font-bold uppercase tracking-wide text-amber-200">
                Related Authentic TNPSC PYQs ({pyqs.length})
              </span>
            </div>
            <button
              type="button"
              onClick={() => onPracticePyqs(pyqs.map((q) => q.id))}
              className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-3.5 py-1.5 text-xs font-extrabold text-slate-950 shadow-sm transition hover:brightness-110"
            >
              <PlayCircle className="h-3.5 w-3.5" />
              Practice These PYQs
            </button>
          </div>

          <div className="space-y-3">
            {pyqs.map((q) => {
              const isRevealed = !!revealedIds[q.id];
              return (
                <div
                  key={q.id}
                  className="rounded-xl border border-white/10 bg-[#0B1029] p-3.5"
                >
                  <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                    <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-amber-300">
                      Authentic PYQ
                    </span>
                    <span className="rounded-full bg-indigo-500/20 px-2.5 py-0.5 text-indigo-200">
                      {q.exam_name} ({q.exam_stage}) • {q.exam_year} • Q.{q.question_number}
                    </span>
                    <span className="rounded-full bg-white/10 px-2.5 py-0.5 text-slate-300">
                      {q.subject} › {q.topic}
                    </span>
                  </div>

                  <p className="text-sm font-medium leading-relaxed text-white">
                    {q.question_text}
                  </p>

                  {q.options.length > 0 && (
                    <div className="mt-2.5 grid gap-1.5 sm:grid-cols-2">
                      {q.options.map((opt) => {
                        const isCorrectOpt = isRevealed && q.correct_option === opt.option_label;
                        return (
                          <div
                            key={opt.option_label}
                            className={`rounded-lg border px-2.5 py-1.5 text-xs ${
                              isCorrectOpt
                                ? "border-emerald-400/60 bg-emerald-500/20 font-semibold text-emerald-200"
                                : "border-white/10 bg-white/[0.04] text-slate-300"
                            }`}
                          >
                            <span className="mr-1.5 font-bold text-amber-300">
                              ({opt.option_label})
                            </span>
                            {opt.option_text}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-2.5">
                    <button
                      type="button"
                      onClick={() => toggleReveal(q.id)}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-300 hover:text-amber-200"
                    >
                      {isRevealed ? (
                        <>
                          <EyeOff className="h-3.5 w-3.5" /> Hide Answer
                        </>
                      ) : (
                        <>
                          <Eye className="h-3.5 w-3.5" /> Show Verified Answer
                        </>
                      )}
                    </button>
                    {q.source_document && (
                      <span className="text-[11px] text-slate-400">
                        Source: {q.source_document}
                        {q.original_page_number ? `, p.${q.original_page_number}` : ""}
                      </span>
                    )}
                  </div>

                  {isRevealed && (
                    <div className="mt-2.5 rounded-lg border border-white/10 bg-white/[0.04] p-2.5 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-white">
                        <CheckCircle2
                          className={`h-4 w-4 ${
                            q.correct_option ? "text-emerald-400" : "text-amber-400"
                          }`}
                        />
                        <span>{q.answer_display}</span>
                      </div>
                      {q.explanation && (
                        <p className="mt-1.5 leading-relaxed text-slate-300">{q.explanation}</p>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        notice && (
          <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-xs text-slate-300">
            <AlertCircle className="h-4 w-4 shrink-0 text-slate-400" />
            <span>{notice}</span>
          </div>
        )
      )}

      {/* 2. Topic-Matched TNPSC Master (tnpscmaster.in) Direct Links */}
      {hasExternal && (
        <div className="rounded-xl border border-violet-400/30 bg-violet-500/10 p-3.5">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <span className="text-xs font-bold uppercase tracking-wide text-violet-200">
              Practice Topic PYQs on TNPSC Master (tnpscmaster.in)
            </span>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {externalTopics.map((topic) => (
              <a
                key={topic.slug}
                href={topic.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center justify-between gap-2 rounded-xl border border-violet-400/25 bg-[#0C1230] px-3 py-2.5 text-xs transition hover:border-amber-400/50 hover:bg-violet-950/60"
              >
                <div className="min-w-0">
                  <div className="truncate font-bold text-white">{topic.title}</div>
                  <div className="text-[11px] text-amber-300/90">
                    {topic.question_count} questions on TNPSC Master
                  </div>
                </div>
                <ExternalLink className="h-4 w-4 shrink-0 text-violet-300" />
              </a>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-slate-400">
            Opens the exact syllabus topic page on tnpscmaster.in (10 free preview questions per
            topic; upload official TNPSC PDFs in Admin Portal for full in-app test mode).
          </p>
        </div>
      )}
    </div>
  );
};
