import { useState, type MouseEvent } from "react";
import { ChevronRight, Code2, Copy, Check } from "lucide-react";

interface SqlViewerProps {
  sql: string;
}

export function SqlViewer({ sql }: SqlViewerProps) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  async function handleCopy(e: MouseEvent) {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard API unavailable (e.g. insecure context) - fail silently, nothing to recover.
    }
  }

  return (
    <div className="border-t border-base-100 pt-2">
      <div className="flex items-center justify-between">
        <button
          onClick={() => setOpen((o) => !o)}
          className="flex items-center gap-1.5 text-xs font-medium text-base-500 hover:text-base-700 transition-colors"
        >
          <ChevronRight
            className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-90" : ""}`}
          />
          <Code2 className="h-3.5 w-3.5" />
          <span>{open ? "Hide generated SQL" : "View generated SQL"}</span>
        </button>

        {open && (
          <button
            onClick={handleCopy}
            className="flex items-center gap-1 text-[11px] text-base-400 hover:text-base-600 transition-colors"
          >
            {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
            {copied ? "Copied" : "Copy"}
          </button>
        )}
      </div>

      {open && (
        <pre className="mt-2 overflow-x-auto rounded-lg bg-base-900 px-3 py-2.5 text-xs leading-relaxed text-base-100 font-mono">
          {sql}
        </pre>
      )}
    </div>
  );
}
