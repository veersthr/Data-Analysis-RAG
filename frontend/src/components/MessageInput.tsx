import { useState, type FormEvent } from "react";
import { Send } from "lucide-react";

interface MessageInputProps {
  onAsk: (question: string) => void;
  disabled: boolean;
}

export function MessageInput({ onAsk, disabled }: MessageInputProps) {
  const [input, setInput] = useState("");

  function submit(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || disabled) return;
    onAsk(trimmed);
    setInput("");
  }

  return (
    <form onSubmit={submit} className="shrink-0 border-t border-base-200 bg-base-50 px-4 py-4">
      <div className="mx-auto flex max-w-3xl items-center gap-2">
        <input
          value={input}
          maxLength={500}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question about your data..."
          className="min-w-0 flex-1 rounded-xl border border-base-200 bg-white px-4 py-3 text-sm text-base-800
                     shadow-sm outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100"
        />
        <button
          type="submit"
          disabled={!input.trim() || disabled}
          className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent-500 text-white
                     transition-colors hover:bg-accent-600 disabled:opacity-40 disabled:hover:bg-accent-500"
          aria-label="Send"
        >
          <Send className="h-4 w-4" strokeWidth={2} />
        </button>
      </div>
    </form>
  );
}
