import { useState } from "react";
import { Plus, MessageSquare, Pencil, Trash2, LogOut, X } from "lucide-react";
import type { Session } from "../types";

interface SidebarProps {
  sessions: Session[];
  activeSessionId: string | null;
  userEmail: string;
  isOpen: boolean;
  onNewChat: () => void;
  onSelectSession: (id: string) => void;
  onRenameSession: (id: string, title: string) => void;
  onDeleteSession: (id: string) => void;
  onSignOut: () => void;
  onClose: () => void;
}

const GROUP_ORDER = ["Today", "Yesterday", "Previous 7 days", "Older"] as const;

function groupLabel(isoDate: string): (typeof GROUP_ORDER)[number] {
  const date = new Date(isoDate.endsWith("Z") ? isoDate : isoDate + "Z");
  const diffDays = Math.floor((Date.now() - date.getTime()) / 86_400_000);
  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays <= 7) return "Previous 7 days";
  return "Older";
}

export function Sidebar({
  sessions,
  activeSessionId,
  userEmail,
  isOpen,
  onNewChat,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
  onSignOut,
  onClose,
}: SidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");

  const groups: Record<string, Session[]> = {};
  for (const s of sessions) {
    const label = groupLabel(s.updated_at);
    (groups[label] ??= []).push(s);
  }

  function startEdit(s: Session) {
    setEditingId(s.id);
    setEditValue(s.title);
  }

  function commitEdit() {
    if (editingId && editValue.trim()) {
      onRenameSession(editingId, editValue.trim());
    }
    setEditingId(null);
  }

  return (
    <>
      {/* Backdrop: mobile-only, closes the drawer on tap. Desktop never renders/shows this. */}
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-screen w-72 shrink-0 flex-col bg-base-900
                    text-base-100 transition-transform duration-200 ease-out
                    md:static md:translate-x-0
                    ${isOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="p-3">
          <div className="flex items-center justify-between px-2 pb-3 pt-1">
            <div className="flex items-center gap-2">
              <div className="flex h-6 w-6 items-center justify-center rounded-md bg-accent-500 font-display text-sm text-white">
                L
              </div>
              <span className="font-display text-base tracking-tight text-white">Ledger</span>
            </div>
            <button
              onClick={onClose}
              className="rounded p-1 text-base-400 hover:bg-base-800 hover:text-base-200 md:hidden"
              aria-label="Close menu"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <button
            onClick={() => {
              onNewChat();
              onClose();
            }}
            className="flex w-full items-center gap-2 rounded-lg border border-base-700 px-3 py-2.5 text-sm
                       font-medium text-base-100 transition-colors hover:bg-base-800"
          >
            <Plus className="h-4 w-4" />
            New chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-3">
        {sessions.length === 0 && (
          <p className="px-2 py-4 text-xs text-base-500">No conversations yet</p>
        )}

        {GROUP_ORDER.filter((label) => groups[label]?.length).map((label) => (
          <div key={label} className="mb-3">
            <div className="px-2 py-1 text-[11px] font-medium uppercase tracking-wide text-base-500">
              {label}
            </div>
            {groups[label].map((s) => (
              <div
                key={s.id}
                onClick={() => {
                  if (editingId === s.id) return;
                  onSelectSession(s.id);
                  onClose();
                }}
                className={`group relative flex items-center gap-2 rounded-lg px-2 py-2 text-sm cursor-pointer transition-colors
                  ${s.id === activeSessionId ? "bg-base-800 text-white" : "text-base-300 hover:bg-base-800/60"}`}
              >
                <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-60" />

                {editingId === s.id ? (
                  <input
                    autoFocus
                    value={editValue}
                    onChange={(e) => setEditValue(e.target.value)}
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") commitEdit();
                      if (e.key === "Escape") setEditingId(null);
                    }}
                    onBlur={commitEdit}
                    className="flex-1 border-b border-accent-400 bg-transparent text-sm text-white outline-none"
                  />
                ) : (
                  <span className="flex-1 truncate">{s.title}</span>
                )}

                {editingId !== s.id && (
                  <div className="hidden items-center gap-1 group-hover:flex">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        startEdit(s);
                      }}
                      className="rounded p-1 hover:bg-base-700"
                      aria-label="Rename"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteSession(s.id);
                      }}
                      className="rounded p-1 hover:bg-base-700"
                      aria-label="Delete"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        ))}
      </div>

      <div className="border-t border-base-800 p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-[11px] text-base-500" title={userEmail}>
            {userEmail}
          </span>
          <button
            onClick={onSignOut}
            className="flex shrink-0 items-center gap-1 rounded p-1 text-[11px] text-base-500 hover:bg-base-800 hover:text-base-200"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
      </aside>
    </>
  );
}
