import { API_BASE, token } from "../../api/client";
import type { ChatReply, ChatStage } from "../../api/types";

type Event =
  | { type: "stage"; stage: ChatStage }
  | { type: "done"; reply: ChatReply }
  | { type: "error"; message: string };

const OFFLINE = "Cannot reach the server. Check that the backend is running.";

/** POST /chat/stream: calls onStage for every graph node that starts, resolves with the final reply. */
export async function streamChat(
  body: { message: string; thread_id: string },
  storeId: string,
  onStage: (stage: ChatStage) => void,
): Promise<ChatReply> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token.get() ?? ""}`,
        "X-Store-Id": storeId,
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(OFFLINE);
  }
  if (response.status === 401) {
    token.clear();
    window.location.assign("/login");
  }
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => null);
    throw new Error(data?.error?.message ?? OFFLINE);
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end: number;
    while ((end = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, end).trim();
      buffer = buffer.slice(end + 1);
      if (!line) continue;
      const event = JSON.parse(line) as Event;
      if (event.type === "stage") onStage(event.stage);
      else if (event.type === "done") return event.reply;
      else throw new Error(event.message);
    }
  }
  throw new Error("The answer was cut off. Please try again.");
}
