import React, { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Check,
  Copy,
  History,
  Landmark,
  Loader2,
  MessageSquare,
  Plus,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";

import { api, getClientId } from "../api/client";
import { CitationCard } from "../components/chat/CitationCard";
import { ResponseFeedbackBar } from "../components/chat/ResponseFeedbackBar";
import { PYQInlineCard } from "../components/chat/PYQInlineCard";
import { AppLayout } from "../components/layout/AppLayout";
import type { ChatMessage, ChatSession } from "../types/api";

const SUGGESTED_QUESTIONS = [
  "Explain Fundamental Rights.",
  "Explain page 127 of Laxmikanth Indian Polity completely.",
  "Difference between Fundamental Rights and DPSPs.",
  "Explain the basic structure doctrine.",
];

const FOLLOWUP_CHIPS = [
  "Explain this in simpler beginner-friendly terms",
  "Generate short TNPSC revision notes for this",
  "Give 3 practice MCQs based on this topic",
];

const SUBJECT_FILTERS = [
  "All Subjects",
  "Indian Polity",
  "History",
  "Geography",
  "Economics",
  "General Science",
];

export const ChatPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const clientId = useRef(getClientId()).current;
  const incomingQuery = (location.state as { initialQuery?: string } | null)?.initialQuery;
  const consumedInitialRef = useRef(false);

  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [subjectFilter, setSubjectFilter] = useState("All Subjects");
  const [sending, setSending] = useState(false);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const fetchSessions = async () => {
    try {
      const list = await api.listSessions(clientId);
      setSessions(list);
    } catch {
      // backend may be starting
    }
  };

  useEffect(() => {
    fetchSessions();
  }, []);

  useEffect(() => {
    if (incomingQuery && !consumedInitialRef.current) {
      consumedInitialRef.current = true;
      sendMessage(incomingQuery);
      navigate(location.pathname, { replace: true, state: {} });
    }
  }, [incomingQuery]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 144)}px`;
  }, [input]);

  const loadSession = async (sessionId: string) => {
    setActiveSessionId(sessionId);
    setHistoryOpen(false);
    setLoadingMessages(true);
    setError(null);
    try {
      const msgs = await api.getSessionMessages(sessionId, clientId);
      setMessages(msgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    } finally {
      setLoadingMessages(false);
    }
  };

  const handleNewChat = () => {
    setActiveSessionId(null);
    setMessages([]);
    setError(null);
    setHistoryOpen(false);
  };

  const handleDeleteSession = async (e: React.MouseEvent, sessionId: string) => {
    e.stopPropagation();
    try {
      await api.deleteSession(sessionId, clientId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        handleNewChat();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete chat.");
    }
  };

  const handleCopy = async (id: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedId(id);
      setTimeout(() => setCopiedId((curr) => (curr === id ? null : curr)), 1800);
    } catch {
      // ignore
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const query = (textOverride ?? input).trim();
    if (!query || sending) return;

    setInput("");
    setError(null);
    setSending(true);

    const optimisticUser: ChatMessage = {
      id: `temp-user-${Date.now()}`,
      session_id: activeSessionId || "pending",
      role: "user",
      content: query,
      source_references: [],
      related_pyqs: [],
      is_grounded: true,
      created_at: new Date().toISOString(),
    };
    const streamingId = `temp-assistant-${Date.now()}`;
    let streamStarted = false;
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await api.askQuestionStream(
        {
          client_id: clientId,
          session_id: activeSessionId,
          message: query,
          subject_filter: subjectFilter === "All Subjects" ? null : subjectFilter,
          include_pyqs: true,
        },
        {
          onMeta: (meta) => {
            setActiveSessionId(meta.session.id);
            streamStarted = true;
            setMessages((prev) => {
              const withoutStream = prev.filter((m) => m.id !== streamingId);
              return [
                ...withoutStream,
                {
                  id: streamingId,
                  session_id: meta.session.id,
                  role: "assistant",
                  content: "",
                  source_references: meta.source_references || [],
                  related_pyqs: meta.related_pyqs || [],
                  external_pyq_topics: meta.external_pyq_topics || [],
                  pyq_notice: meta.pyq_notice ?? null,
                  is_grounded: true,
                  created_at: new Date().toISOString(),
                },
              ];
            });
          },
          onDelta: (delta) => {
            if (!streamStarted) {
              streamStarted = true;
              setMessages((prev) => [
                ...prev,
                {
                  id: streamingId,
                  session_id: activeSessionId || "pending",
                  role: "assistant",
                  content: delta,
                  source_references: [],
                  related_pyqs: [],
                  is_grounded: true,
                  created_at: new Date().toISOString(),
                },
              ]);
              return;
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === streamingId ? { ...m, content: m.content + delta } : m
              )
            );
          },
        }
      );

      setActiveSessionId(res.session.id);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id && m.id !== streamingId),
        res.user_message,
        res.assistant_message,
      ]);

      setSessions((prev) => {
        const without = prev.filter((s) => s.id !== res.session.id);
        return [res.session, ...without];
      });
    } catch (err) {
      setMessages((prev) =>
        prev.filter((m) => m.id !== optimisticUser.id && m.id !== streamingId)
      );
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while generating the answer."
      );
    } finally {
      setSending(false);
    }
  };

  const handlePracticePyqs = (questionIds: string[]) => {
    navigate("/practice", { state: { questionIds } });
  };

  return (
    <AppLayout
      hideSearch
      fullHeight
      customHeaderRight={
        <div className="flex items-center gap-2">
          <select
            aria-label="Subject filter"
            value={subjectFilter}
            onChange={(e) => setSubjectFilter(e.target.value)}
            className="hidden rounded-full border border-white/15 bg-[#121836] px-3 py-1.5 text-xs font-medium text-slate-200 focus:border-indigo-400 focus:outline-none md:block"
          >
            {SUBJECT_FILTERS.map((subj) => (
              <option key={subj} value={subj} className="bg-[#0B102B]">
                {subj}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setHistoryOpen((prev) => !prev)}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 text-xs font-semibold text-slate-200 hover:bg-white/10 xl:hidden"
          >
            <History className="h-3.5 w-3.5 text-amber-300" />
            <span className="hidden sm:inline">History</span>
          </button>
          <button
            type="button"
            onClick={handleNewChat}
            className="inline-flex h-9 items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-orange-400 px-3.5 text-xs font-extrabold text-slate-950 shadow-sm hover:brightness-110"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Chat</span>
          </button>
        </div>
      }
    >
      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Main Conversation Stream */}
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <main className="flex-1 overflow-y-auto px-3 py-5 sm:px-6 sm:py-6">
            <div className="mx-auto w-full max-w-3xl">
              {loadingMessages ? (
                <div className="flex items-center justify-center py-20 text-sm text-slate-400">
                  <Loader2 className="mr-2 h-5 w-5 animate-spin text-amber-400" />
                  Loading conversation...
                </div>
              ) : messages.length === 0 ? (
                <div className="py-8 text-center sm:py-12">
                  <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 via-violet-600 to-amber-500 text-white shadow-xl shadow-indigo-600/30 ring-2 ring-white/15">
                    <Sparkles className="h-8 w-8" />
                  </div>
                  <h2 className="text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
                    Welcome to <span className="text-amber-300">TNPSC Polity AI</span>!
                  </h2>
                  <p className="mx-auto mt-2.5 max-w-xl text-sm leading-relaxed text-slate-300">
                    Your personal Indian Polity learning assistant. Ask anything about the Indian
                    Constitution, Parliament, Fundamental Rights, Judiciary, Constitutional
                    Amendments, and more.
                  </p>

                  <div className="mt-7 grid gap-3 text-left sm:grid-cols-2">
                    {SUGGESTED_QUESTIONS.map((q) => (
                      <button
                        key={q}
                        type="button"
                        onClick={() => sendMessage(q)}
                        className="rounded-2xl border border-white/10 bg-[#111738]/90 p-4 text-sm font-medium text-slate-100 shadow-lg transition hover:border-amber-400/50 hover:bg-indigo-900/50"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="space-y-5">
                  {messages.map((msg, idx) => {
                    const isLatestAssistant =
                      msg.role === "assistant" && idx === messages.length - 1;
                    return (
                      <div
                        key={msg.id}
                        className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                      >
                        {msg.role === "user" ? (
                          <div className="max-w-[90%] rounded-2xl rounded-br-sm bg-gradient-to-r from-indigo-600 to-violet-600 px-4 py-3 text-sm font-medium leading-relaxed text-white shadow-lg sm:max-w-[80%]">
                            {msg.content}
                          </div>
                        ) : (
                          <div className="glass-card w-full min-w-0 p-4 sm:p-5">
                            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-amber-400/20 text-amber-300 ring-1 ring-amber-400/30">
                                  <Landmark className="h-3.5 w-3.5" />
                                </div>
                                <span className="text-xs font-bold text-white">
                                  Indian Polity AI Tutor
                                </span>
                                {!msg.is_grounded && (
                                  <span className="rounded-full bg-white/10 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                                    Not in uploaded sources
                                  </span>
                                )}
                              </div>
                              <button
                                type="button"
                                onClick={() => handleCopy(msg.id, msg.content)}
                                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-400 transition hover:bg-white/10 hover:text-white"
                              >
                                {copiedId === msg.id ? (
                                  <>
                                    <Check className="h-3.5 w-3.5 text-emerald-400" /> Copied
                                  </>
                                ) : (
                                  <>
                                    <Copy className="h-3.5 w-3.5" /> Copy
                                  </>
                                )}
                              </button>
                            </div>

                            <div className="markdown-body text-sm">
                              <ReactMarkdown
                                remarkPlugins={[remarkGfm]}
                                components={{
                                  table: ({ children }) => (
                                    <div className="table-scroll">
                                      <table>{children}</table>
                                    </div>
                                  ),
                                }}
                              >
                                {msg.content}
                              </ReactMarkdown>
                            </div>

                            <CitationCard sources={msg.source_references} />
                            {msg.role === "assistant" && (
                              <ResponseFeedbackBar
                                messageId={msg.id}
                                initialFeedback={msg.feedback}
                              />
                            )}

                            <PYQInlineCard
                              pyqs={msg.related_pyqs}
                              externalTopics={msg.external_pyq_topics}
                              notice={msg.pyq_notice}
                              onPracticePyqs={handlePracticePyqs}
                            />

                            {isLatestAssistant && msg.is_grounded && !sending && (
                              <div className="mt-4 flex flex-wrap gap-1.5 border-t border-white/10 pt-3">
                                {FOLLOWUP_CHIPS.map((chip) => (
                                  <button
                                    key={chip}
                                    type="button"
                                    onClick={() => sendMessage(chip)}
                                    className="rounded-full border border-white/15 bg-white/[0.06] px-3 py-1.5 text-[11px] font-medium text-slate-200 transition hover:border-amber-400/50 hover:bg-amber-400/15 hover:text-amber-200"
                                  >
                                    {chip}
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}

                  {sending &&
                    !messages.some(
                      (m) => m.id.startsWith("temp-assistant-") && m.content.length > 0
                    ) && (
                      <div className="flex justify-start">
                        <div className="glass-card flex items-center gap-3 px-5 py-4 text-xs text-slate-200 sm:text-sm">
                          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-400" />
                          <span>Searching Laxmikanth &amp; TNPSC PYQ knowledge bases...</span>
                        </div>
                      </div>
                    )}
                  <div ref={bottomRef} />
                </div>
              )}
            </div>
          </main>

          {/* Bottom Chat Input */}
          <footer className="shrink-0 border-t border-white/10 bg-[#090D22]/90 px-3 py-3 backdrop-blur-xl sm:px-6">
            <div className="mx-auto w-full max-w-3xl">
              {error && (
                <div className="mb-2 rounded-xl border border-rose-500/40 bg-rose-950/60 px-3.5 py-2 text-xs font-medium text-rose-200">
                  {error}
                </div>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sendMessage();
                }}
                className="flex items-end gap-2 rounded-2xl border border-white/15 bg-[#111738] p-2 focus-within:border-indigo-400/70 focus-within:ring-2 focus-within:ring-indigo-500/25"
              >
                <textarea
                  ref={textareaRef}
                  rows={1}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      sendMessage();
                    }
                  }}
                  placeholder="Ask anything or request a specific page (e.g., 'Explain the 127th page in Laxmikanth')..."
                  className="max-h-36 flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-white placeholder:text-slate-400 focus:outline-none"
                  disabled={sending}
                />
                <button
                  type="submit"
                  disabled={sending || !input.trim()}
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-r from-indigo-500 to-violet-600 text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
                  aria-label="Send message"
                >
                  {sending ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                </button>
              </form>
              <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-slate-400">
                <span>
                  Tip: Ask <span className="text-amber-300">&ldquo;Explain page 127&rdquo;</span> or{" "}
                  <span className="text-amber-300">&ldquo;Explain 25th page in Laxmikanth&rdquo;</span> for a full page walkthrough.
                </span>
                <Link
                  to="/search"
                  className="font-semibold text-indigo-300 transition hover:text-amber-300"
                >
                  Open Keyword &amp; Page Search →
                </Link>
              </div>
            </div>
          </footer>
        </div>

        {/* Right Chat History Rail (Desktop Sticky / Mobile Drawer) */}
        {historyOpen && (
          <div
            className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm xl:hidden"
            onClick={() => setHistoryOpen(false)}
          />
        )}
        <aside
          className={`fixed inset-y-0 right-0 z-50 flex w-72 max-w-[85vw] shrink-0 flex-col border-l border-white/10 bg-[#0A0E24]/95 p-4 backdrop-blur-xl transition-transform duration-200 xl:static xl:translate-x-0 ${
            historyOpen ? "translate-x-0" : "translate-x-full"
          }`}
        >
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
              <History className="h-4 w-4 text-amber-400" />
              Chat History
            </div>
            <button
              type="button"
              onClick={() => setHistoryOpen(false)}
              className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white xl:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="flex-1 space-y-1.5 overflow-y-auto">
            {sessions.length === 0 ? (
              <p className="rounded-xl border border-white/5 bg-white/[0.03] p-3 text-xs text-slate-400">
                Your Polity study sessions will appear here automatically.
              </p>
            ) : (
              sessions.map((session) => (
                <div
                  key={session.id}
                  onClick={() => loadSession(session.id)}
                  className={`group flex cursor-pointer items-center justify-between rounded-xl px-3 py-2.5 text-xs transition ${
                    activeSessionId === session.id
                      ? "bg-indigo-600/35 font-semibold text-white ring-1 ring-indigo-400/40"
                      : "text-slate-300 hover:bg-white/[0.06] hover:text-white"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <MessageSquare className="h-3.5 w-3.5 shrink-0 text-amber-300/80" />
                    <span className="truncate">{session.title}</span>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => handleDeleteSession(e, session.id)}
                    title="Delete chat"
                    className="rounded p-1 text-slate-400 opacity-100 hover:bg-white/10 hover:text-rose-400 xl:opacity-0 xl:group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </aside>
      </div>
    </AppLayout>
  );
};
