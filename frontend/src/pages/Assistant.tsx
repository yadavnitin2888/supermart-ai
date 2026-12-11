import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { homePath, useAuth } from "../auth/AuthContext";
import BotLogo, { BOT_NAME, BOT_TAGLINE } from "../components/ChatWidget/BotLogo";
import ChatSidebar from "../components/ChatWidget/ChatSidebar";
import Conversation from "../components/ChatWidget/Conversation";
import { useChat } from "../components/ChatWidget/useChat";

const BRIEFING =
  "Give me today's briefing: today's sales and number of bills, payment split, low stock items and top selling products.";

const PANEL_KEY = "supermart.chat-panel";

const MenuIcon = () => (
  <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
    <path d="M3 5h14M3 10h14M3 15h14" strokeLinecap="round" />
  </svg>
);

/** The assistant on a page of its own: conversations on the left, the chat on the right. */
export default function Assistant() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const chat = useChat(true);
  // Desktop: the conversations panel starts folded away; the choice is remembered. Phones: it opens over the chat.
  const [panel, setPanelState] = useState(() => localStorage.getItem(PANEL_KEY) === "open");
  const setPanel = (open: boolean) => {
    localStorage.setItem(PANEL_KEY, open ? "open" : "closed");
    setPanelState(open);
  };
  const [drawer, setDrawer] = useState(false);

  const sidebar = (
    <ChatSidebar
      threads={chat.threads}
      activeId={chat.threadId}
      disabled={chat.busy}
      onNew={() => {
        chat.newChat();
        setDrawer(false);
      }}
      onOpen={(id) => {
        setDrawer(false);
        void chat.openThread(id);
      }}
      onBriefing={() => {
        setDrawer(false);
        void chat.send(BRIEFING, true);
      }}
    />
  );

  const brand = (
    <div className="flex items-center gap-2.5">
      <BotLogo className="h-9 w-9" />
      <div className="leading-tight">
        <p className="font-bold text-slate-900">{BOT_NAME}</p>
        <p className="text-xs text-slate-500">{BOT_TAGLINE}</p>
      </div>
    </div>
  );

  return (
    <div className="relative flex h-[calc(100vh-4rem)] overflow-hidden md:rounded-tl-3xl">
      {panel && (
        <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
          <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-3">
            <button
              type="button"
              onClick={() => setPanel(false)}
              aria-label="Hide conversations"
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100"
            >
              <MenuIcon />
            </button>
            {brand}
          </div>
          <div className="min-h-0 flex-1">{sidebar}</div>
        </aside>
      )}

      {drawer && (
        <div className="absolute inset-0 z-20 bg-slate-900/20 md:hidden" onClick={() => setDrawer(false)}>
          <aside
            className="chat-drawer flex h-full w-72 max-w-[85%] flex-col border-r border-slate-200 bg-white shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="border-b border-slate-100 px-4 py-3">{brand}</div>
            <div className="min-h-0 flex-1">{sidebar}</div>
          </aside>
        </div>
      )}

      <section
        aria-label={BOT_NAME}
        className="relative flex min-w-0 flex-1 flex-col bg-gradient-to-br from-lime-50 via-emerald-50 to-amber-50"
      >
        {/* Soft colour blobs behind the chat. */}
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="absolute top-1/4 -left-20 h-80 w-80 rounded-full bg-emerald-200/40 blur-3xl" />
          <div className="absolute -right-20 bottom-10 h-96 w-96 rounded-full bg-amber-100/60 blur-3xl" />
        </div>

        <div className="relative flex items-center gap-2 px-4 py-3">
          <button
            type="button"
            onClick={() => setDrawer(true)}
            aria-label="Show conversations"
            className="rounded-md p-1.5 text-slate-600 hover:bg-white/70 md:hidden"
          >
            <MenuIcon />
          </button>
          {!panel && (
            <button
              type="button"
              onClick={() => setPanel(true)}
              aria-label="Show conversations"
              className="hidden rounded-md p-1.5 text-slate-600 hover:bg-white/70 md:block"
            >
              <MenuIcon />
            </button>
          )}
          <div className={panel ? "md:invisible" : ""}>{brand}</div>
          <div className="flex-1" />
          <button
            type="button"
            onClick={chat.newChat}
            disabled={chat.busy}
            title="New chat"
            aria-label="New chat"
            className="rounded-md p-1.5 text-slate-600 hover:bg-white/70 disabled:opacity-40"
          >
            <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M10 4v12M4 10h12" strokeLinecap="round" />
            </svg>
          </button>
          <button
            type="button"
            title="Close"
            aria-label={`Close ${BOT_NAME}`}
            onClick={() => (window.history.length > 1 ? navigate(-1) : me && navigate(homePath(me)))}
            className="rounded-md p-1.5 text-slate-600 hover:bg-white/70"
          >
            <svg viewBox="0 0 20 20" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M5 5l10 10M15 5L5 15" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <div className="relative flex min-h-0 flex-1 flex-col">
          <Conversation chat={chat} variant="page" />
        </div>
      </section>
    </div>
  );
}
