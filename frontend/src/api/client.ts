import type {
  AdminStats,
  ChapterSummary,
  ChatAskResponse,
  ChatMessage,
  ChatSession,
  DocumentItem,
  KeywordSearchResponse,
  PageContent,
  PracticeFilterOptions,
  PYQQuestionDetail,
  QuestionPaper,
  SubmitAnswerResponse,
  TestAttempt,
  TokenResponse,
  User,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const TOKEN_STORAGE_KEY = "tnpsc_polity_admin_token";
const CLIENT_ID_STORAGE_KEY = "tnpsc_polity_client_id";

export function getClientId(): string {
  let id = localStorage.getItem(CLIENT_ID_STORAGE_KEY);
  if (!id) {
    id =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `client-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(CLIENT_ID_STORAGE_KEY, id);
  }
  return id;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  requireAuth = false
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (requireAuth) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const message =
      typeof data === "object" && data && "detail" in data
        ? typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail)
        : `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return data as T;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    apiRequest<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  getMe: () => apiRequest<User>("/auth/me", { method: "GET" }, true),

  // Student Chat
  listSessions: (clientId: string) =>
    apiRequest<ChatSession[]>(`/chat/sessions?client_id=${encodeURIComponent(clientId)}`),
  createSession: (clientId: string, title = "New Polity Chat") =>
    apiRequest<ChatSession>("/chat/sessions", {
      method: "POST",
      body: JSON.stringify({ client_id: clientId, title }),
    }),
  deleteSession: (sessionId: string, clientId: string) =>
    apiRequest<void>(
      `/chat/sessions/${sessionId}?client_id=${encodeURIComponent(clientId)}`,
      { method: "DELETE" }
    ),
  getSessionMessages: (sessionId: string, clientId: string) =>
    apiRequest<ChatMessage[]>(
      `/chat/sessions/${sessionId}/messages?client_id=${encodeURIComponent(clientId)}`
    ),
  askQuestion: (payload: {
    client_id: string;
    session_id?: string | null;
    message: string;
    subject_filter?: string | null;
    include_pyqs?: boolean;
  }) =>
    apiRequest<ChatAskResponse>("/chat/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  askQuestionStream: async (
    payload: {
      client_id: string;
      session_id?: string | null;
      message: string;
      subject_filter?: string | null;
      include_pyqs?: boolean;
    },
    callbacks: {
      onMeta?: (meta: {
        session: ChatSession;
        source_references: ChatMessage["source_references"];
        related_pyqs: ChatMessage["related_pyqs"];
        external_pyq_topics?: ChatMessage["external_pyq_topics"];
        pyq_notice?: string | null;
      }) => void;
      onDelta?: (delta: string) => void;
    }
  ): Promise<ChatAskResponse> => {
    const response = await fetch(`${API_BASE}/chat/ask/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(payload),
    });

    if (!response.ok || !response.body) {
      let detail = `Request failed with status ${response.status}`;
      try {
        const errJson = await response.json();
        if (errJson && typeof errJson.detail === "string") detail = errJson.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResponse: ChatAskResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let sepIndex = buffer.indexOf("\n\n");
      while (sepIndex !== -1) {
        const rawBlock = buffer.slice(0, sepIndex);
        buffer = buffer.slice(sepIndex + 2);
        sepIndex = buffer.indexOf("\n\n");

        let eventName = "message";
        const dataLines: string[] = [];
        for (const line of rawBlock.split(/\r?\n/)) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }
        if (dataLines.length === 0) continue;
        const parsed = JSON.parse(dataLines.join("\n"));

        if (eventName === "meta" && callbacks.onMeta) {
          callbacks.onMeta(parsed);
        } else if (eventName === "delta" && callbacks.onDelta && typeof parsed.text === "string") {
          callbacks.onDelta(parsed.text);
        } else if (eventName === "done") {
          finalResponse = parsed as ChatAskResponse;
        } else if (eventName === "error") {
          throw new Error(parsed.detail || "Streaming generation failed.");
        }
      }
    }

    if (!finalResponse) {
      throw new Error("Stream ended before completion.");
    }
    return finalResponse;
  },

  // Keyword, Exact Page & Chapter Search
  searchKeywords: (params: {
    q: string;
    subject?: string | null;
    page_from?: number | null;
    page_to?: number | null;
    limit?: number;
  }) => {
    const qs = new URLSearchParams();
    qs.set("q", params.q);
    if (params.subject) qs.set("subject", params.subject);
    if (params.page_from) qs.set("page_from", String(params.page_from));
    if (params.page_to) qs.set("page_to", String(params.page_to));
    if (params.limit) qs.set("limit", String(params.limit));
    return apiRequest<KeywordSearchResponse>(`/search/keywords?${qs.toString()}`);
  },
  getBookPage: (pageNumber: number, subject?: string | null) => {
    const suffix = subject ? `?subject=${encodeURIComponent(subject)}` : "";
    return apiRequest<PageContent>(`/search/page/${pageNumber}${suffix}`);
  },
  listChapters: (subject?: string | null) => {
    const suffix = subject ? `?subject=${encodeURIComponent(subject)}` : "";
    return apiRequest<ChapterSummary[]>(`/search/chapters${suffix}`);
  },

  // Student PYQ Practice Tests
  getPracticeFilters: () => apiRequest<PracticeFilterOptions>("/practice/filters"),
  startPracticeAttempt: (payload: {
    client_id: string;
    mode: "single_practice" | "multi_test";
    exam_name?: string | null;
    exam_year?: number | null;
    subject?: string | null;
    topic?: string | null;
    question_ids?: string[] | null;
    limit?: number;
    randomize?: boolean;
  }) =>
    apiRequest<TestAttempt>("/practice/attempts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPracticeAttempts: (clientId: string) =>
    apiRequest<TestAttempt[]>(`/practice/attempts?client_id=${encodeURIComponent(clientId)}`),
  getPracticeAttempt: (attemptId: string) =>
    apiRequest<TestAttempt>(`/practice/attempts/${attemptId}`),
  submitPracticeAnswer: (attemptId: string, questionId: string, selectedOption: string) =>
    apiRequest<SubmitAnswerResponse>(`/practice/attempts/${attemptId}/answer`, {
      method: "POST",
      body: JSON.stringify({ question_id: questionId, selected_option: selectedOption }),
    }),
  completePracticeAttempt: (attemptId: string) =>
    apiRequest<TestAttempt>(`/practice/attempts/${attemptId}/complete`, { method: "POST" }),

  // Admin: Stats & Textbooks
  getAdminStats: () => apiRequest<AdminStats>("/admin/stats", {}, true),
  listDocuments: () => apiRequest<DocumentItem[]>("/admin/documents", {}, true),
  uploadDocument: (formData: FormData) =>
    apiRequest<DocumentItem>("/admin/documents/upload", { method: "POST", body: formData }, true),
  reprocessDocumentVersion: (documentId: string, versionId: string) =>
    apiRequest<DocumentItem>(
      `/admin/documents/${documentId}/versions/${versionId}/reprocess`,
      { method: "POST" },
      true
    ),
  deleteDocument: (documentId: string) =>
    apiRequest<void>(`/admin/documents/${documentId}`, { method: "DELETE" }, true),

  // Admin: PYQ Papers & Questions
  listPyqPapers: () => apiRequest<QuestionPaper[]>("/admin/pyqs/papers", {}, true),
  uploadPyqPaper: (formData: FormData) =>
    apiRequest<QuestionPaper>(
      "/admin/pyqs/papers/upload",
      { method: "POST", body: formData },
      true
    ),
  reprocessPyqPaper: (paperId: string) =>
    apiRequest<QuestionPaper>(`/admin/pyqs/papers/${paperId}/reprocess`, { method: "POST" }, true),
  deletePyqPaper: (paperId: string) =>
    apiRequest<void>(`/admin/pyqs/papers/${paperId}`, { method: "DELETE" }, true),
  listPyqQuestions: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<PYQQuestionDetail[]>(`/admin/pyqs/questions${suffix}`, {}, true);
  },
  updatePyqQuestion: (questionId: string, payload: Record<string, unknown>) =>
    apiRequest<PYQQuestionDetail>(
      `/admin/pyqs/questions/${questionId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      true
    ),
  deletePyqQuestion: (questionId: string) =>
    apiRequest<void>(`/admin/pyqs/questions/${questionId}`, { method: "DELETE" }, true),
  submitMessageFeedback: (messageId: string, payload: { rating: "up" | "down"; comment?: string }) =>
    apiRequest<import("../types/api").MessageFeedback>(
      `/chat/messages/${messageId}/feedback`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  getObservabilitySummary: () =>
    apiRequest<import("../types/api").ObservabilitySummary>("/admin/observability/summary", {}, true),
  getObservabilityLogs: (params: {
    rating_filter?: "all" | "up" | "down" | "with_comments";
    search?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.rating_filter) qs.set("rating_filter", params.rating_filter);
    if (params.search) qs.set("search", params.search);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<import("../types/api").ObservabilityLogsResponse>(
      `/admin/observability/logs${suffix}`,
      {},
      true
    );
  },
};
