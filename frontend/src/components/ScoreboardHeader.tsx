import React from "react";
import { Bell, BellOff, Radio, WifiOff } from "lucide-react";
import type { Scorecard } from "../types";
import type { ConnectionState } from "../hooks/useMatchSocket";

interface Props {
  scorecard: Scorecard | null;
  connState: ConnectionState;
  wicketAlertsEnabled: boolean;
  onToggleWicketAlerts: () => void;
}

export const ScoreboardHeader: React.FC<Props> = ({
  scorecard,
  connState,
  wicketAlertsEnabled,
  onToggleWicketAlerts,
}) => {
  if (!scorecard) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5 animate-pulse">
        <div className="h-5 w-48 bg-slate-800 rounded mb-3" />
        <div className="h-10 w-36 bg-slate-800 rounded" />
      </div>
    );
  }

  const badgeColor =
    connState === "live"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : connState === "offline"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-300 border-amber-500/30";

  return (
    <section
      aria-label="Live Scoreboard"
      aria-live="polite"
      className="relative overflow-hidden rounded-2xl border border-slate-800/90 bg-gradient-to-br from-slate-900 via-[#0f172a] to-slate-950 p-4 sm:p-6 shadow-2xl"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeColor}`}>
            {connState === "offline" ? (
              <WifiOff className="w-3.5 h-3.5" />
            ) : (
              <Radio className={`w-3.5 h-3.5 ${connState === "live" ? "animate-pulse" : ""}`} />
            )}
            {connState === "live"
              ? "LIVE"
              : connState === "reconnecting"
              ? "RECONNECTING"
              : connState === "offline"
              ? "OFFLINE (CACHED)"
              : "CONNECTING"}
          </span>
          <h1 className="text-sm sm:text-base font-semibold text-slate-200 truncate">
            {scorecard.title}
          </h1>
        </div>

        <button
          type="button"
          onClick={onToggleWicketAlerts}
          aria-pressed={wicketAlertsEnabled}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
            wicketAlertsEnabled
              ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
              : "border-slate-700 bg-slate-800/60 text-slate-300 hover:bg-slate-800"
          }`}
          title="Toggle browser notifications for wickets"
        >
          {wicketAlertsEnabled ? <Bell className="w-3.5 h-3.5" /> : <BellOff className="w-3.5 h-3.5" />}
          <span className="hidden sm:inline">Wicket Alerts</span>
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
        {/* Main Score */}
        <div>
          <div className="flex items-baseline gap-3">
            <span className="text-xs font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
              {scorecard.battingTeam}
            </span>
            <span className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white tabular-nums">
              {scorecard.runs}/{scorecard.wickets}
            </span>
            <span className="text-lg sm:text-xl font-semibold text-slate-400 tabular-nums">
              ({scorecard.overs}/{scorecard.oversLimit} ov)
            </span>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs sm:text-sm text-slate-400">
            <span>
              CRR: <strong className="text-slate-200">{scorecard.runRate.toFixed(2)}</strong>
            </span>
            <span>
              Innings: <strong className="text-slate-200">{scorecard.currentInnings}/2</strong>
            </span>
            {scorecard.target !== null && (
              <span className="text-amber-300 font-medium">
                Target: {scorecard.target} (Need {Math.max(0, scorecard.target - scorecard.runs)})
              </span>
            )}
          </div>
        </div>

        {/* Crease & Bowler */}
        <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-950/60 border border-slate-800/80 p-3 text-xs sm:text-sm">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-slate-500">At Crease</p>
            <p className="font-semibold text-emerald-300 truncate">
              {scorecard.currentBatsman ? `${scorecard.currentBatsman} *` : "—"}
            </p>
            <p className="text-slate-400 truncate">
              {scorecard.currentNonStriker || "—"}
            </p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wider text-slate-500">Bowling</p>
            <p className="font-semibold text-sky-300 truncate">
              {scorecard.currentBowler || "—"}
            </p>
            <p className="text-slate-500 text-xs">{scorecard.bowlingTeam}</p>
          </div>
        </div>

        {/* Recent 6 Balls */}
        <div className="flex flex-col items-start md:items-end gap-1.5">
          <span className="text-[11px] uppercase tracking-wider text-slate-500">
            Last 6 Deliveries
          </span>
          <div className="flex items-center gap-1.5 flex-wrap">
            {scorecard.recentBalls.length === 0 ? (
              <span className="text-xs text-slate-500">Waiting for first ball...</span>
            ) : (
              scorecard.recentBalls.map((b) => {
                const chipStyle = b.isWicket
                  ? "bg-rose-600 text-white border-rose-400"
                  : b.runs >= 6
                  ? "bg-emerald-500 text-slate-950 font-bold border-emerald-300"
                  : b.runs === 4
                  ? "bg-sky-500 text-slate-950 font-bold border-sky-300"
                  : "bg-slate-800 text-slate-200 border-slate-700";
                return (
                  <span
                    key={b.seq}
                    className={`inline-flex h-8 min-w-8 px-1.5 items-center justify-center rounded-full border text-xs font-semibold tabular-nums ${chipStyle}`}
                  >
                    {b.label}
                  </span>
                );
              })
            )}
          </div>
        </div>
      </div>
    </section>
  );
};
