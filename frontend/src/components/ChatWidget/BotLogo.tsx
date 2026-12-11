/** The assistant's name, shown wherever the chat appears. */
export const BOT_NAME = "AI Mate";
export const BOT_TAGLINE = "Your store assistant";

/** A gradient badge with a sparkle: the assistant's mark. */
export default function BotLogo({ className = "h-9 w-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden>
      <defs>
        <linearGradient id="ai-mate-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#0f766e" />
          <stop offset="0.55" stopColor="#10b981" />
          <stop offset="1" stopColor="#a3e635" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="12" fill="url(#ai-mate-bg)" />
      {/* Big four-point sparkle, with a small one beside it. */}
      <path
        d="M18 8c.9 5.2 3.3 7.6 8.5 8.5-5.2.9-7.6 3.3-8.5 8.5-.9-5.2-3.3-7.6-8.5-8.5C14.7 15.6 17.1 13.2 18 8Z"
        fill="#fff"
      />
      <path d="M28.5 23c.4 2.3 1.4 3.3 3.7 3.7-2.3.4-3.3 1.4-3.7 3.7-.4-2.3-1.4-3.3-3.7-3.7 2.3-.4 3.3-1.4 3.7-3.7Z" fill="#fef9c3" />
    </svg>
  );
}
