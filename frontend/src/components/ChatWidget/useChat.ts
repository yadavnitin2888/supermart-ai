import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { http } from "../../api/client";
import type { ChatReply, ChatStage, ChatThread, ChatTurn } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { streamChat } from "./streamChat";

export interface Message {
  from: "user" | "ai";
  text: string;
  reply?: ChatReply;
  feedback?: 1 | -1;
  failed?: boolean;
}

const THREAD_KEY = "supermart.thread";
const THREADS = ["chat-threads"];

/** The open conversation survives a page reload in this window. Logging out clears sessionStorage. */
function savedThread(): string {
  const id = sessionStorage.getItem(THREAD_KEY) ?? crypto.randomUUID();
  sessionStorage.setItem(THREAD_KEY, id);
  return id;
}

function toMessages(turns: ChatTurn[]): Message[] {
  return turns.flatMap((t): Message[] => [
    { from: "user", text: t.question },
    {
      from: "ai",
      text: t.answer ?? "",
      feedback: t.feedback ?? undefined,
      reply: {
        answer: t.answer ?? "",
        intent: t.intent ?? "",
        log_id: t.log_id,
        debug: t.final_sql ? { final_sql: t.final_sql } : undefined,
      },
    },
  ]);
}

/**
 * One conversation with the assistant and the list of earlier ones.
 * `active` loads the thread list (and restores this window's conversation) only once the chat is shown.
 */
export function useChat(active: boolean, onAnswered?: () => void) {
  const { storeId } = useAuth();
  const queries = useQueryClient();
  const [threadId, setThreadId] = useState(savedThread);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState<ChatStage | null>(null);
  const [loadingThread, setLoadingThread] = useState(false);
  const restored = useRef(false);
  const answered = useRef(onAnswered);
  answered.current = onAnswered;
  const headers = { "X-Store-Id": storeId };

  const threads = useQuery({
    queryKey: THREADS,
    queryFn: async () => (await http.get<ChatThread[]>("/chat/threads", { headers })).data,
    enabled: active,
  });

  // After a reload, show the conversation this window had open.
  useEffect(() => {
    if (!active || restored.current || !threads.data) return;
    restored.current = true;
    if (threads.data.some((t) => t.thread_id === threadId)) void openThread(threadId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, threads.data]);

  function switchTo(id: string) {
    sessionStorage.setItem(THREAD_KEY, id);
    setThreadId(id);
    setDraft("");
  }

  function newChat() {
    if (busy) return;
    switchTo(crypto.randomUUID());
    setMessages([]);
  }

  async function openThread(id: string) {
    if (busy) return;
    switchTo(id);
    setMessages([]);
    setLoadingThread(true);
    try {
      const { data } = await http.get<ChatTurn[]>(`/chat/threads/${encodeURIComponent(id)}`, { headers });
      setMessages(toMessages(data));
    } catch {
      setMessages([{ from: "ai", text: "This conversation could not be loaded.", failed: true }]);
    } finally {
      setLoadingThread(false);
    }
  }

  /** Ask a question. `fresh` starts a new conversation for it first. */
  async function send(text: string, fresh = false) {
    const message = text.trim();
    if (!message || busy) return;
    let thread = threadId;
    if (fresh) {
      thread = crypto.randomUUID();
      switchTo(thread);
      setMessages([]);
    }
    setDraft("");
    setBusy(true);
    setStage(null);
    setMessages((old) => [...old, { from: "user", text: message }]);
    try {
      const reply = await streamChat({ message, thread_id: thread }, storeId, setStage);
      setMessages((old) => [...old, { from: "ai", text: reply.answer, reply }]);
    } catch (error) {
      const text = error instanceof Error ? error.message : "Something went wrong. Please try again.";
      setMessages((old) => [...old, { from: "ai", text, failed: true }]);
    } finally {
      answered.current?.();
      setBusy(false);
      setStage(null);
      void queries.invalidateQueries({ queryKey: THREADS });
    }
  }

  async function rate(index: number, value: 1 | -1) {
    const logId = messages[index].reply?.log_id;
    setMessages((old) => old.map((m, i) => (i === index ? { ...m, feedback: value } : m)));
    try {
      await http.post("/chat/feedback", { log_id: logId, value }, { headers });
    } catch {
      setMessages((old) => old.map((m, i) => (i === index ? { ...m, feedback: undefined } : m)));
    }
  }

  return {
    threads: threads.data,
    threadId,
    messages,
    draft,
    setDraft,
    busy,
    stage,
    loadingThread,
    newChat,
    openThread,
    send,
    rate,
  };
}

export type Chat = ReturnType<typeof useChat>;
