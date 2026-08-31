import { useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import { AlertCircle, BarChart3, Copy, Check, User, Sparkles } from "lucide-react";
import { SqlViewer } from "./SqlViewer";
import { ResultsTable } from "./ResultsTable";
import type { ChatMessage } from "../types";

interface MessageBubbleProps {
  message: ChatMessage;
}

function formatTime(iso?: string): string {
  if (!iso) return "";
  const date = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 px-1 py-1" aria-label="Thinking">
      <span className="h-1.5 w-1.5 rounded-full bg-base-400 animate-bounce [animation-delay:-0.3s]" />
      <span className="h-1.5 w-1.5 rounded-full bg-base-400 animate-bounce [animation-delay:-0.15s]" />
      <span className="h-1.5 w-1.5 rounded-full bg-base-400 animate-bounce" />
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard API unavailable - fail silently, nothing to recover.
    }
  }

  return (
    <button
      onClick={handleCopy}
      className="flex items-center gap-1 text-[11px] text-base-400 hover:text-base-600 transition-colors"
    >
      {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

const markdownComponents: Components = {
  p: ({ ...props }) => <p className="mb-2 last:mb-0 leading-relaxed" {...props} />,
  strong: ({ ...props }) => <strong className="font-semibold text-base-900" {...props} />,
  ul: ({ ...props }) => <ul className="my-2 list-disc space-y-1 pl-4" {...props} />,
  ol: ({ ...props }) => <ol className="my-2 list-decimal space-y-1 pl-4" {...props} />,
  li: ({ ...props }) => <li {...props} />,
  em: ({ ...props }) => <em className="italic" {...props} />,
  code: ({ ...props }) => (
    <code className="rounded bg-base-100 px-1 py-0.5 font-mono text-xs" {...props} />
  ),
};

export function MessageBubble({ message }: MessageBubbleProps) {
  if (message.role === "user") {
    return (
      <div className="flex items-start justify-end gap-2">
        <div className="flex min-w-0 max-w-[80%] flex-col items-end">
          <div className="break-words rounded-2xl rounded-tr-sm bg-accent-500 px-4 py-2.5 text-sm text-white">
            {message.question}
          </div>
          {message.createdAt && (
            <span className="mt-1 text-[11px] text-base-400">{formatTime(message.createdAt)}</span>
          )}
        </div>
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-base-200 text-base-600">
          <User className="h-3.5 w-3.5" />
        </div>
      </div>
    );
  }

  const { pending, answer, createdAt } = message;

  return (
    <div className="flex items-start gap-2">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent-500 text-white">
        <Sparkles className="h-3.5 w-3.5" />
      </div>

      <div className="flex w-full min-w-0 max-w-[85%] flex-col">
        <div className="rounded-2xl rounded-tl-sm border border-base-200 bg-white px-4 py-3">
          {pending && <TypingIndicator />}

          {!pending && answer?.error && !answer.sql && (
            <div className="flex items-start gap-2 text-sm text-accent-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{answer.error}</span>
            </div>
          )}

          {!pending && answer && (answer.explanation || answer.sql) && (
            <div className="flex flex-col gap-3">
              {answer.explanation && (
                <div className="break-words text-sm text-base-800">
                  <ReactMarkdown components={markdownComponents}>
                    {answer.explanation}
                  </ReactMarkdown>
                </div>
              )}

              {answer.error && answer.sql && (
                <div className="flex items-start gap-2 text-xs text-accent-700 bg-accent-50 rounded-lg px-3 py-2">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{answer.error}</span>
                </div>
              )}

              {(answer.results.length > 0 || answer.explanation) && (
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-base-500">
                    {answer.results.length > 0 && (
                      <>
                        <BarChart3 className="h-3.5 w-3.5" />
                        <span>
                          {answer.results.length} row{answer.results.length === 1 ? "" : "s"}
                        </span>
                      </>
                    )}
                  </div>
                  {answer.explanation && <CopyButton text={answer.explanation} />}
                </div>
              )}

              <ResultsTable results={answer.results} />

              {answer.sql && <SqlViewer sql={answer.sql} />}
            </div>
          )}
        </div>

        {!pending && createdAt && (
          <span className="mt-1 text-[11px] text-base-400">{formatTime(createdAt)}</span>
        )}
      </div>
    </div>
  );
}
