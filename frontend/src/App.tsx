import React, { useState } from "react";
import { Bot, LogOut, MessageSquare, Play, Radio, Shield, Target, User as UserIcon } from "lucide-react";
import { api } from "./api/client";
import { AskMatchPanel } from "./components/AskMatchPanel";
import { AuthModal } from "./components/AuthModal";
import { BallFeed } from "./components/BallFeed";
import { ChatPanel } from "./components/ChatPanel";
import { PredictionsPanel } from "./components/PredictionsPanel";
import { ScoreboardHeader } from "./components/ScoreboardHeader";
import { useMatchSocket } from "./hooks/useMatchSocket";
import type { User } from "./types";

type MobileTab = "feed" | "predict" | "chat" | "ask";

export function App() {
  const matchId = "demo";
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("krikbuzz_token"));
  const [user, setUser] = useState<User | null>(() => {
    try {
      const raw = localStorage.getItem("krikbuzz_user");
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  });
  const [authOpen, setAuthOpen] = useState(false);
  const [mobileTab, setMobileTab] = useState<MobileTab>("feed");
  const [wicketAlerts, setWicketAlerts] = useState(false);

  const {
    scorecard,
    balls,
    chatMessages,
    leaderboard,
    inningsSummaries,
    connState,
    loading,
    error,
  } = useMatchSocket({ matchId, wicketAlertsEnabled: wicketAlerts });

  function handleAuthSuccess(newToken: string, newUser: User) {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem("krikbuzz_token", newToken);
    localStorage.setItem("krikbuzz_user", JSON.stringify(newUser));
  }

  function handleLogout() {
    setToken(null);
    setUser(null);
    localStorage.removeItem("krikbuzz_token");
    localStorage.removeItem("krikbuzz_user");
  }

  async function toggleWicketAlerts() {
    if (!wicketAlerts && "Notification" in window && Notification.permission !== "granted") {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") return;
    }
    setWicketAlerts((v) => !v);
  }

  async function handleAdminSimulate() {
    if (!token) return;
    try {
      await api.simulateBall(matchId, 1, token);
    } catch {
      // Ignore
    }
  }

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100 pb-20 lg:pb-8">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#090d16]/90 backdrop-blur-md">
        <div className="mx-auto max-w-7xl px-4 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-500/20 text-emerald-400 font-black">
              K
            </span>
            <span className="font-extrabold tracking-tight text-white">
              Krikbuzz <span className="text-emerald-400">Live</span>
            </span>
          </div>

          <div className="flex items-center gap-2">
            {user?.role === "admin" && (
              <button
                type="button"
                onClick={handleAdminSimulate}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/25"
                title="Admin: Bowl next ball immediately"
              >
                <Play className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Bowl Ball</span>
              </button>
            )}

            {user ? (
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800/80 px-2.5 py-1.5 text-xs text-slate-200">
                  {user.role === "admin" ? (
                    <Shield className="w-3.5 h-3.5 text-amber-400" />
                  ) : (
                    <UserIcon className="w-3.5 h-3.5 text-emerald-400" />
                  )}
                  <span className="max-w-24 truncate">{user.name}</span>
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Log out"
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAuthOpen(true)}
                className="rounded-xl bg-emerald-500 px-3.5 py-1.5 text-xs sm:text-sm font-bold text-slate-950 hover:bg-emerald-400 transition"
              >
                Sign In
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pt-4 space-y-5">
        {error && (
          <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-500/15 p-3 text-xs sm:text-sm text-rose-300">
            {error}
          </div>
        )}

        <ScoreboardHeader
          scorecard={scorecard}
          connState={connState}
          wicketAlertsEnabled={wicketAlerts}
          onToggleWicketAlerts={toggleWicketAlerts}
        />

        {/* Desktop 3-column layout; Mobile tab-switched */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className={`lg:col-span-5 ${mobileTab === "feed" ? "block" : "hidden lg:block"}`}>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2.5">
              Ball-by-Ball Commentary
            </h2>
            <BallFeed
              balls={balls}
              inningsSummaries={inningsSummaries}
              loading={loading}
            />
          </div>

          <div className={`lg:col-span-4 space-y-5 ${mobileTab === "predict" || mobileTab === "ask" ? "block" : "hidden lg:block"}`}>
            <div className={mobileTab === "predict" ? "block" : "hidden lg:block"}>
              <PredictionsPanel
                matchId={matchId}
                scorecard={scorecard}
                leaderboard={leaderboard}
                user={user}
                token={token}
                onRequireAuth={() => setAuthOpen(true)}
              />
            </div>
            <div className={mobileTab === "ask" ? "block" : "hidden lg:block"}>
              <AskMatchPanel matchId={matchId} />
            </div>
          </div>

          <div className={`lg:col-span-3 ${mobileTab === "chat" ? "block" : "hidden lg:block"}`}>
            <ChatPanel
              matchId={matchId}
              messages={chatMessages}
              user={user}
              token={token}
              onRequireAuth={() => setAuthOpen(true)}
            />
          </div>
        </div>
      </main>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile sections"
        className="lg:hidden fixed bottom-0 inset-x-0 z-30 border-t border-slate-800 bg-[#090d16]/95 backdrop-blur-md grid grid-cols-4 h-16"
      >
        {[
          { id: "feed" as const, label: "Live", icon: Radio },
          { id: "predict" as const, label: "Predict", icon: Target },
          { id: "chat" as const, label: "Chat", icon: MessageSquare },
          { id: "ask" as const, label: "Ask AI", icon: Bot },
        ].map((item) => {
          const Icon = item.icon;
          const active = mobileTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setMobileTab(item.id)}
              className={`flex flex-col items-center justify-center gap-1 text-[11px] font-medium ${
                active ? "text-emerald-400" : "text-slate-400"
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onAuthSuccess={handleAuthSuccess}
      />
    </div>
  );
}

export default App;
