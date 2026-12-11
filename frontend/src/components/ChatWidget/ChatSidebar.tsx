import type { ChatThread } from "../../api/types";

interface Props {
  threads: ChatThread[] | undefined;
  activeId: string;
  disabled: boolean;
  onNew: () => void;
  onOpen: (threadId: string) => void;
  /** Shows the "Daily briefing" button. */
  onBriefing?: () => void;
}

function when(value: string): string {
  const day = new Date(value);
  const today = new Date();
  if (day.toDateString() === today.toDateString())
    return day.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  return day.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

function group(value: string): "Today" | "Yesterday" | "Earlier" {
  const day = new Date(value).toDateString();
  const now = new Date();
  if (day === now.toDateString()) return "Today";
  now.setDate(now.getDate() - 1);
  return day === now.toDateString() ? "Yesterday" : "Earlier";
}

const GROUPS = ["Today", "Yesterday", "Earlier"] as const;

const ChatIcon = () => (
  <svg viewBox="0 0 24 24" className="size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
    <path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z" strokeLinejoin="round" />
    <path d="M8 12h.01M12 12h.01M16 12h.01" strokeLinecap="round" strokeWidth="2.4" />
  </svg>
);

/** "+ New chat" and the user's earlier conversations, newest first, grouped by day. */
export default function ChatSidebar({ threads, activeId, disabled, onNew, onOpen, onBriefing }: Props) {
  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <div className="space-y-2.5 p-4">
        <button
          type="button"
          onClick={onNew}
          disabled={disabled}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-lime-200 via-emerald-200 to-teal-200 px-3 py-2.5 text-sm font-semibold text-teal-950 shadow-sm hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <span aria-hidden="true" className="text-lg leading-none">
            +
          </span>
          New chat
        </button>
        {onBriefing && (
          <button
            type="button"
            onClick={onBriefing}
            disabled={disabled}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-3 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" strokeLinecap="round" />
            </svg>
            Daily briefing
          </button>
        )}
      </div>
      <nav aria-label="Earlier conversations" className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {threads === undefined && <p className="px-3 py-1 text-sm text-slate-500">Loading…</p>}
        {threads?.length === 0 && <p className="px-3 py-1 text-sm text-slate-500">No conversations yet.</p>}
        {GROUPS.map((name) => {
          const rows = threads?.filter((t) => group(t.updated_at) === name) ?? [];
          if (rows.length === 0) return null;
          return (
            <div key={name} className="mb-2">
              <p className="px-3 pt-2 pb-1 text-xs font-semibold text-slate-500">{name}</p>
              {rows.map((t) => (
                <button
                  key={t.thread_id}
                  type="button"
                  disabled={disabled}
                  aria-current={t.thread_id === activeId ? "true" : undefined}
                  onClick={() => onOpen(t.thread_id)}
                  title={t.title}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm disabled:cursor-not-allowed disabled:opacity-60 ${
                    t.thread_id === activeId
                      ? "bg-teal-50 font-medium text-teal-900"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <ChatIcon />
                  <span className="min-w-0 flex-1 truncate">{t.title}</span>
                  <span className="shrink-0 text-[11px] text-slate-400">{when(t.updated_at)}</span>
                </button>
              ))}
            </div>
          );
        })}
      </nav>
    </div>
  );
}
