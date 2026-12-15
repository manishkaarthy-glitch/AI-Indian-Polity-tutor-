import React, { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Award,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Landmark,
  Lightbulb,
  Paperclip,
  Rocket,
  Send,
  Star,
  TrendingUp,
  Trophy,
} from "lucide-react";

import { api, getClientId } from "../api/client";
import { AppLayout } from "../components/layout/AppLayout";

const EXAM_BADGES = ["UPSC", "TNPSC", "TNPSC Group 1", "Group 2", "Group 4", "& More..."];

const POPULAR_TOPICS = [
  { label: "Constitution", query: "Explain the Making and Salient Features of the Indian Constitution." },
  { label: "Parliament", query: "Explain the composition, powers, and functions of the Indian Parliament." },
  { label: "Fundamental Rights", query: "Explain Fundamental Rights under Part III of the Indian Constitution." },
  { label: "DPSP", query: "Explain Directive Principles of State Policy and compare them with Fundamental Rights." },
  { label: "Judiciary", query: "Explain the structure, powers, and Judicial Review of the Supreme Court of India." },
  { label: "President", query: "What are the executive, legislative, and pardoning powers of the President of India?" },
  { label: "Federalism", query: "Explain the federal features and Centre-State relations in India." },
  { label: "Amendments", query: "Explain Article 368 Constitutional Amendment procedure and the Basic Structure Doctrine." },
];

const QUICK_QUESTIONS = [
  { label: "Explain Page 127", query: "Explain page 127 of Laxmikanth Indian Polity completely." },
  { label: "Fundamental Rights", query: "Explain Fundamental Rights with important TNPSC articles." },
  { label: "Articles", query: "List the most important Constitutional Articles for TNPSC Group 1." },
  { label: "Previous Year Questions", query: "Explain Preamble of the Indian Constitution and show related PYQs." },
];

const STUDY_BENCHMARKS = [
  { rank: 1, name: "Priya S", score: "98%", medal: "bg-amber-400 text-slate-950" },
  { rank: 2, name: "Arjun R", score: "96%", medal: "bg-slate-300 text-slate-950" },
  { rank: 3, name: "Deepak M", score: "94%", medal: "bg-orange-400 text-slate-950" },
];

