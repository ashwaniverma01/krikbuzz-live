import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, MessageSquare, Send } from "lucide-react";
import { api } from "../api/client";
import type { ChatMessage, User } from "../types";

interface Props {
  matchId: string;
  messages: ChatMessage[];
  user: User | null;
  token: string | null;
  onRequireAuth: () => void;
}

export const ChatPanel: React.FC<Props> = ({
  matchId,
  messages,
  user,
  token,
  onRequireAuth,
}) => {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!user || !token) {
      onRequireAuth();
      return;
    }
    const trimmed = text.trim();
    if (!trimmed) return;

    setSending(true);
    setError(null);
    try {
      await api.postChat(matchId, trimmed, token);
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex flex-col h-[420px] rounded-2xl border border-slate-800 bg-slate-900/70 overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <MessageSquare className="w-4 h-4 text-sky-400" />
          <span>Fan Chat</span>
        </div>
        <span className="text-[11px] text-slate-500">AI moderated · 5 msgs / 10s</span>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {messages.length === 0 ? (
          <p className="text-xs text-slate-500 text-center mt-8">
            No messages yet. Start the stadium banter!
          </p>
        ) : (
          messages.map((m) => (
            <div key={m.id} className="rounded-xl bg-slate-950/60 px-3 py-2 text-xs sm:text-sm">
              <span className="font-semibold text-emerald-400 mr-2">{m.userName}</span>
              <span className="text-slate-200 break-words">{m.text}</span>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div
          role="alert"
          className="mx-3 mb-2 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs text-rose-300"
        >
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSend} className="flex items-center gap-2 p-3 border-t border-slate-800">
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={user ? "Cheer for your team..." : "Sign in to chat..."}
          aria-label="Chat message"
          maxLength={500}
          className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs sm:text-sm text-slate-100 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={sending}
          aria-label="Send chat message"
          className="inline-flex items-center justify-center rounded-xl bg-emerald-500 px-3.5 py-2 text-slate-950 font-semibold hover:bg-emerald-400 transition disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
};
