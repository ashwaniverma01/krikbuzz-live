import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type {
  BallEvent,
  ChatMessage,
  InningsSummary,
  LeaderboardEntry,
  Scorecard,
} from "../types";

export type ConnectionState = "connecting" | "live" | "reconnecting" | "offline";

interface UseMatchSocketOptions {
  matchId: string;
  wicketAlertsEnabled: boolean;
}

export function useMatchSocket({ matchId, wicketAlertsEnabled }: UseMatchSocketOptions) {
  const [scorecard, setScorecard] = useState<Scorecard | null>(() => {
    try {
      const cached = localStorage.getItem(`krikbuzz_scorecard_${matchId}`);
      return cached ? (JSON.parse(cached) as Scorecard) : null;
    } catch {
      return null;
    }
  });
  const [balls, setBalls] = useState<BallEvent[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [inningsSummaries, setInningsSummaries] = useState<InningsSummary[]>([]);
  const [connState, setConnState] = useState<ConnectionState>("connecting");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const lastSeqRef = useRef<number>(0);
  const wicketAlertRef = useRef(wicketAlertsEnabled);
  wicketAlertRef.current = wicketAlertsEnabled;

  useEffect(() => {
    let cancelled = false;

    async function loadInitial() {
      setLoading(true);
      setError(null);
      try {
        const [sc, chatRes, lbRes] = await Promise.all([
          api.getScorecard(matchId),
          api.getChat(matchId),
          api.getLeaderboard(matchId),
        ]);
        if (cancelled) return;
        setScorecard(sc);
        setInningsSummaries(sc.inningsSummaries || []);
        setChatMessages(chatRes.messages);
        setLeaderboard(lbRes.leaderboard);
        localStorage.setItem(`krikbuzz_scorecard_${matchId}`, JSON.stringify(sc));
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load match");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadInitial();
    return () => {
      cancelled = true;
    };
  }, [matchId]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let stopped = false;
    let attempt = 0;

    function connect() {
      if (stopped) return;
      setConnState(attempt === 0 ? "connecting" : "reconnecting");

      const apiBase = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const wsBase = apiBase
        ? apiBase.replace(/^https:/, "wss:").replace(/^http:/, "ws:")
        : `${proto}//${window.location.host}`;
      const wsUrl = `${wsBase}/ws?matchId=${encodeURIComponent(
        matchId
      )}&since=${lastSeqRef.current}`;

      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        attempt = 0;
        setConnState("live");
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);

          if (msg.type === "ball") {
            const ball = msg as BallEvent;
            lastSeqRef.current = Math.max(lastSeqRef.current, ball.seq);

            setBalls((prev) => {
              if (prev.some((b) => b.seq === ball.seq)) return prev;
              return [ball, ...prev].slice(0, 120);
            });

            if (ball.scorecard) {
              setScorecard(ball.scorecard);
              localStorage.setItem(
                `krikbuzz_scorecard_${matchId}`,
                JSON.stringify(ball.scorecard)
              );
            }

            if (
              ball.isWicket &&
              !msg.replayed &&
              wicketAlertRef.current &&
              "Notification" in window &&
              Notification.permission === "granted"
            ) {
              new Notification(`WICKET! ${ball.batsman} OUT`, {
                body: `${ball.bowler} strikes (${ball.wicketType || "out"}) — Over ${ball.over}.${ball.ball}`,
                icon: "/icon.svg",
              });
            }
          } else if (msg.type === "commentary") {
            setBalls((prev) =>
              prev.map((b) =>
                b.seq === msg.seq ? { ...b, commentary: msg.commentary } : b
              )
            );
          } else if (msg.type === "chat") {
            const chatMsg: ChatMessage = {
              id: msg.id,
              matchId: msg.matchId,
              userId: msg.userId,
              userName: msg.userName,
              text: msg.text,
              createdAt: msg.createdAt,
            };
            setChatMessages((prev) => {
              if (prev.some((m) => m.id === chatMsg.id)) return prev;
              return [...prev, chatMsg].slice(-80);
            });
          } else if (msg.type === "leaderboard") {
            setLeaderboard(msg.leaderboard || []);
          } else if (msg.type === "innings_summary" && msg.summary) {
            setInningsSummaries((prev) => {
              const filtered = prev.filter((s) => s.innings !== msg.summary.innings);
              return [...filtered, msg.summary];
            });
          } else if (msg.type === "match_reset") {
            setBalls([]);
            setInningsSummaries([]);
            api.getScorecard(matchId).then((sc) => setScorecard(sc)).catch(() => {});
          }
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onclose = () => {
        if (stopped) return;
        setConnState(navigator.onLine ? "reconnecting" : "offline");
        const delay = Math.min(8000, 800 * Math.pow(1.6, attempt));
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      };

      ws.onerror = () => {
        ws?.close();
      };
    }

    connect();

    const handleOnline = () => {
      if (ws?.readyState !== WebSocket.OPEN) {
        if (reconnectTimer) clearTimeout(reconnectTimer);
        connect();
      }
    };
    const handleOffline = () => setConnState("offline");

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    return () => {
      stopped = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      ws?.close();
    };
  }, [matchId]);

  return {
    scorecard,
    balls,
    chatMessages,
    leaderboard,
    inningsSummaries,
    connState,
    loading,
    error,
    setChatMessages,
  };
}
