import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Award, BarChart3, CheckCircle2, MessageSquare, PlayCircle } from "lucide-react";

import { api, getClientId } from "../api/client";
import { AppLayout } from "../components/layout/AppLayout";
import type { ChatSession, TestAttempt } from "../types/api";

export const PerformancePage: React.FC = () => {
  const clientId = useRef(getClientId()).current;
  const [attempts, setAttempts] = useState<TestAttempt[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);

  useEffect(() => {
    Promise.all([
      api.listPracticeAttempts(clientId).catch(() => []),
      api.listSessions(clientId).catch(() => []),
    ]).then(([att, sess]) => {
      setAttempts(att);
      setSessions(sess);
    });
  }, [clientId]);

  const totalAnswered = attempts.reduce((acc, a) => acc + a.answered_count, 0);
  const totalCorrect = attempts.reduce((acc, a) => acc + a.correct_count, 0);
  const avgAccuracy =
    totalAnswered > 0 ? Math.round((totalCorrect / totalAnswered) * 100) : 0;

  return (
    <AppLayout>
      <div className="mx-auto w-full max-w-5xl space-y-6 px-3 py-5 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold text-white sm:text-2xl">
              Your <span className="text-amber-300">Performance &amp; Study Report</span>
            </h1>
            <p className="mt-1 text-xs text-slate-400 sm:text-sm">
              Track your Indian Polity sessions, PYQ accuracy, and completed mock tests
            </p>
          </div>
          <Link
            to="/practice"
            className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-4 py-2 text-xs font-extrabold text-slate-950"
          >
            <PlayCircle className="h-4 w-4" /> Take a PYQ Test
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div className="glass-card p-5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
              <MessageSquare className="h-4 w-4 text-indigo-400" /> AI Tutor Sessions
            </div>
            <div className="mt-2 text-3xl font-extrabold text-white">{sessions.length}</div>
          </div>
          <div className="glass-card p-5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" /> PYQs Answered
            </div>
            <div className="mt-2 text-3xl font-extrabold text-emerald-300">
              {totalCorrect} / {totalAnswered}
            </div>
          </div>
          <div className="glass-card p-5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-400">
              <Award className="h-4 w-4 text-amber-400" /> Overall Accuracy
            </div>
            <div className="mt-2 text-3xl font-extrabold text-amber-300">{avgAccuracy}%</div>
          </div>
        </div>

        <div className="glass-card p-5">
          <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-white">
            <BarChart3 className="h-4 w-4 text-violet-400" /> Practice Test History
          </h2>
          {attempts.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-400">
              No completed tests yet. Start a PYQ drill in the Practice Arena to build your
              performance report!
            </p>
          ) : (
            <div className="space-y-3">
              {attempts.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3"
                >
                  <div>
                    <div className="text-sm font-bold text-white">{a.title}</div>
                    <div className="text-xs text-slate-400">
                      {new Date(a.started_at).toLocaleString()} • {a.answered_count}/
                      {a.total_questions} answered
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="rounded-full bg-amber-400/20 px-3 py-1 text-xs font-extrabold text-amber-300">
                      {Math.round(a.score_percentage)}%
                    </span>
                    <span className="rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-semibold uppercase text-slate-300">
                      {a.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppLayout>
  );
};
