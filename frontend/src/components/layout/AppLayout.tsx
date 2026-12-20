import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  BookOpen,
  ClipboardCheck,
  FileText,
  Home,
  Info,
  Landmark,
  Menu,
  MessageSquareText,
  Rocket,
  Search,
  ShieldCheck,
  Target,
  X,
} from "lucide-react";

import { InstallAppButton } from "./InstallAppButton";

interface AppLayoutProps {
  children: React.ReactNode;
  hideSearch?: boolean;
  customHeaderRight?: React.ReactNode;
  fullHeight?: boolean;
}

const NAV_ITEMS = [
  { label: "Home", to: "/", icon: Home },
  { label: "AI Chat Tutor", to: "/chat", icon: MessageSquareText },
  { label: "Keyword & Page Search", to: "/search", icon: Search },
  { label: "PYQ Practice", to: "/practice", icon: FileText },
  { label: "Mock Tests", to: "/practice?mode=multi_test", icon: ClipboardCheck },
  { label: "Study Materials", to: "/materials", icon: BookOpen },
  { label: "Performance", to: "/performance", icon: BarChart3 },
  { label: "Admin Portal", to: "/admin", icon: ShieldCheck },
  { label: "About", to: "/about", icon: Info },
];

export const AppLayout: React.FC<AppLayoutProps> = ({
  children,
  hideSearch = false,
  customHeaderRight,
  fullHeight = false,
}) => {
  const location = useLocation();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setSearchQuery("");
    // Route natural questions & "explain page N" directly to AI Chat Tutor;
    // route concise keyword/article lookups directly to Keyword & Page Search.
    const looksLikeQuestionOrExplain =
      /\?$/.test(q) ||
      /^(explain|describe|compare|what|why|how|who|which|difference|summarize|tell|list|give)\b/i.test(q) ||
      /\b(\d{1,4}\s*(st|nd|rd|th)\s+page|page\s*(no\.?|#)?\s*\d{1,4})\b/i.test(q);
    if (looksLikeQuestionOrExplain) {
      navigate("/chat", { state: { initialQuery: q } });
    } else {
      navigate(`/search?tab=keywords&q=${encodeURIComponent(q)}`);
    }
  };

  const isNavActive = (to: string) => {
    if (to === "/") return location.pathname === "/";
    if (to.includes("?mode=multi_test")) {
      return location.pathname === "/practice" && location.search.includes("multi_test");
    }
    if (to === "/practice") {
      return location.pathname === "/practice" && !location.search.includes("multi_test");
    }
    return location.pathname.startsWith(to);
  };

  return (
    <div
      className={`cosmic-bg flex w-full text-slate-100 ${
        fullHeight ? "h-[100dvh] overflow-hidden" : "min-h-[100dvh]"
      }`}
    >
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Midnight Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 max-w-[82vw] shrink-0 flex-col border-r border-white/10 bg-[#080B1C]/95 backdrop-blur-xl transition-transform duration-200 lg:sticky lg:top-0 lg:h-[100dvh] lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* Brand Emblem & Tricolor Swoosh */}
        <div className="relative flex flex-col items-center border-b border-white/10 px-4 pb-4 pt-5 text-center">
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
            className="absolute right-3 top-3 flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>

          <Link to="/" onClick={() => setSidebarOpen(false)} className="group flex flex-col items-center">
            <div className="mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-amber-300 via-amber-500 to-yellow-700 text-slate-950 shadow-lg shadow-amber-500/25 ring-2 ring-amber-300/40 transition group-hover:scale-105">
              <Landmark className="h-6 w-6 stroke-[2.2]" />
            </div>
            <div className="text-base font-extrabold tracking-tight text-amber-300">
              Indian Polity
            </div>
            <div className="text-xs font-bold uppercase tracking-widest text-amber-100/90">
              AI Tutor
            </div>
            <p className="mt-1 text-[10px] font-medium tracking-wider text-slate-400">
              Learn • Practice • Crack
            </p>
            {/* Indian Tricolor Ribbon */}
            <div className="mt-2.5 flex h-1 w-28 overflow-hidden rounded-full shadow-sm">
              <div className="flex-1 bg-[#FF9933]" />
              <div className="flex-1 bg-white" />
              <div className="flex-1 bg-[#138808]" />
            </div>
          </Link>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isNavActive(item.to);
            return (
              <Link
                key={item.label}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={`flex min-h-[42px] items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-gradient-to-r from-violet-600 via-indigo-600 to-indigo-700 text-white shadow-md shadow-indigo-600/30 ring-1 ring-white/15"
                    : "text-slate-300 hover:bg-white/[0.06] hover:text-white"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-amber-300" : "text-slate-400"
                  }`}
                />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>

        {/* Bottom Motivational Card */}
        <div className="p-3">
          <div className="relative overflow-hidden rounded-2xl border border-indigo-400/20 bg-gradient-to-b from-[#171B3D] via-[#121634] to-[#1D162C] p-3.5 text-center shadow-lg">
            <div className="mx-auto mb-2 flex h-9 w-9 items-center justify-center rounded-full bg-rose-500/20 text-rose-400 ring-1 ring-rose-400/30">
              <Target className="h-5 w-5" />
            </div>
            <p className="text-xs font-bold leading-snug text-white">
              Your Dream Government Job
            </p>
            <p className="mt-0.5 text-[11px] text-slate-300">is Closer Than You Think!</p>
            <button
              type="button"
              onClick={() => {
                setSidebarOpen(false);
                navigate("/chat");
              }}
              className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-3 py-1.5 text-xs font-extrabold text-slate-950 shadow-md shadow-amber-500/25 transition hover:brightness-110"
            >
              Keep Going! <Rocket className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Right Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Search & Profile Bar */}
        <header className="sticky top-0 z-30 flex shrink-0 items-center justify-between gap-3 border-b border-white/10 bg-[#090D22]/85 px-3 py-3 backdrop-blur-xl sm:px-5">
          <div className="flex min-w-0 flex-1 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-slate-200 hover:bg-white/10 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            {!hideSearch ? (
              <form
                onSubmit={handleGlobalSearch}
                className="relative flex w-full max-w-2xl items-center"
              >
                <Search className="pointer-events-none absolute left-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search keywords (Article 32, Sarkaria) or ask 'Explain page 127'..."
                  className="w-full rounded-full border border-white/15 bg-[#121836]/90 py-2.5 pl-10 pr-4 text-xs text-white placeholder:text-slate-400 transition focus:border-indigo-400/70 focus:bg-[#161D42] focus:outline-none focus:ring-2 focus:ring-indigo-500/25 sm:text-sm"
                />
              </form>
            ) : (
              <div className="min-w-0">
                <h1 className="truncate text-sm font-bold text-white sm:text-base">
                  Indian Polity <span className="text-amber-300">AI Tutor</span>
                </h1>
                <p className="hidden truncate text-xs text-slate-400 sm:block">
                  Grounded strictly in Laxmikanth 8th Ed. &amp; Authentic TNPSC PYQs
                </p>
              </div>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <InstallAppButton />
            {customHeaderRight}
            <Link
              to="/practice"
              title="Practice PYQs"
              className="relative flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-white/5 text-slate-300 transition hover:bg-white/10 hover:text-amber-300"
            >
              <Bell className="h-4 w-4" />
              <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-rose-500 ring-2 ring-[#090D22]" />
            </Link>
            <Link
              to="/admin"
              title="Administrator Portal"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-indigo-600 text-xs font-extrabold text-white shadow-md shadow-indigo-500/30 ring-2 ring-white/15 transition hover:scale-105"
            >
              M
            </Link>
          </div>
        </header>

        {/* Page Content */}
        <div className={fullHeight ? "flex min-h-0 flex-1 flex-col overflow-hidden" : "flex-1"}>
          {children}
        </div>
      </div>
    </div>
  );
};