export const HomePage: React.FC = () => {
  const navigate = useNavigate();
  const clientId = useRef(getClientId()).current;

  const [quickInput, setQuickInput] = useState("");
  const [topicsStudied, setTopicsStudied] = useState(0);
  const [pyqsAttempted, setPyqsAttempted] = useState(0);
  const [mockTestsDone, setMockTestsDone] = useState(0);
  const [totalAvailablePyqs, setTotalAvailablePyqs] = useState(0);

  useEffect(() => {
    Promise.all([
      api.listSessions(clientId).catch(() => []),
      api.listPracticeAttempts(clientId).catch(() => []),
      api.getPracticeFilters().catch(() => null),
    ]).then(([sessions, attempts, filters]) => {
      setTopicsStudied(sessions.length);
      const answered = attempts.reduce((acc, a) => acc + (a.answered_count || 0), 0);
      setPyqsAttempted(answered);
      setMockTestsDone(attempts.filter((a) => a.status === "completed").length);
      if (filters) setTotalAvailablePyqs(filters.total_questions);
    });
  }, [clientId]);

  const progressPct = Math.min(
    100,
    Math.max(12, Math.round(((topicsStudied * 4 + pyqsAttempted * 2 + mockTestsDone * 10) / 100) * 100))
  );
  const ringRadius = 38;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringDashOffset = ringCircumference * (1 - progressPct / 100);

  const launchChatWithQuery = (query: string) => {
    const trimmed = query.trim();
    if (!trimmed) {
      navigate("/chat");
      return;
    }
    navigate("/chat", { state: { initialQuery: trimmed } });
  };

  return (
    <AppLayout>
      <div className="mx-auto w-full max-w-[1440px] space-y-5 px-3 py-4 sm:px-5 sm:py-5">
        {/* Main Responsive Grid: Left Main Showcase + Right Progress/Leaderboard Rail */}
        <div className="grid gap-5 xl:grid-cols-12">
          {/* LEFT 9 COLUMNS */}
          <div className="space-y-5 xl:col-span-9">
            {/* HERO BANNER */}
            <section className="relative overflow-hidden rounded-3xl border border-indigo-400/25 bg-[#0D1333] shadow-2xl">
              {/* Background Custom Artwork */}
              <img
                src="/images/hero-parliament.jpg"
                alt="Indian Parliament and Emblem"
                className="pointer-events-none absolute inset-0 h-full w-full object-cover object-right opacity-85"
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).style.display = "none";
                }}
              />
              {/* Left Readability Scrim */}
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#090D24] via-[#0B102E]/90 to-transparent" />

              <div className="relative z-10 max-w-xl px-5 py-6 sm:px-8 sm:py-8">
                <div className="inline-flex items-center gap-2 rounded-full border border-amber-400/30 bg-amber-400/15 px-3 py-1 text-xs font-semibold text-amber-200 backdrop-blur-md">
                  <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                  Your Complete Indian Polity Companion
                </div>

                <h1 className="mt-4 text-3xl font-extrabold leading-tight tracking-tight text-white sm:text-4xl lg:text-5xl">
                  Indian Polity
                  <span className="block bg-gradient-to-r from-amber-300 via-yellow-400 to-orange-400 bg-clip-text text-transparent">
                    AI Tutor
                  </span>
                </h1>

                <p className="mt-3 text-sm font-medium text-slate-200 sm:text-base">
                  Understand Concepts • Practice PYQs • Ace Your Exam
                </p>

                <div className="mt-4 flex flex-wrap gap-1.5">
                  {EXAM_BADGES.map((badge) => (
                    <span
                      key={badge}
                      className="rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-[11px] font-semibold text-slate-100 backdrop-blur-sm"
                    >
                      {badge}
                    </span>
                  ))}
                </div>

                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={() => navigate("/chat")}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-yellow-400 to-orange-400 px-6 py-2.5 text-sm font-extrabold text-slate-950 shadow-lg shadow-amber-500/30 transition hover:scale-[1.02] hover:brightness-110"
                  >
                    Start Learning <ArrowRight className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => navigate("/search")}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-amber-400/35 bg-amber-400/15 px-5 py-2.5 text-sm font-semibold text-amber-200 backdrop-blur-md transition hover:bg-amber-400/25"
                  >
                    Keyword &amp; Page Search
                  </button>
                  <button
                    type="button"
                    onClick={() => navigate("/practice")}
                    className="inline-flex min-h-[44px] items-center gap-2 rounded-full border border-white/20 bg-white/10 px-5 py-2.5 text-sm font-semibold text-white backdrop-blur-md transition hover:bg-white/20"
                  >
                    Practice PYQs
                  </button>
                </div>
              </div>
            </section>

            {/* 4 COLORFUL GRADIENT FEATURE CARDS */}
            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {/* Card 1: AI Chat Tutor (Royal Blue) */}
              <button
                type="button"
                onClick={() => navigate("/chat")}
                className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-blue-400/30 bg-gradient-to-b from-blue-600/80 via-blue-800/80 to-[#0B173D] p-4 text-left shadow-xl transition hover:-translate-y-1 hover:border-blue-300/60"
              >
                <div className="mb-3 flex h-28 items-center justify-center overflow-hidden rounded-xl bg-blue-950/50">
                  <img
                    src="/images/card-ai-bot.jpg"
                    alt="AI Chat Tutor"
                    className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                  />
                </div>
                <div>
                  <h2 className="text-base font-bold text-white">AI Chat Tutor</h2>
                  <p className="mt-1 text-xs leading-relaxed text-blue-100/85">
                    Ask anything about Indian Polity and get grounded answers from Laxmikanth!
                  </p>
                </div>
                <div className="mt-3 flex justify-end">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition group-hover:bg-white group-hover:text-blue-900">
                    <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </button>

              {/* Card 2: Study with Laxmikanth (Emerald Green) */}
              <button
                type="button"
                onClick={() => navigate("/materials")}
                className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-emerald-400/30 bg-gradient-to-b from-emerald-600/80 via-emerald-800/80 to-[#06241B] p-4 text-left shadow-xl transition hover:-translate-y-1 hover:border-emerald-300/60"
              >
                <div className="mb-3 flex h-28 items-center justify-center overflow-hidden rounded-xl bg-emerald-950/50">
                  <img
                    src="/images/card-laxmikanth.jpg"
                    alt="Study with Laxmikanth"
                    className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                  />
                </div>
                <div>
                  <h2 className="text-base font-bold text-white">Study with Laxmikanth</h2>
                  <p className="mt-1 text-xs leading-relaxed text-emerald-100/85">
                    Learn key concepts with 8th Edition chapter-wise notes &amp; page citations.
                  </p>
                </div>
                <div className="mt-3 flex justify-end">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition group-hover:bg-white group-hover:text-emerald-900">
                    <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </button>

              {/* Card 3: TNPSC & UPSC PYQs (Electric Purple) */}
              <button
                type="button"
                onClick={() => navigate("/practice")}
                className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-violet-400/30 bg-gradient-to-b from-violet-600/85 via-purple-800/85 to-[#1A0D3D] p-4 text-left shadow-xl transition hover:-translate-y-1 hover:border-violet-300/60"
              >
                <div className="mb-3 flex h-28 items-center justify-center rounded-xl bg-violet-950/60">
                  <div className="flex flex-col items-center gap-1 rounded-2xl border border-violet-300/30 bg-gradient-to-br from-violet-400/30 to-fuchsia-600/30 px-6 py-4 shadow-lg transition group-hover:scale-105">
                    <FileText className="h-8 w-8 text-white" />
                    <span className="text-xs font-extrabold tracking-widest text-amber-300">
                      PYQ
                    </span>
                  </div>
                </div>
                <div>
                  <h2 className="text-base font-bold text-white">TNPSC &amp; UPSC PYQs</h2>
                  <p className="mt-1 text-xs leading-relaxed text-violet-100/85">
                    Explore authentic previous year questions with verified answers &amp; topics.
                  </p>
                </div>
                <div className="mt-3 flex justify-end">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition group-hover:bg-white group-hover:text-violet-900">
                    <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </button>

              {/* Card 4: Mock Tests (Warm Amber Gold) */}
              <button
                type="button"
                onClick={() => navigate("/practice?mode=multi_test")}
                className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-amber-400/30 bg-gradient-to-b from-amber-600/85 via-amber-800/80 to-[#291705] p-4 text-left shadow-xl transition hover:-translate-y-1 hover:border-amber-300/60"
              >
                <div className="mb-3 flex h-28 items-center justify-center rounded-xl bg-amber-950/60">
                  <div className="flex flex-col items-center gap-1 rounded-2xl border border-amber-300/30 bg-gradient-to-br from-amber-400/30 to-orange-600/30 px-6 py-4 shadow-lg transition group-hover:scale-105">
                    <ClipboardCheck className="h-8 w-8 text-amber-200" />
                    <span className="text-xs font-extrabold tracking-wider text-white">
                      TEST
                    </span>
                  </div>
                </div>
                <div>
                  <h2 className="text-base font-bold text-white">Mock Tests</h2>
                  <p className="mt-1 text-xs leading-relaxed text-amber-100/85">
                    Take topic-wise &amp; full-length PYQ tests with instant score reports.
                  </p>
                </div>
                <div className="mt-3 flex justify-end">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/15 text-white transition group-hover:bg-white group-hover:text-amber-950">
                    <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </button>
            </section>

            {/* POPULAR TOPICS GRID */}
            <section className="glass-card p-4 sm:p-5">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
                  <h2 className="text-base font-bold text-white">Popular Topics</h2>
                </div>
                <Link
                  to="/materials"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-300 transition hover:text-amber-300"
                >
                  View All <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {POPULAR_TOPICS.map((topic) => (
                  <button
                    key={topic.label}
                    type="button"
                    onClick={() => launchChatWithQuery(topic.query)}
                    className="group flex min-h-[48px] items-center gap-2.5 rounded-xl border border-white/10 bg-[#141B3D]/90 px-3 py-2.5 text-left transition hover:border-amber-400/50 hover:bg-indigo-900/50"
                  >
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-400/15 text-amber-300 ring-1 ring-amber-400/30 transition group-hover:bg-amber-400 group-hover:text-slate-950">
                      <Landmark className="h-4 w-4" />
                    </div>
                    <span className="truncate text-xs font-semibold text-slate-100 sm:text-sm">
                      {topic.label}
                    </span>
                  </button>
                ))}
              </div>
            </section>
          </div>

          {/* RIGHT 3 COLUMNS: PROGRESS + LEADERBOARD + PROMO */}
          <aside className="space-y-5 xl:col-span-3">
            {/* Your Progress Ring Widget */}
            <div className="glass-card p-5">
              <div className="mb-4 flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-violet-400" />
                <h2 className="text-base font-bold text-white">Your Progress</h2>
              </div>

              <div className="flex items-center gap-4">
                {/* Circular Progress SVG */}
                <div className="relative flex h-24 w-24 shrink-0 items-center justify-center">
                  <svg className="h-24 w-24 -rotate-90" viewBox="0 0 96 96">
                    <circle
                      cx="48"
                      cy="48"
                      r={ringRadius}
                      stroke="rgba(255,255,255,0.1)"
                      strokeWidth="8"
                      fill="none"
                    />
                    <defs>
                      <linearGradient id="progressRingGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="#38BDF8" />
                        <stop offset="50%" stopColor="#FBBF24" />
                        <stop offset="100%" stopColor="#F97316" />
                      </linearGradient>
                    </defs>
                    <circle
                      cx="48"
                      cy="48"
                      r={ringRadius}
                      stroke="url(#progressRingGrad)"
                      strokeWidth="8"
                      strokeLinecap="round"
                      fill="none"
                      strokeDasharray={ringCircumference}
                      strokeDashoffset={ringDashOffset}
                    />
                  </svg>
                  <span className="absolute text-lg font-extrabold text-white">
                    {progressPct}%
                  </span>
                </div>

                <div className="space-y-2 text-xs">
                  <div className="flex items-center gap-2 text-slate-200">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                    <div>
                      <div className="text-[11px] text-slate-400">Topics Studied</div>
                      <div className="font-bold text-white">{topicsStudied} / 28</div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-slate-200">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                    <div>
                      <div className="text-[11px] text-slate-400">PYQs Attempted</div>
                      <div className="font-bold text-white">
                        {pyqsAttempted} {totalAvailablePyqs > 0 ? `/ ${totalAvailablePyqs}` : ""}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-slate-200">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                    <div>
                      <div className="text-[11px] text-slate-400">Mock Tests</div>
                      <div className="font-bold text-white">{mockTestsDone} completed</div>
                    </div>
                  </div>
                </div>
              </div>

              <button
                type="button"
                onClick={() => navigate("/performance")}
                className="mt-5 flex min-h-[42px] w-full items-center justify-center gap-2 rounded-full bg-gradient-to-r from-violet-600 to-indigo-600 px-4 py-2 text-xs font-bold text-white shadow-lg shadow-indigo-600/30 transition hover:brightness-110"
              >
                View Detailed Report <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Leaderboard / Aspirant Benchmarks */}
            <div className="glass-card p-5">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Trophy className="h-4 w-4 text-amber-400" />
                  <h2 className="text-base font-bold text-white">Top Benchmarks</h2>
                </div>
                <Link
                  to="/performance"
                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-300 hover:text-amber-300"
                >
                  View All <ArrowRight className="h-3 w-3" />
                </Link>
              </div>

              <div className="space-y-2.5">
                {STUDY_BENCHMARKS.map((row) => (
                  <div
                    key={row.rank}
                    className="flex items-center justify-between rounded-xl border border-white/5 bg-white/[0.04] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-extrabold ${row.medal}`}
                      >
                        {row.rank}
                      </span>
                      <span className="font-semibold text-slate-100">{row.name}</span>
                    </div>
                    <span className="font-extrabold text-amber-300">{row.score}</span>
                  </div>
                ))}
              </div>

              <div className="mt-4 rounded-xl border border-amber-400/20 bg-amber-400/10 px-3 py-2.5 text-center text-xs font-semibold italic text-amber-200">
                &ldquo;Study Smart, Score High!&rdquo;
              </div>
            </div>

            {/* Prepare for UPSC, TNPSC & More Banner */}
            <div className="relative overflow-hidden rounded-2xl border border-violet-400/30 bg-gradient-to-br from-violet-700/80 via-indigo-900/90 to-[#141038] p-5 shadow-xl">
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-400/20 text-amber-300 ring-1 ring-amber-400/40">
                  <Rocket className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-sm font-extrabold leading-snug text-white">
                    Prepare for UPSC, TNPSC &amp; More
                  </h3>
                  <p className="mt-1 text-xs text-indigo-200">
                    Your Success, Our Mission
                  </p>
                  <button
                    type="button"
                    onClick={() => navigate("/chat")}
                    className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-4 py-1.5 text-xs font-extrabold text-slate-950 shadow-md transition hover:brightness-110"
                  >
                    Let&apos;s Begin <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </aside>
        </div>

        {/* BOTTOM QUICK-ASK BAR (Matches Reference Mockup) */}
        <section className="glass-card flex flex-col gap-3 p-3 sm:p-4 lg:flex-row lg:items-center lg:justify-between">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              launchChatWithQuery(quickInput);
            }}
            className="flex flex-1 items-center gap-2 rounded-full border border-white/15 bg-[#0A0F29] px-3 py-1.5 focus-within:border-indigo-400/70 focus-within:ring-2 focus-within:ring-indigo-500/25"
          >
            <Paperclip className="ml-1 h-4 w-4 shrink-0 text-slate-400" />
            <input
              type="text"
              value={quickInput}
              onChange={(e) => setQuickInput(e.target.value)}
              placeholder="Ask a question about Indian Polity..."
              className="w-full bg-transparent px-2 py-1.5 text-sm text-white placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              aria-label="Ask Indian Polity AI Tutor"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-r from-indigo-500 to-violet-600 text-white shadow-md shadow-indigo-600/40 transition hover:scale-105 hover:brightness-110"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-300">
              <Lightbulb className="h-3.5 w-3.5" /> Quick Questions:
            </span>
            {QUICK_QUESTIONS.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => launchChatWithQuery(item.query)}
                className="rounded-full border border-white/15 bg-white/[0.06] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-amber-400/50 hover:bg-amber-400/15 hover:text-amber-200"
              >
                {item.label}
              </button>
            ))}
          </div>
        </section>

        {/* Subtle Authentic Grounding Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <Award className="h-3.5 w-3.5 text-amber-400" />
            Strictly grounded in Laxmikanth 8th Edition &amp; verified TNPSC Previous Year Questions
          </span>
          <a
            href="https://tnpscmaster.in/subjects/indian-polity"
            target="_blank"
            rel="noopener noreferrer"
            className="text-indigo-300 hover:text-amber-300"
          >
            TNPSC Master Polity Syllabus →
          </a>
        </div>
      </div>
    </AppLayout>
  );
};
