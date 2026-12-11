import { type FormEvent, type KeyboardEvent, useEffect, useRef } from "react";

import { useAuth } from "../../auth/AuthContext";
import { Button } from "../ui";
import AnswerText from "./AnswerText";
import BotLogo, { BOT_NAME } from "./BotLogo";
import ThinkingStatus from "./ThinkingStatus";
import type { Chat } from "./useChat";

export const SUGGESTIONS = ["Low stock items", "Top selling this month", "Coke ka price", "Aaj ki sales kitni hui?"];

function Composer({ chat, big = false }: { chat: Chat; big?: boolean }) {
  const input = useRef<HTMLTextAreaElement>(null);
  const { busy, draft, setDraft, send, threadId } = chat;

  useEffect(() => {
    if (!busy) input.current?.focus();
  }, [busy, threadId]);

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
  }

  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send(draft);
    }
  }

  return (
    <form onSubmit={submit} className="w-full">
      <div
        className={`flex items-end gap-2 border bg-white shadow-sm transition focus-within:border-teal-500 focus-within:ring-4 focus-within:ring-teal-500/10 ${
          big
            ? "rounded-3xl border-emerald-200 py-3 pr-3 pl-5 shadow-emerald-900/5"
            : "rounded-2xl border-slate-300 py-1.5 pr-1.5 pl-3"
        }`}
      >
        <textarea
          ref={input}
          aria-label="Your question"
          rows={big ? 2 : 1}
          value={draft}
          maxLength={1000}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKey}
          placeholder={big ? `Message ${BOT_NAME}… e.g. "Doodh kitna bacha hai?"` : "Doodh kitna bacha hai?"}
          className={`chat-input min-w-0 flex-1 resize-none bg-transparent py-1.5 [field-sizing:content] ${
            big ? "max-h-48 text-base" : "max-h-32 text-sm"
          }`}
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={busy || !draft.trim()}
          className={`shrink-0 rounded-full bg-teal-700 text-white hover:bg-teal-800 disabled:cursor-not-allowed disabled:bg-slate-300 ${
            big ? "p-2.5" : "p-2"
          }`}
        >
          <svg viewBox="0 0 20 20" className="size-4" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M10 16V4M5 9l5-5 5 5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
    </form>
  );
}

function Suggestions({ chat }: { chat: Chat }) {
  return (
    <div className="flex flex-wrap justify-center gap-2">
      {SUGGESTIONS.map((s) => (
        <button
          key={s}
          type="button"
          disabled={chat.busy}
          onClick={() => void chat.send(s)}
          className="rounded-full border border-emerald-200 bg-white/80 px-3.5 py-1.5 text-xs text-slate-700 hover:border-teal-400 hover:bg-white hover:text-teal-800 disabled:opacity-50"
        >
          {s}
        </button>
      ))}
    </div>
  );
}

const Disclaimer = () => (
  <p className="text-center text-xs text-slate-500">
    {BOT_NAME} gets better as you use it, but it can still make mistakes. Please check important numbers.
  </p>
);

