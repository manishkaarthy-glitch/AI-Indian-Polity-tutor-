import React from "react";
import { Award, BookOpen, Lock, ShieldCheck } from "lucide-react";
import { AppLayout } from "../components/layout/AppLayout";

export const AboutPage: React.FC = () => {
  return (
    <AppLayout>
      <div className="mx-auto w-full max-w-4xl space-y-5 px-3 py-5 sm:px-6">
        <div className="glass-card p-6">
          <h1 className="text-2xl font-extrabold text-white">
            About <span className="text-amber-300">Indian Polity AI Tutor</span>
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">
            Built specifically for TNPSC (Group 1, Group 2, Group 2A, Group 4) and UPSC aspirants,
            this Retrieval-Augmented Generation (RAG) platform keeps your preparation accurate,
            grounded, and exam-oriented.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="glass-card p-5">
            <BookOpen className="mb-3 h-6 w-6 text-emerald-400" />
            <h2 className="text-base font-bold text-white">Strict Textbook Grounding</h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Every explanation is generated strictly from administrator-uploaded study materials
              (such as M. Laxmikanth&apos;s Indian Polity 8th Edition) with exact chapter and page
              citations. If a topic is missing, the tutor explicitly says so instead of fabricating.
            </p>
          </div>
          <div className="glass-card p-5">
            <Award className="mb-3 h-6 w-6 text-amber-400" />
            <h2 className="text-base font-bold text-white">Authentic PYQ Separation</h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Previous Year Questions live in a separate database collection with exam year, stage,
              verified answers, and conflict detection—never mixed with textbook chunks or faked.
            </p>
          </div>
          <div className="glass-card p-5">
            <ShieldCheck className="mb-3 h-6 w-6 text-indigo-400" />
            <h2 className="text-base font-bold text-white">Owner-Controlled Knowledge Base</h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Backend-enforced role-based access control ensures only the administrator can upload,
              replace book editions, delete outdated documents, or verify PYQ keys.
            </p>
          </div>
          <div className="glass-card p-5">
            <Lock className="mb-3 h-6 w-6 text-violet-400" />
            <h2 className="text-base font-bold text-white">Multi-Subject Ready</h2>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Designed to expand seamlessly from Indian Polity to History, Geography, Economics, and
              General Science without rebuilding the architecture.
            </p>
          </div>
        </div>
      </div>
    </AppLayout>
  );
};
