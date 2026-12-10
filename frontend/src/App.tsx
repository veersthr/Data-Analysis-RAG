import { useEffect, useState } from "react";
import type { Session as SupabaseSession } from "@supabase/supabase-js";
import { Menu } from "lucide-react";
import { supabase } from "./lib/supabaseClient";
import { AuthScreen } from "./components/AuthScreen";
import { Sidebar } from "./components/Sidebar";
import { ChatWindow } from "./components/ChatWindow";
import { MessageInput } from "./components/MessageInput";
import type { AskResponse, ChatMessage, Session } from "./types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

// Dev-only bypass matching backend's REQUIRE_AUTH flag - set VITE_REQUIRE_AUTH=false to skip
// the login screen entirely during local development. Defaults to required (true) otherwise.
const REQUIRE_AUTH = import.meta.env.VITE_REQUIRE_AUTH !== "false";

interface AuthLike {
  access_token: string;
  user: { email?: string | null };
}

const DEV_SESSION: AuthLike = { access_token: "dev", user: { email: "dev@local" } };

function makeId() {
  return crypto.randomUUID();
}

interface RawMessage {
  id: string;
  role: "user" | "assistant";
  question: string | null;
  sql: string | null;
  results: Record<string, unknown>[];
  explanation: string | null;
  error: string | null;
  created_at: string;
}

function toChatMessage(row: RawMessage, sessionId: string): ChatMessage {
  return {
    id: row.id,
    role: row.role,
    question: row.question ?? undefined,
    createdAt: row.created_at,
    answer:
      row.role === "assistant"
        ? {
            session_id: sessionId,
            sql: row.sql,
            results: row.results,
            explanation: row.explanation,
            error: row.error,
          }
        : undefined,
  };
}

export default function App() {
  const [authSession, setAuthSession] = useState<SupabaseSession | null | undefined>(undefined);

  useEffect(() => {
    if (!REQUIRE_AUTH) return;
    supabase.auth.getSession().then(({ data }) => setAuthSession(data.session));
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      setAuthSession(session);
    });
    return () => listener.subscription.unsubscribe();
  }, []);

  if (!REQUIRE_AUTH) {
    return <ChatApp authSession={DEV_SESSION} />;
  }

  if (authSession === undefined) {
    return <div className="flex min-h-screen items-center justify-center bg-base-50" />;
  }

  if (!authSession) {
    return <AuthScreen />;
  }

  return <ChatApp authSession={authSession} />;
}

function ChatApp({ authSession }: { authSession: AuthLike }) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isThinking, setIsThinking] = useState(false);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const authHeaders = {
    Authorization: `Bearer ${authSession.access_token}`,
  };

  useEffect(() => {
    refreshSessions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function refreshSessions() {
    try {
      const res = await fetch(`${API_BASE_URL}/sessions`, { headers: authHeaders });
      if (res.ok) setSessions(await res.json());
    } catch {
      // Backend unreachable on load - sidebar just stays empty until a retry succeeds.
    }
  }

  function handleNewChat() {
    setActiveSessionId(null);
    setMessages([]);
  }

  async function handleSelectSession(id: string) {
    setActiveSessionId(id);
    setLoadingMessages(true);
    try {
      const res = await fetch(`${API_BASE_URL}/sessions/${id}/messages`, { headers: authHeaders });
      const rows: RawMessage[] = res.ok ? await res.json() : [];
      setMessages(rows.map((r) => toChatMessage(r, id)));
    } catch {
      setMessages([]);
    } finally {
      setLoadingMessages(false);
    }
  }

  async function handleRenameSession(id: string, title: string) {
    setSessions((prev) => prev.map((s) => (s.id === id ? { ...s, title } : s)));
    try {
      await fetch(`${API_BASE_URL}/sessions/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({ title }),
      });
    } catch {
      // Best-effort - local title already updated; a refresh will resync if this failed.
    }
  }

  async function handleDeleteSession(id: string) {
    setSessions((prev) => prev.filter((s) => s.id !== id));
    if (id === activeSessionId) handleNewChat();
    try {
      await fetch(`${API_BASE_URL}/sessions/${id}`, { method: "DELETE", headers: authHeaders });
    } catch {
      // Best-effort - session is gone from the UI either way.
    }
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
  }

  async function handleAsk(question: string) {
    const userMessage: ChatMessage = {
      id: makeId(),
      role: "user",
      question,
      createdAt: new Date().toISOString(),
    };
    const pendingId = makeId();
    const pendingMessage: ChatMessage = { id: pendingId, role: "assistant", pending: true };

    setMessages((prev) => [...prev, userMessage, pendingMessage]);
    setIsThinking(true);

    try {
      const res = await fetch(`${API_BASE_URL}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders },
        body: JSON.stringify({ question, session_id: activeSessionId }),
      });

      let answer: AskResponse;
      if (!res.ok) {
        // e.g. the rate limiter's "try again in N seconds" message.
        const detail = (await res.json().catch(() => null))?.detail;
        answer = {
          session_id: activeSessionId ?? "",
          sql: null,
          results: [],
          explanation: null,
          error: typeof detail === "string" ? detail : `Request failed (${res.status})`,
        };
      } else {
        answer = await res.json();
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.id === pendingId
            ? { ...m, pending: false, answer, createdAt: new Date().toISOString() }
            : m
        )
      );

      if (answer.session_id) {
        if (answer.session_id !== activeSessionId) setActiveSessionId(answer.session_id);
        refreshSessions();
      }
    } catch {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === pendingId
            ? {
                ...m,
                pending: false,
                answer: {
                  session_id: activeSessionId ?? "",
                  sql: null,
                  results: [],
                  explanation: null,
                  error: "Could not reach the server. Is the backend running?",
                },
              }
            : m
        )
      );
    } finally {
      setIsThinking(false);
    }
  }

  const activeTitle = sessions.find((s) => s.id === activeSessionId)?.title ?? "New chat";

  return (
    <div className="flex h-screen overflow-hidden bg-base-50">
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        userEmail={authSession.user.email ?? ""}
        isOpen={sidebarOpen}
        onNewChat={handleNewChat}
        onSelectSession={handleSelectSession}
        onRenameSession={handleRenameSession}
        onDeleteSession={handleDeleteSession}
        onSignOut={handleSignOut}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-3 border-b border-base-200 bg-base-50/80 px-4 py-4 backdrop-blur md:px-6">
          <button
            onClick={() => setSidebarOpen(true)}
            className="shrink-0 rounded-lg p-1.5 text-base-600 hover:bg-base-100 md:hidden"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0">
            <h1 className="truncate font-display text-xl tracking-tight text-base-900">
              {activeTitle}
            </h1>
            <p className="truncate text-xs text-base-500">
              Ask questions about your data, in plain English.
            </p>
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto h-full max-w-3xl px-4">
            {loadingMessages ? (
              <div className="flex h-full items-center justify-center text-sm text-base-400">
                Loading conversation…
              </div>
            ) : (
              <ChatWindow messages={messages} onAsk={handleAsk} />
            )}
          </div>
        </main>

        <MessageInput onAsk={handleAsk} disabled={isThinking} />
      </div>
    </div>
  );
}
