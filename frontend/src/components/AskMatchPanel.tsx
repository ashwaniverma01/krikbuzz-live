import React, { useState } from "react";
import { Bot, Mic, MicOff, Send } from "lucide-react";
import { api } from "../api/client";

interface Props {
  matchId: string;
}

const QUICK_PROMPTS = [
  "Who is the top scorer?",
  "Who is the best bowler so far?",
  "What is the current run rate?",
];

export const AskMatchPanel: React.FC<Props> = ({ matchId }) => {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [listening, setListening] = useState(false);

  async function submitQuestion(qText: string) {
    const trimmed = qText.trim();
    if (trimmed.length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.askMatch(matchId, trimmed);
      setAnswer(res.answer);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to ask AI");
    } finally {
      setLoading(false);
    }
  }

  function handleVoiceInput() {
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => unknown })
        .webkitSpeechRecognition;

    if (!SpeechRec) {
      setError("Voice recognition is not supported in this browser.");
      return;
    }

    const recognition = new SpeechRec() as {
      lang: string;
      interimResults: boolean;
      onstart: () => void;
      onend: () => void;
      onerror: () => void;
      onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
      start: () => void;
    };
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.onstart = () => setListening(true);
    recognition.onend = () => setListening(false);
    recognition.onerror = () => {
      setListening(false);
      setError("Could not capture voice. Please try typing.");
    };
    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript || "";
      if (transcript) {
        setQuestion(transcript);
        submitQuestion(transcript);
      }
    };
    recognition.start();
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Bot className="w-4 h-4 text-purple-400" />
          <span>Ask the Match (Grounded AI)</span>
        </div>
        <span className="text-[11px] text-slate-500">Zero hallucination</span>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {QUICK_PROMPTS.map((qp) => (
          <button
            key={qp}
            type="button"
            onClick={() => {
              setQuestion(qp);
              submitQuestion(qp);
            }}
            className="rounded-full border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-[11px] text-slate-300 hover:border-purple-500/50 hover:text-white transition"
          >
            {qp}
          </button>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitQuestion(question);
        }}
        className="flex items-center gap-2"
      >
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about scores, batters, bowlers..."
          aria-label="Ask a question about the match"
          className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs sm:text-sm text-slate-100 placeholder-slate-500 focus:border-purple-500 focus:outline-none"
        />
        <button
          type="button"
          onClick={handleVoiceInput}
          aria-label="Voice Ask the match"
          title="Ask by voice"
          className={`inline-flex items-center justify-center rounded-xl border p-2 transition ${
            listening
              ? "border-rose-500 bg-rose-500/20 text-rose-300 animate-pulse"
              : "border-slate-700 bg-slate-800 text-slate-300 hover:text-white"
          }`}
        >
          {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
        </button>
        <button
          type="submit"
          disabled={loading}
          aria-label="Submit question"
          className="inline-flex items-center justify-center rounded-xl bg-purple-500 px-3.5 py-2 text-white font-semibold hover:bg-purple-400 transition disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>

      {loading && <p className="text-xs text-slate-400 animate-pulse">Analyzing match data...</p>}
      {error && <p className="text-xs text-rose-400">{error}</p>}
      {answer && !loading && (
        <div className="rounded-xl border border-purple-500/30 bg-purple-500/10 p-3 text-xs sm:text-sm text-slate-200 leading-relaxed">
          {answer}
        </div>
      )}
    </div>
  );
};
