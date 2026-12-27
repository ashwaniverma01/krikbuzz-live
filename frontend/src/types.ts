export interface User {
  id: string;
  email: string;
  name: string;
  role: "fan" | "admin";
}

export interface RecentBallChip {
  seq: number;
  innings: number;
  over: number;
  ball: number;
  label: string;
  runs: number;
  isWicket: boolean;
}

export interface BatterStat {
  name: string;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  out: boolean;
  wicketType: string | null;
  strikeRate: number;
}

export interface BowlerStat {
  name: string;
  legalBalls: number;
  overs: string;
  runs: number;
  wickets: number;
  economy: number;
}

export interface InningsSummary {
  innings: number;
  highlights: string[];
}

export interface Scorecard {
  matchId: string;
  title: string;
  teamA: string;
  teamB: string;
  oversLimit: number;
  status: "live" | "innings_break" | "completed";
  currentInnings: number;
  currentOver: number;
  target: number | null;
  runs: number;
  wickets: number;
  overs: string;
  legalBalls: number;
  runRate: number;
  battingTeam: string;
  bowlingTeam: string;
  currentBatsman: string | null;
  currentNonStriker: string | null;
  currentBowler: string | null;
  recentBalls: RecentBallChip[];
  batting: Record<string, BatterStat[]>;
  bowling: Record<string, BowlerStat[]>;
  inningsSummaries?: InningsSummary[];
  lastSeq: number;
}

export interface BallEvent {
  seq: number;
  matchId: string;
  innings: number;
  over: number;
  ball: number;
  legalBallNum: number;
  batsman: string;
  nonStriker: string;
  bowler: string;
  runsBatter: number;
  runsExtras: number;
  extraType: "wide" | "noball" | "bye" | "legbye" | null;
  isWicket: boolean;
  wicketType: string | null;
  commentary: string;
  createdAt: string;
  scorecard?: Scorecard;
}

export interface LeaderboardEntry {
  rank: number;
  userId: string;
  name: string;
  points: number;
  totalPredictions: number;
  exactHits: number;
}

export interface ChatMessage {
  id: string;
  matchId: string;
  userId: string;
  userName: string;
  text: string;
  createdAt: string;
}

export interface MyPrediction {
  id: string;
  innings: number;
  over: number;
  bucket: "0-5" | "6-10" | "11+";
  pointsAwarded: number | null;
  createdAt: string;
}
