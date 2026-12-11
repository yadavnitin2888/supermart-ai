import { type KeyboardEvent, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import BotLogo, { BOT_NAME } from "./BotLogo";
import ChatSidebar from "./ChatSidebar";
import Conversation from "./Conversation";
import ThinkingStatus from "./ThinkingStatus";
import { useChat } from "./useChat";

/** The floating assistant on every page. The full-screen version lives at /assistant. */
export default function ChatWidget() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  // Minimized: a small bar that keeps the conversation and shows the stage while an answer is on its way.
  const [minimized, setMinimized] = useState(false);
  const [unread, setUnread] = useState(false);
  const minimizedRef = useRef(false);
  minimizedRef.current = minimized;
  const [drawer, setDrawer] = useState(false);
  const chat = useChat(open, () => minimizedRef.current && setUnread(true));
  const { busy, stage } = chat;

  function onEscape(event: KeyboardEvent) {
    if (event.key !== "Escape") return;
    if (drawer) setDrawer(false);
    else setOpen(false);
  }

  function restore() {
    setMinimized(false);
    setUnread(false);
  }

  if (open && minimized)
    return (
      <div
        role="region"
        aria-label={`${BOT_NAME}, minimized`}
        className="fixed right-5 bottom-5 z-20 flex w-[min(390px,calc(100vw-40px))] items-center rounded-xl border border-slate-300 bg-white shadow-lg print:hidden"
      >
        <button
          type="button"
          onClick={restore}
          aria-label="Restore chat"
          className="flex min-w-0 flex-1 items-center gap-2 rounded-l-xl px-3 py-2 text-left hover:bg-slate-50"
        >
          <BotLogo className="h-7 w-7 shrink-0" />
          <span className="shrink-0 text-sm font-semibold">{BOT_NAME}</span>
          {busy ? (
            <span className="min-w-0 flex-1 truncate">
              <ThinkingStatus stage={stage} />
            </span>
          ) : unread ? (
            <span className="flex items-center gap-1.5 text-xs font-medium text-teal-700">
              <span className="size-2 rounded-full bg-teal-600" aria-hidden="true" />
              New answer
            </span>
          ) : (
            <span className="text-xs text-slate-500">Tap to open</span>
          )}
        </button>
        <button
          type="button"
          aria-label="Close chat"
          onClick={() => {
            restore();
            setOpen(false);
          }}
          className="mr-1.5 rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
        >
          <svg viewBox="0 0 20 20" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M5 5l10 10M15 5L5 15" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    );

  if (!open)
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="fixed right-5 bottom-5 z-20 flex items-center gap-2 rounded-full bg-teal-700 py-1.5 pr-5 pl-1.5 text-sm font-semibold text-white shadow-lg shadow-teal-900/20 hover:bg-teal-800 print:hidden"
      >
        <BotLogo className="h-8 w-8" />
        Ask {BOT_NAME}
      </button>
    );

  const sidebar = (
    <ChatSidebar
      threads={chat.threads}
      activeId={chat.threadId}
      disabled={busy}
      onNew={() => {
        chat.newChat();
        setDrawer(false);
      }}
      onOpen={(id) => {
        setDrawer(false);
        void chat.openThread(id);
      }}
    />
  );
  const iconButton = "rounded-md p-1.5 text-slate-600 hover:bg-slate-100 hover:text-slate-900";

  return (
    <section
      aria-label={BOT_NAME}
      onKeyDown={onEscape}
      className={`fixed right-0 bottom-0 z-20 flex h-[min(680px,100dvh)] w-full flex-col overflow-hidden border border-slate-300 bg-white shadow-2xl sm:right-5 sm:bottom-5 sm:rounded-xl print:hidden ${
        expanded
          ? "sm:h-[min(780px,calc(100dvh-40px))] sm:w-[min(1000px,calc(100vw-40px))]"
          : "sm:h-[min(640px,calc(100dvh-40px))] sm:w-[420px]"
      }`}
    >
      <header className="flex items-center gap-1 border-b border-slate-200 px-2 py-2">
        <button
          type="button"
          aria-label="Chat history"
          aria-expanded={drawer}
          onClick={() => setDrawer((d) => !d)}
          className={`${iconButton} ${expanded ? "sm:hidden" : ""}`}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M3 5h14M3 10h14M3 15h14" strokeLinecap="round" />
          </svg>
        </button>
        <div className="flex flex-1 items-center gap-2 px-1">
          <BotLogo className="h-7 w-7" />
          <h2 className="font-semibold">{BOT_NAME}</h2>
        </div>
        <button
          type="button"
          onClick={chat.newChat}
          disabled={busy}
          title="New chat"
          aria-label="New chat"
          className={`${iconButton} disabled:opacity-40`}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M10 4v12M4 10h12" strokeLinecap="round" />
          </svg>
        </button>
        <button
          type="button"
          onClick={() => {
            setExpanded((e) => !e);
            setDrawer(false);
          }}
          title={expanded ? "Smaller" : "Larger"}
          aria-label={expanded ? "Make chat smaller" : "Make chat larger"}
          className={`${iconButton} hidden sm:block`}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            {expanded ? (
              <path d="M8 3v5H3M12 17v-5h5" strokeLinecap="round" strokeLinejoin="round" />
            ) : (
              <path d="M3 8V3h5M17 12v5h-5" strokeLinecap="round" strokeLinejoin="round" />
            )}
          </svg>
        </button>
        <button
          type="button"
          title="Open full page"
          aria-label={`Open ${BOT_NAME} full page`}
          onClick={() => {
            setOpen(false);
            navigate("/assistant");
          }}
          className={iconButton}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M11 3h6v6M17 3l-7 7M9 4H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        <button
          type="button"
          title="Minimize"
          aria-label="Minimize chat"
          onClick={() => {
            setMinimized(true);
            setDrawer(false);
          }}
          className={iconButton}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M5 13h10" strokeLinecap="round" />
          </svg>
        </button>
        <button
          type="button"
          title="Close"
          aria-label="Close chat"
          onClick={() => setOpen(false)}
          className={iconButton}
        >
          <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M5 5l10 10M15 5L5 15" strokeLinecap="round" />
          </svg>
        </button>
      </header>

      <div className="relative flex min-h-0 flex-1">
        {expanded && (
          <aside className="hidden w-64 shrink-0 border-r border-slate-200 sm:block">{sidebar}</aside>
        )}
        {drawer && (
          <div
            className={`absolute inset-0 z-10 bg-slate-900/20 ${expanded ? "sm:hidden" : ""}`}
            onClick={() => setDrawer(false)}
          >
            <aside
              className="chat-drawer h-full w-72 max-w-[85%] border-r border-slate-200 shadow-xl"
              onClick={(e) => e.stopPropagation()}
            >
              {sidebar}
            </aside>
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <Conversation chat={chat} variant={expanded ? "page" : "widget"} />
        </div>
      </div>
    </section>
  );
}
