import { useEffect, useState } from "react";

import type { ChatStage } from "../../api/types";

// A reply that comes back faster than this (small talk, for one) shows no waiting message at all.
const SHOW_AFTER_MS = 400;

export const STAGE_LABEL: Record<ChatStage, string> = {
  understanding: "Understanding your question…",
  routing: "Selecting the right AI agent…",
  analyzing: "Analyzing your request…",
  searching: "Searching relevant information…",
  writing_query: "Writing the database query…",
  querying: "Querying the database…",
  processing: "Processing results…",
  weather: "Checking the weather…",
  web: "Searching the web…",
  flights: "Searching flights…",
  preparing: "Preparing your response…",
};

/** Names the stage the backend reported last. Before the first report it shows only the dots: nothing is claimed. */
export default function ThinkingStatus({ stage }: { stage: ChatStage | null }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShown(true), SHOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);
  if (!shown) return null;
  return (
    <div role="status" className="flex items-center gap-2 py-1 text-sm text-slate-500">
      <span className="flex gap-1" aria-hidden="true">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="chat-dot size-1.5 rounded-full bg-teal-600"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      {/* A new key remounts the label, which replays the slide-in. */}
      {stage && (
        <span key={stage} className="chat-stage">
          {STAGE_LABEL[stage]}
        </span>
      )}
    </div>
  );
}
