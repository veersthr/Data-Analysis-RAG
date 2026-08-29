export interface Session {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AskResponse {
  session_id: string;
  sql: string | null;
  results: Record<string, unknown>[];
  explanation: string | null;
  error: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  question?: string;
  answer?: AskResponse;
  pending?: boolean;
  createdAt?: string;
}
