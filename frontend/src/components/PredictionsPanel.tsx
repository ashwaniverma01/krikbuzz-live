import React, { useEffect, useState } from "react";
import { Award, Lock, Target } from "lucide-react";
import { api } from "../api/client";
import type { LeaderboardEntry, MyPrediction, Scorecard, User } from "../types";

interface Props {
  matchId: string;
  scorecard: Scorecard | null;
  leaderboard: LeaderboardEntry[];
  user: User | null;
  token: string | null;
  onRequireAuth: () => void;
}

const BUCKETS: Array<{ value: "0-5" | "6-10" | "11+"; label: string }> = [
  { value: "0-5", label: "0–5 Runs" },
  { value: "6-10", label: "6–10 Runs" },
  { value: "11+", label: "11+ Runs" },
];

export const PredictionsPanel: React.FC<Props> = ({
  matchId,
  scorecard,
  leaderboard,
  user,
  token,
  onRequireAuth,
}) => {
  const [myPreds, setMyPreds] = useState<MyPrediction[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const currentInnings = scorecard?.currentInnings ?? 1;
  const currentOver = scorecard?.currentOver ?? 1;
  const oversLimit = scorecard?.oversLimit ?? 5;
  const targetOver = Math.min(oversLimit, currentOver + 1);
  const canPredictNext =
    scorecard?.status !== "completed" && currentOver < oversLimit;

  useEffect(() => {
    if (!token) {
      setMyPreds([]);
      return;
    }
    api
      .getMyPredictions(matchId, token)
      .then((res) => setMyPreds(res.predictions))
      .catch(() => {});
  }, [matchId, token, leaderboard]);

  const existingForTarget = myPreds.find(
    (p) => p.innings === currentInnings && p.over === targetOver
  );

  async function handlePredict(bucket: "0-5" | "6-10" | "11+") {
    if (!user || !token) {
      onRequireAuth();
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await api.submitPrediction(
        matchId,
        currentInnings,
        targetOver,
        bucket,
        token
      );
      setMyPreds((prev) => [...prev, res.prediction]);
      setFeedback({
        type: "ok",
        text: `Locked in "${bucket}" for Innings ${currentInnings}, Over ${targetOver}!`,
      });
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof Error ? err.message : "Prediction failed",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-4">
      {/* Prediction Card */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Target className="w-4 h-4 text-emerald-400" />
            <span>Predict Over {targetOver} (Inn {currentInnings})</span>
          </div>
          <span className="text-[11px] text-slate-400">10 pts exact · 3 pts adjacent</span>
        </div>

        {!canPredictNext ? (
          <div className="flex items-center gap-2 rounded-xl bg-slate-950/60 border border-slate-800 p-3 text-xs text-slate-400">
            <Lock className="w-4 h-4 text-amber-400 shrink-0" />
            <span>Final over of the innings in progress — predictions locked.</span>
          </div>
        ) : existingForTarget ? (
          <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/30 p-3 text-xs text-emerald-300">
            Your pick for Over {targetOver}: <strong>{existingForTarget.bucket}</strong>{" "}
            {existingForTarget.pointsAwarded !== null
              ? `(+${existingForTarget.pointsAwarded} pts)`
              : "(Pending)"}
          </div>
        ) : (
          <div className="grid grid-cols-3 gap-2">
            {BUCKETS.map((b) => (
              <button
                key={b.value}
                type="button"
                disabled={submitting}
                onClick={() => handlePredict(b.value)}
                className="rounded-xl border border-slate-700 bg-slate-800/80 py-2.5 px-2 text-xs sm:text-sm font-semibold text-slate-100 hover:border-emerald-500/60 hover:bg-emerald-500/15 transition disabled:opacity-50"
              >
                {b.label}
              </button>
            ))}
          </div>
        )}

        {feedback && (
          <p
            className={`text-xs ${
              feedback.type === "ok" ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {feedback.text}
          </p>
        )}
      </div>

      {/* Leaderboard */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
          <Award className="w-4 h-4 text-amber-400" />
          <span>Live Leaderboard</span>
        </div>

        {leaderboard.length === 0 ? (
          <p className="text-xs text-slate-400">
            No predictions scored yet. Make a pick for the next over!
          </p>
        ) : (
          <div className="space-y-1.5">
            {leaderboard.slice(0, 10).map((entry) => (
              <div
                key={entry.userId}
                className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-2 text-xs sm:text-sm"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className="w-5 text-center font-bold text-slate-400">
                    #{entry.rank}
                  </span>
                  <span className="font-medium text-slate-200 truncate">
                    {entry.name}
                  </span>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span className="text-[11px] text-slate-500">
                    {entry.exactHits} exact
                  </span>
                  <span className="font-bold text-emerald-400 tabular-nums">
                    {entry.points} pts
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
