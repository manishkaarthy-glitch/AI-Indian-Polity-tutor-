import React from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, BookOpen, ExternalLink, Landmark, Sparkles } from "lucide-react";
import { AppLayout } from "../components/layout/AppLayout";

const LAXMIKANTH_MODULES = [
  {
    part: "Part I — Constitutional Framework",
    chapters: [
      "Historical Background",
      "Making of the Constitution",
      "Salient Features of the Constitution",
      "Preamble of the Constitution",
      "Union and Its Territory",
      "Citizenship",
      "Fundamental Rights",
      "Directive Principles of State Policy",
      "Fundamental Duties",
      "Amendment of the Constitution",
      "Basic Structure of the Constitution",
    ],
  },
  {
    part: "Part II & III — System & Central Government",
    chapters: [
      "Parliamentary System",
      "Federal System",
      "Centre–State Relations",
      "Inter-State Relations",
      "Emergency Provisions",
      "President & Vice-President",
      "Prime Minister & Council of Ministers",
      "Parliament & Parliamentary Committees",
      "Supreme Court & Judicial Review",
    ],
  },
  {
    part: "Part IV–VII — State, Local & Constitutional Bodies",
    chapters: [
      "Governor & Chief Minister",
      "State Legislature & High Courts",
      "Panchayati Raj (73rd Amendment)",
      "Municipalities (74th Amendment)",
      "Election Commission & UPSC / TNPSC",
      "Finance Commission & CAG",
      "Lokpal & Lokayuktas",
      "Anti-Defection Law",
    ],
  },
];

const TNPSCMASTER_TOPICS = [
  { title: "Constitution of India", slug: "constitution-of-india", count: 204 },
  { title: "Preamble to the Constitution", slug: "preamble-to-the-constitution", count: 71 },
  { title: "Fundamental Rights", slug: "fundamental-rights", count: 140 },
  { title: "Directive Principles of State Policy", slug: "directive-principles-of-state-policy", count: 98 },
  { title: "Fundamental Duties", slug: "fundamental-duties", count: 47 },
  { title: "Union Executive", slug: "union-executive", count: 151 },
  { title: "Union Legislature", slug: "union-legislature", count: 212 },
  { title: "State Executive", slug: "state-executive", count: 101 },
  { title: "State Legislature", slug: "state-legislature", count: 88 },
  { title: "Local Government, Panchayat Raj", slug: "local-government-panchayat-raj", count: 158 },
  { title: "Spirit of Federalism", slug: "spirit-of-federalism-centre-state-relationship", count: 140 },
  { title: "Election", slug: "election", count: 165 },
  { title: "Judiciary in India", slug: "judiciary-in-india", count: 189 },
  { title: "Anti-Corruption (Lokpal, Lok Ayukta)", slug: "anti-corruption-measures-lokpal-lok-ayukta", count: 129 },
  { title: "Human Rights Charter", slug: "human-rights-charter", count: 170 },
  { title: "Amendment of the Constitution", slug: "amendment-of-the-constitution", count: 57 },
];

export const MaterialsPage: React.FC = () => {
  const navigate = useNavigate();

  const studyChapter = (chapter: string) => {
    navigate("/chat", {
      state: {
        initialQuery: `Explain ${chapter} from Laxmikanth Indian Polity with important TNPSC exam points.`,
      },
    });
  };

  return (
    <AppLayout>
      <div className="mx-auto w-full max-w-6xl space-y-6 px-3 py-5 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold text-white sm:text-2xl">
              Study with <span className="text-emerald-400">Laxmikanth 8th Edition</span>
            </h1>
            <p className="mt-1 text-xs text-slate-400 sm:text-sm">
              Click any chapter to launch an AI-guided explanation strictly grounded in the book
              with page citations &amp; matching PYQs.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/15 px-3.5 py-1.5 text-xs font-bold text-emerald-300">
            <BookOpen className="h-3.5 w-3.5" /> Primary Source: M. Laxmikanth
          </span>
        </div>

        <div className="grid gap-5 lg:grid-cols-3">
          {LAXMIKANTH_MODULES.map((mod) => (
            <div key={mod.part} className="glass-card p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-amber-300">
                <Landmark className="h-4 w-4 shrink-0" />
                {mod.part}
              </h2>
              <div className="space-y-2">
                {mod.chapters.map((chapter) => (
                  <button
                    key={chapter}
                    type="button"
                    onClick={() => studyChapter(chapter)}
                    className="group flex w-full items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-2.5 text-left text-xs font-medium text-slate-200 transition hover:border-emerald-400/50 hover:bg-emerald-500/15 hover:text-white"
                  >
                    <span className="flex items-center gap-2">
                      <Sparkles className="h-3.5 w-3.5 text-emerald-400 opacity-70 group-hover:opacity-100" />
                      {chapter}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-400 group-hover:text-amber-300" />
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>

        <section className="glass-card p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-white">
                TNPSC Master Indian Polity Syllabus PYQ Topics
              </h2>
              <p className="text-xs text-slate-400">
                Direct topic-wise links to tnpscmaster.in Indian Polity practice sets
              </p>
            </div>
            <a
              href="https://tnpscmaster.in/subjects/indian-polity"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs font-semibold text-amber-300 hover:text-amber-200"
            >
              All 28 Topics <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {TNPSCMASTER_TOPICS.map((t) => (
              <a
                key={t.slug}
                href={`https://tnpscmaster.in/subjects/indian-polity/${t.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center justify-between rounded-xl border border-white/10 bg-[#0B112D] px-3.5 py-3 text-xs transition hover:border-violet-400/60 hover:bg-violet-950/50"
              >
                <div className="min-w-0">
                  <div className="truncate font-bold text-white">{t.title}</div>
                  <div className="mt-0.5 text-[11px] text-amber-300">{t.count} questions</div>
                </div>
                <ExternalLink className="h-3.5 w-3.5 shrink-0 text-violet-300" />
              </a>
            ))}
          </div>
        </section>
      </div>
    </AppLayout>
  );
};
