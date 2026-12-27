import React from "react";
import { Sparkles, Trophy } from "lucide-react";
import type { BallEvent, InningsSummary } from "../types";

interface Props {
  balls: BallEvent[];
  inningsSummaries: InningsSummary[];
  loading: boolean;
}

export const BallFeed: React.FC<Props> = ({ balls, inningsSummaries, loading }) => {
  if (loading && balls.length === 0) {
    return (
      <div className="space-y-3">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-20 rounded-xl bg-slate-900/70 border border-slate-800 animate-pulse" />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {inningsSummaries.map((sum) => (
        <div
          key={sum.innings}
          className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-2"
        >
          <div className="flex items-center gap-2 text-amber-300 font-semibold text-sm">
            <Trophy className="w-4 h-4" />
            <span>Innings {sum.innings} AI Highlights</span>
          </div>
          <ul className="space-y-1 text-xs sm:text-sm text-slate-200 list-disc list-inside">
            {sum.highlights.map((h, idx) => (
              <li key={idx}>{h}</li>
            ))}
          </ul>
        </div>
      ))}

      {balls.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          Waiting for the next delivery...
        </div>
      ) : (
        balls.map((b) => {
          const total = b.runsBatter + b.runsExtras;
          const badge = b.isWicket
            ? { text: "W", cls: "bg-rose-600 text-white" }
            : b.extraType === "wide"
            ? { text: `${total}wd`, cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40" }
            : b.extraType === "noball"
            ? { text: `${total}nb`, cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40" }
            : b.runsBatter === 6
            ? { text: "6", cls: "bg-emerald-500 text-slate-950 font-bold" }
            : b.runsBatter === 4
            ? { text: "4", cls: "bg-sky-500 text-slate-950 font-bold" }
            : { text: String(total), cls: "bg-slate-800 text-slate-200" };

          return (
            <article
              key={b.seq}
              className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-3.5 transition hover:border-slate-700"
            >
              <div className="flex items-start gap-3">
                <div className="flex flex-col items-center shrink-0">
                  <span
                    className={`inline-flex h-9 w-9 items-center justify-center rounded-full text-xs font-bold ${badge.cls}`}
                  >
                    {badge.text}
                  </span>
                  <span className="mt-1 text-[11px] font-mono text-slate-500">
                    {b.over - 1}.{b.ball}
                  </span>
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs sm:text-sm font-semibold text-slate-200">
                      {b.bowler} to {b.batsman}
                    </p>
                    <span className="text-[11px] font-mono text-slate-500">
                      Inn {b.innings} · #{b.seq}
                    </span>
                  </div>
                  <p className="mt-1 text-xs sm:text-sm text-slate-300 leading-relaxed">
                    {b.commentary ? (
                      b.commentary
                    ) : (
                      <span className="inline-flex items-center gap-1 text-slate-500 italic">
                        <Sparkles className="w-3 h-3 animate-spin" /> Generating AI commentary...
                      </span>
                    )}
                  </p>
                </div>
              </div>
            </article>
          );
        })
      )}
    </div>
  );
};
