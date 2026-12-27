import type {
  BallEvent,
  ChatMessage,
  LeaderboardEntry,
  MyPrediction,
  Scorecard,
  User,
} from "../types";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`) as Error & {
      status?: number;
    };
    err.status = res.status;
    throw err;
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),

  signup: (email: string, password: string, name: string) =>
    request<{ token: string; user: User }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),

  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  getScorecard: (matchId: string) =>
    request<Scorecard>(`/api/matches/${matchId}/scorecard`),

  getBalls: (matchId: string, since = 0) =>
    request<{ balls: BallEvent[] }>(`/api/matches/${matchId}/balls?since=${since}`),

  submitPrediction: (
    matchId: string,
    innings: number,
    over: number,
    bucket: "0-5" | "6-10" | "11+",
    token: string
  ) =>
    request<{ prediction: MyPrediction }>(
      `/api/matches/${matchId}/predictions`,
      {
        method: "POST",
        body: JSON.stringify({ innings, over, bucket }),
      },
      token
    ),

  getMyPredictions: (matchId: string, token: string) =>
    request<{ predictions: MyPrediction[] }>(
      `/api/matches/${matchId}/predictions/mine`,
      {},
      token
    ),

  getLeaderboard: (matchId: string) =>
    request<{ leaderboard: LeaderboardEntry[] }>(`/api/matches/${matchId}/leaderboard`),

  getChat: (matchId: string) =>
    request<{ messages: ChatMessage[] }>(`/api/matches/${matchId}/chat`),

  postChat: (matchId: string, text: string, token: string) =>
    request<{ message: ChatMessage }>(
      `/api/matches/${matchId}/chat`,
      {
        method: "POST",
        body: JSON.stringify({ text }),
      },
      token
    ),

  askMatch: (matchId: string, question: string) =>
    request<{ answer: string }>(`/api/matches/${matchId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  simulateBall: (matchId: string, count: number, token: string) =>
    request<{ count: number }>(
      `/api/matches/${matchId}/simulate`,
      {
        method: "POST",
        body: JSON.stringify({ count }),
      },
      token
    ),
};
