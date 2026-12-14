import React, { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  Award,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Flag,
  Loader2,
  Play,
  RotateCcw,
  Shuffle,
  XCircle,
} from "lucide-react";

import { api, getClientId } from "../api/client";
import { AppLayout } from "../components/layout/AppLayout";
import type { PracticeFilterOptions, TestAttempt } from "../types/api";

export const PracticePage: React.FC = () => {
  const location = useLocation();
  const clientId = useRef(getClientId()).current;
  const incomingIds = (location.state as { questionIds?: string[] } | null)?.questionIds;
  const isMockQuery = location.search.includes("multi_test");

  const [filters, setFilters] = useState<PracticeFilterOptions | null>(null);
  const [mode, setMode] = useState<"single_practice" | "multi_test">(
    isMockQuery ? "multi_test" : "multi_test"
  );
  const [examName, setExamName] = useState("");
  const [examYear, setExamYear] = useState("");
  const [subject, setSubject] = useState("");
  const [topic, setTopic] = useState("");
  const [limit, setLimit] = useState(10);
  const [randomize, setRandomize] = useState(true);

  const [attempt, setAttempt] = useState<TestAttempt | null>(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [draftOption, setDraftOption] = useState<string | null>(null);
  const [recentAttempts, setRecentAttempts] = useState<TestAttempt[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = async () => {
    try {
      const [filterData, attempts] = await Promise.all([
        api.getPracticeFilters(),
        api.listPracticeAttempts(clientId),
      ]);
      setFilters(filterData);
      setRecentAttempts(attempts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load PYQ filters.");
    }
  };

  useEffect(() => {
    loadInitial();
  }, []);

  useEffect(() => {
    if (incomingIds && incomingIds.length > 0) {
      startTestWithIds(incomingIds);
    }
  }, [incomingIds]);

  const startTestWithIds = async (ids: string[]) => {
    setLoading(true);
    setError(null);
    try {
      const created = await api.startPracticeAttempt({
        client_id: clientId,
        mode: ids.length === 1 ? "single_practice" : "multi_test",
        question_ids: ids,
        limit: ids.length,
        randomize: false,
      });
      setAttempt(created);
      setCurrentIdx(0);
      setDraftOption(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start PYQ practice.");
    } finally {
      setLoading(false);
    }
  };

  const handleStartTest = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const created = await api.startPracticeAttempt({
        client_id: clientId,
        mode,
        exam_name: examName || null,
        exam_year: examYear ? Number(examYear) : null,
        subject: subject || null,
        topic: topic || null,
        limit: mode === "single_practice" ? 1 : limit,
        randomize,
      });
      setAttempt(created);
      setCurrentIdx(0);
      setDraftOption(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No PYQs matched those filters.");
    } finally {
      setLoading(false);
    }
  };

  const currentQuestion = attempt?.questions[currentIdx] ?? null;

  const handleSubmitAnswer = async () => {
    if (!attempt || !currentQuestion || !draftOption || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.submitPracticeAnswer(
        attempt.id,
        currentQuestion.question_id,
        draftOption
      );
      setAttempt((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          answered_count: res.answered_count,
          correct_count: res.correct_count,
          score_percentage: res.score_percentage,
          questions: prev.questions.map((q) =>
            q.question_id === res.question_id
              ? {
                  ...q,
                  selected_option: res.selected_option,
                  is_correct: res.is_correct,
                  correct_option: res.correct_option,
                  answer_display: res.answer_display,
                  explanation: res.explanation,
                }
              : q
          ),
        };
      });
      setDraftOption(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit answer.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFinishTest = async () => {
    if (!attempt) return;
    setLoading(true);
    try {
      const completed = await api.completePracticeAttempt(attempt.id);
      setAttempt(completed);
      loadInitial();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not complete test.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppLayout
      customHeaderRight={
        attempt ? (
          <button
            type="button"
            onClick={() => {
              setAttempt(null);
              setDraftOption(null);
              setCurrentIdx(0);
            }}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 text-xs font-semibold text-white hover:bg-white/20"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            New Test
          </button>
        ) : undefined
      }
    >
      <div className="mx-auto w-full max-w-6xl px-3 py-5 sm:px-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold text-white sm:text-2xl">
              TNPSC Authentic <span className="text-amber-300">PYQ Practice Arena</span>
            </h1>
            <p className="mt-0.5 text-xs text-slate-400 sm:text-sm">
              Drill authentic previous-year questions by exam, year, subject, or topic
            </p>
          </div>
          <a
            href="https://tnpscmaster.in/subjects/indian-polity"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-violet-400/35 bg-violet-500/15 px-3.5 py-2 text-xs font-semibold text-violet-200 transition hover:border-amber-400/50 hover:text-amber-200"
          >
            Open TNPSC Master Polity PYQs <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-950/60 px-4 py-3 text-sm font-medium text-rose-200">
            {error}
          </div>
        )}

        {!attempt ? (
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Test Builder Card */}
            <form onSubmit={handleStartTest} className="glass-card p-5 sm:p-6 lg:col-span-2">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-white">Configure Practice Test</h2>
                  <p className="text-xs text-slate-400">
                    {filters?.total_questions ?? 0} authentic TNPSC PYQs indexed in-app
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-400/20 px-3 py-1 text-xs font-bold text-amber-300 ring-1 ring-amber-400/30">
                  <Award className="h-3.5 w-3.5" /> Authentic PYQs Only
                </span>
              </div>

              {/* Mode Selector */}
              <div className="mb-5 grid gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => setMode("single_practice")}
                  className={`rounded-2xl border p-4 text-left transition ${
                    mode === "single_practice"
                      ? "border-amber-400/70 bg-amber-400/10 ring-1 ring-amber-400/40"
                      : "border-white/10 bg-white/[0.03] hover:bg-white/[0.06]"
                  }`}
                >
                  <div className="text-sm font-bold text-white">Single Question Practice</div>
                  <div className="mt-1 text-xs text-slate-400">
                    Quick one-question drill with instant answer &amp; explanation
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => setMode("multi_test")}
                  className={`rounded-2xl border p-4 text-left transition ${
                    mode === "multi_test"
                      ? "border-amber-400/70 bg-amber-400/10 ring-1 ring-amber-400/40"
                      : "border-white/10 bg-white/[0.03] hover:bg-white/[0.06]"
                  }`}
                >
                  <div className="text-sm font-bold text-white">Multi-Question Mock Test</div>
                  <div className="mt-1 text-xs text-slate-400">
                    Full practice test with palette navigation, score &amp; review
                  </div>
                </button>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                    TNPSC Examination
                  </label>
                  <select
                    value={examName}
                    onChange={(e) => setExamName(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2.5 text-sm text-white focus:border-indigo-400 focus:outline-none"
                  >
                    <option value="">All Available Exams</option>
                    {filters?.exams.map((ex) => (
                      <option key={ex} value={ex}>
                        {ex}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                    Examination Year
                  </label>
                  <select
                    value={examYear}
                    onChange={(e) => setExamYear(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2.5 text-sm text-white focus:border-indigo-400 focus:outline-none"
                  >
                    <option value="">All Years</option>
                    {filters?.years.map((yr) => (
                      <option key={yr} value={yr}>
                        {yr}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                    Subject
                  </label>
                  <select
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2.5 text-sm text-white focus:border-indigo-400 focus:outline-none"
                  >
                    <option value="">All Subjects</option>
                    {filters?.subjects.map((sub) => (
                      <option key={sub} value={sub}>
                        {sub}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">Topic</label>
                  <select
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    className="w-full rounded-xl border border-white/15 bg-[#0A0F29] px-3 py-2.5 text-sm text-white focus:border-indigo-400 focus:outline-none"
                  >
                    <option value="">All Topics</option>
                    {filters?.topics.map((tp) => (
                      <option key={tp} value={tp}>
                        {tp}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {mode === "multi_test" && (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3">
                  <div className="flex items-center gap-3">
                    <label className="text-xs font-semibold text-slate-300">Questions:</label>
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={limit}
                      onChange={(e) => setLimit(Number(e.target.value))}
                      className="w-20 rounded-lg border border-white/15 bg-[#0A0F29] px-2.5 py-1.5 text-sm text-white"
                    />
                  </div>
                  <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-200">
                    <input
                      type="checkbox"
                      checked={randomize}
                      onChange={(e) => setRandomize(e.target.checked)}
                      className="h-4 w-4 rounded border-white/20 bg-[#0A0F29] text-amber-400"
                    />
                    <Shuffle className="h-3.5 w-3.5 text-amber-300" />
                    Randomize questions
                  </label>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="mt-6 flex min-h-[46px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-yellow-400 to-orange-400 px-5 py-3 text-sm font-extrabold text-slate-950 shadow-lg shadow-amber-500/25 transition hover:brightness-110 disabled:opacity-40"
              >
                {loading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Play className="h-4 w-4" />
                )}
                Start Authentic PYQ Practice
              </button>
            </form>

            {/* Recent Attempts */}
            <div className="glass-card p-5">
              <h3 className="mb-3 text-sm font-bold text-white">Recent Practice Attempts</h3>
              {recentAttempts.length === 0 ? (
                <p className="text-xs leading-relaxed text-slate-400">
                  No practice attempts yet. Upload official TNPSC PYQ PDFs in the Admin Portal and
                  start your first mock test!
                </p>
              ) : (
                <div className="space-y-2.5">
                  {recentAttempts.map((att) => (
                    <button
                      key={att.id}
                      type="button"
                      onClick={() => {
                        setAttempt(att);
                        setCurrentIdx(0);
                      }}
                      className="w-full rounded-xl border border-white/10 bg-white/[0.04] p-3 text-left transition hover:border-amber-400/50 hover:bg-indigo-900/40"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-bold text-white">{att.title}</span>
                        <span className="rounded-full bg-amber-400/20 px-2 py-0.5 text-[11px] font-bold text-amber-300">
                          {Math.round(att.score_percentage)}%
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-400">
                        {att.correct_count}/{att.total_questions} correct • {att.status}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : attempt.status === "completed" ? (
          <div className="space-y-6">
            <div className="glass-card p-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-bold text-emerald-300">
                    Test Completed
                  </span>
                  <h2 className="mt-2 text-xl font-extrabold text-white">{attempt.title}</h2>
                </div>
                <div className="flex gap-3 text-center">
                  <div className="rounded-2xl border border-indigo-400/30 bg-indigo-500/15 px-5 py-3">
                    <div className="text-2xl font-extrabold text-amber-300">
                      {Math.round(attempt.score_percentage)}%
                    </div>
                    <div className="text-[11px] font-semibold text-indigo-200">Score</div>
                  </div>
                  <div className="rounded-2xl border border-emerald-400/30 bg-emerald-500/15 px-5 py-3">
                    <div className="text-2xl font-extrabold text-emerald-300">
                      {attempt.correct_count}/{attempt.total_questions}
                    </div>
                    <div className="text-[11px] font-semibold text-emerald-200">Correct</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="space-y-4">
              {attempt.questions.map((q) => (
                <div key={q.question_id} className="glass-card p-5">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2 font-semibold">
                      <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-amber-300">
                        Authentic PYQ • {q.exam_name} {q.exam_year} (Q.{q.question_number})
                      </span>
                      <span className="text-slate-400">
                        {q.subject} › {q.topic}
                      </span>
                    </div>
                    {q.is_correct === true && (
                      <span className="inline-flex items-center gap-1 font-bold text-emerald-400">
                        <CheckCircle2 className="h-4 w-4" /> Correct
                      </span>
                    )}
                    {q.is_correct === false && (
                      <span className="inline-flex items-center gap-1 font-bold text-rose-400">
                        <XCircle className="h-4 w-4" /> Incorrect
                      </span>
                    )}
                    {q.is_correct === null && (
                      <span className="text-xs font-semibold text-amber-300">
                        {q.selected_option ? "Answer not verified" : "Unanswered"}
                      </span>
                    )}
                  </div>

                  <p className="text-sm font-semibold text-white">{q.question_text}</p>

                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {q.options.map((opt) => {
                      const isSelected = q.selected_option === opt.option_label;
                      const isCorrect = q.correct_option === opt.option_label;
                      let cls = "border-white/10 bg-white/[0.04] text-slate-300";
                      if (isCorrect) {
                        cls = "border-emerald-400/60 bg-emerald-500/20 font-semibold text-emerald-200";
                      } else if (isSelected && q.is_correct === false) {
                        cls = "border-rose-400/60 bg-rose-500/20 font-semibold text-rose-200";
                      }
                      return (
                        <div key={opt.option_label} className={`rounded-lg border px-3 py-2 text-xs ${cls}`}>
                          <span className="mr-1.5 font-bold text-amber-300">({opt.option_label})</span>
                          {opt.option_text}
                        </div>
                      );
                    })}
                  </div>

                  <div className="mt-3 rounded-xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-xs text-slate-300">
                    <span className="font-bold text-white">Verified Key: </span>
                    {q.answer_display || "Answer not verified"}
                    {q.explanation && <p className="mt-1 text-slate-300">{q.explanation}</p>}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          currentQuestion && (
            <div className="grid gap-5 lg:grid-cols-4">
              <div className="glass-card p-5 sm:p-6 lg:col-span-3">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                    <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-amber-300">
                      Authentic PYQ
                    </span>
                    <span className="rounded-full bg-indigo-500/25 px-2.5 py-0.5 text-indigo-200">
                      {currentQuestion.exam_name} ({currentQuestion.exam_stage}){" "}
                      {currentQuestion.exam_year} • Q.{currentQuestion.question_number}
                    </span>
                    <span className="rounded-full bg-white/10 px-2.5 py-0.5 text-slate-300">
                      {currentQuestion.subject} › {currentQuestion.topic}
                    </span>
                  </div>
                  <span className="text-xs font-bold text-amber-300">
                    Question {currentIdx + 1} / {attempt.total_questions}
                  </span>
                </div>

                <h2 className="text-base font-semibold leading-relaxed text-white">
                  {currentQuestion.question_text}
                </h2>

                <div className="mt-5 space-y-2.5">
                  {currentQuestion.options.map((opt) => {
                    const alreadySubmitted = !!currentQuestion.selected_option;
                    const chosen = alreadySubmitted
                      ? currentQuestion.selected_option === opt.option_label
                      : draftOption === opt.option_label;
                    const isRight =
                      alreadySubmitted && currentQuestion.correct_option === opt.option_label;
                    const isWrongChoice =
                      alreadySubmitted && chosen && currentQuestion.is_correct === false;

                    let style = "border-white/10 bg-white/[0.04] hover:border-indigo-400/50 hover:bg-indigo-500/15";
                    if (isRight) {
                      style = "border-emerald-400 bg-emerald-500/20 ring-1 ring-emerald-400/60";
                    } else if (isWrongChoice) {
                      style = "border-rose-400 bg-rose-500/20 ring-1 ring-rose-400/60";
                    } else if (chosen) {
                      style = "border-amber-400 bg-amber-400/15 ring-1 ring-amber-400/50";
                    }

                    return (
                      <button
                        key={opt.option_label}
                        type="button"
                        disabled={alreadySubmitted}
                        onClick={() => setDraftOption(opt.option_label)}
                        className={`flex min-h-[48px] w-full items-start gap-3 rounded-xl border px-4 py-3 text-left text-sm transition ${style}`}
                      >
                        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-bold text-amber-300">
                          {opt.option_label}
                        </span>
                        <span className="text-slate-100">{opt.option_text}</span>
                      </button>
                    );
                  })}
                </div>

                {currentQuestion.selected_option && (
                  <div
                    className={`mt-5 rounded-xl border p-4 text-sm ${
                      currentQuestion.is_correct === true
                        ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-100"
                        : currentQuestion.is_correct === false
                        ? "border-rose-400/40 bg-rose-500/15 text-rose-100"
                        : "border-amber-400/40 bg-amber-500/15 text-amber-100"
                    }`}
                  >
                    <div className="flex items-center gap-2 font-bold">
                      {currentQuestion.is_correct === true ? (
                        <CheckCircle2 className="h-5 w-5 text-emerald-400" />
                      ) : currentQuestion.is_correct === false ? (
                        <XCircle className="h-5 w-5 text-rose-400" />
                      ) : (
                        <Award className="h-5 w-5 text-amber-300" />
                      )}
                      <span>
                        {currentQuestion.is_correct === true
                          ? "Correct Answer!"
                          : currentQuestion.is_correct === false
                          ? `Incorrect — ${currentQuestion.answer_display}`
                          : currentQuestion.answer_display || "Answer not verified"}
                      </span>
                    </div>
                    {currentQuestion.explanation && (
                      <p className="mt-2 text-xs leading-relaxed opacity-90">
                        {currentQuestion.explanation}
                      </p>
                    )}
                  </div>
                )}

                <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-4">
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={currentIdx === 0}
                      onClick={() => {
                        setCurrentIdx((i) => Math.max(0, i - 1));
                        setDraftOption(null);
                      }}
                      className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10 disabled:opacity-40"
                    >
                      <ChevronLeft className="h-4 w-4" /> Prev
                    </button>
                    <button
                      type="button"
                      disabled={currentIdx >= attempt.questions.length - 1}
                      onClick={() => {
                        setCurrentIdx((i) => Math.min(attempt.questions.length - 1, i + 1));
                        setDraftOption(null);
                      }}
                      className="inline-flex min-h-[40px] items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10 disabled:opacity-40"
                    >
                      Next <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="flex gap-2">
                    {!currentQuestion.selected_option && (
                      <button
                        type="button"
                        disabled={!draftOption || submitting}
                        onClick={handleSubmitAnswer}
                        className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-5 py-2 text-xs font-extrabold text-slate-950 shadow-md hover:brightness-110 disabled:opacity-40"
                      >
                        {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                        Submit Answer
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={handleFinishTest}
                      className="inline-flex min-h-[40px] items-center gap-1.5 rounded-full bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-500"
                    >
                      <Flag className="h-3.5 w-3.5" />
                      Finish
                    </button>
                  </div>
                </div>
              </div>

              <aside className="glass-card p-5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  Progress &amp; Palette
                </h3>
                <div className="mt-3 grid grid-cols-2 gap-2 text-center">
                  <div className="rounded-xl bg-white/[0.05] p-2.5">
                    <div className="text-lg font-extrabold text-white">
                      {attempt.answered_count}/{attempt.total_questions}
                    </div>
                    <div className="text-[11px] text-slate-400">Answered</div>
                  </div>
                  <div className="rounded-xl bg-emerald-500/15 p-2.5">
                    <div className="text-lg font-extrabold text-emerald-300">
                      {Math.round(attempt.score_percentage)}%
                    </div>
                    <div className="text-[11px] text-emerald-200">Accuracy</div>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-5 gap-2">
                  {attempt.questions.map((q, idx) => {
                    let cls = "bg-white/10 text-slate-200 hover:bg-white/20";
                    if (idx === currentIdx) {
                      cls = "bg-amber-400 text-slate-950 ring-2 ring-amber-300/60";
                    } else if (q.is_correct === true) {
                      cls = "bg-emerald-500/30 text-emerald-200";
                    } else if (q.is_correct === false) {
                      cls = "bg-rose-500/30 text-rose-200";
                    } else if (q.selected_option) {
                      cls = "bg-indigo-500/30 text-indigo-200";
                    }
                    return (
                      <button
                        key={q.question_id}
                        type="button"
                        onClick={() => {
                          setCurrentIdx(idx);
                          setDraftOption(null);
                        }}
                        className={`flex h-9 items-center justify-center rounded-lg text-xs font-bold transition ${cls}`}
                      >
                        {idx + 1}
                      </button>
                    );
                  })}
                </div>
              </aside>
            </div>
          )
        )}
      </div>
    </AppLayout>
  );
};
