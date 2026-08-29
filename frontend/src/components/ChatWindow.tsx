import { Sparkles } from "lucide-react";
import { MessageBubble } from "./MessageBubble";
import type { ChatMessage } from "../types";

const EXAMPLE_QUESTIONS = [
  "Why did revenue drop in the East region last month?",
  "Who are our top 5 customers by lifetime revenue?",
  "What is our top-selling product by units sold?",
];

interface ChatWindowProps {
  messages: ChatMessage[];
  onAsk: (question: string) => void;
}

export function ChatWindow({ messages, onAsk }: ChatWindowProps) {
  if (messages.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center px-4">
        <div className="w-full max-w-md rounded-2xl border border-base-200 bg-white px-6 py-10 text-center">
          <Sparkles className="mx-auto mb-3 h-6 w-6 text-accent-500" strokeWidth={1.5} />
          <h2 className="font-display text-xl text-base-900 mb-1">Ask your data anything</h2>
          <p className="text-sm text-base-500 mb-6">
            Try one of these, or type your own question below.
          </p>
          <div className="flex flex-col gap-2">
            {EXAMPLE_QUESTIONS.map((q) => (
              <button
                key={q}
                onClick={() => onAsk(q)}
                className="text-left text-sm rounded-lg border border-base-200 bg-base-50 px-4 py-2.5
                           text-base-700 hover:border-accent-300 hover:bg-accent-50 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5 py-6">
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} />
      ))}
    </div>
  );
}