/** Messages, the waiting status and the message box. `page` is the full-screen look. */
export default function Conversation({ chat, variant }: { chat: Chat; variant: "widget" | "page" }) {
  const { me, isManager, store } = useAuth();
  const end = useRef<HTMLDivElement>(null);
  const { messages, busy, stage, loadingThread, send, rate } = chat;
  const page = variant === "page";
  const empty = !loadingThread && messages.length === 0;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, busy, stage]);

  if (page && empty) {
    const firstName = me?.name.split(" ")[0] ?? "";
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-6 overflow-y-auto px-6 py-10">
        <BotLogo className="h-16 w-16 drop-shadow-lg" />
        <h1 className="max-w-3xl text-center text-3xl font-bold text-slate-900 sm:text-4xl">
          Namaste {firstName}, how can I help you today?
        </h1>
        <div className="w-full max-w-3xl space-y-2">
          <p className="flex items-center gap-1.5 px-2 text-xs text-slate-500">
            Context:
            <span className="rounded-md border border-emerald-200 bg-white px-2 py-0.5 font-medium text-teal-800">
              {store ? store.name : "All my stores"}
            </span>
          </p>
          <Composer chat={chat} big />
        </div>
        <Suggestions chat={chat} />
        <Disclaimer />
      </div>
    );
  }

  return (
    <>
      <div className="flex-1 overflow-y-auto" aria-live="polite">
        <div className={`mx-auto space-y-5 p-4 ${page ? "max-w-3xl py-8" : ""}`}>
          {loadingThread && <p className="text-sm text-slate-500">Loading conversation…</p>}
          {empty && (
            <div className="flex flex-col items-center gap-4 pt-12 text-center">
              <BotLogo className="h-12 w-12" />
              <h3 className="text-lg font-semibold text-slate-800">Namaste! I'm {BOT_NAME}.</h3>
              <p className="max-w-xs text-sm text-slate-500">
                Ask about stock, prices, sales or customers in English, Hindi or Hinglish.
              </p>
              <Suggestions chat={chat} />
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={m.from === "user" ? "flex justify-end" : "flex gap-3"}>
              {m.from === "ai" && page && <BotLogo className="mt-0.5 h-8 w-8 shrink-0" />}
              <div
                className={
                  m.from === "user"
                    ? "max-w-[85%] rounded-2xl rounded-br-md bg-teal-700 px-3.5 py-2 text-sm whitespace-pre-wrap text-white"
                    : `min-w-0 flex-1 text-sm ${
                        m.failed
                          ? "rounded-lg bg-red-50 px-3 py-2 text-red-800"
                          : page
                            ? "rounded-2xl rounded-tl-md border border-emerald-100 bg-white px-4 py-3 text-slate-800 shadow-sm"
                            : "text-slate-800"
                      }`
                }
              >
                {m.reply?.understood && (
                  <p className="mb-1.5 flex items-start gap-1.5 text-xs text-slate-500">
                    <span aria-hidden="true">↳</span>
                    <span>
                      <span className="font-medium">Understood as:</span> {m.reply.understood}
                    </span>
                  </p>
                )}
                {m.from === "user" ? m.text : <AnswerText text={m.text} />}
                {m.reply?.clarify_options && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {m.reply.clarify_options.map((option) => (
                      <Button
                        key={option}
                        variant="secondary"
                        className="!px-3 !py-1"
                        disabled={busy || i !== messages.length - 1}
                        onClick={() => void send(option)}
                      >
                        {option}
                      </Button>
                    ))}
                  </div>
                )}
                {m.reply && (
                  <div className="mt-2 flex items-center gap-3 text-xs text-slate-600">
                    {m.reply.log_id !== null && (
                      <>
                        <button
                          type="button"
                          aria-label="Good answer"
                          aria-pressed={m.feedback === 1}
                          onClick={() => void rate(i, 1)}
                          className={m.feedback === 1 ? "" : "opacity-50 hover:opacity-100"}
                        >
                          👍
                        </button>
                        <button
                          type="button"
                          aria-label="Bad answer"
                          aria-pressed={m.feedback === -1}
                          onClick={() => void rate(i, -1)}
                          className={m.feedback === -1 ? "" : "opacity-50 hover:opacity-100"}
                        >
                          👎
                        </button>
                      </>
                    )}
                    {isManager && typeof m.reply.debug?.final_sql === "string" && (
                      <details className="min-w-0 flex-1">
                        <summary>Show SQL</summary>
                        <pre className="mt-1 max-h-52 overflow-auto rounded bg-slate-900 p-2 text-[11px] whitespace-pre-wrap text-slate-100">
                          {m.reply.debug.final_sql}
                        </pre>
                      </details>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && (
            <div className={page ? "flex items-center gap-3" : ""}>
              {page && <BotLogo className="h-8 w-8 shrink-0" />}
              <ThinkingStatus stage={stage} />
            </div>
          )}
          <div ref={end} />
        </div>
      </div>
      <div className={`mx-auto w-full p-3 ${page ? "max-w-3xl space-y-2 pb-5" : ""}`}>
        <Composer chat={chat} big={page} />
        {page && <Disclaimer />}
      </div>
    </>
  );
}
