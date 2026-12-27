from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional
import httpx

from app.config import get_settings

logger = logging.getLogger("krikbuzz.ai")

ABUSE_PATTERNS = [
    r"\b(fuck|shit|bitch|asshole|bastard|dick|cunt|whore|slut)\b",
    r"\b(kill\s+yourself|kys|die\s+loser)\b",
    r"\b(idiot|moron|stupid\s+f+)\b",
]
_ABUSE_RE = re.compile("|".join(ABUSE_PATTERNS), re.IGNORECASE)


async def _call_gemini(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.2,
    max_tokens: int = 220,
    timeout: float = 8.0,
) -> Optional[str]:
    settings = get_settings()
    if not settings.gemini_api_key:
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                logger.warning("Gemini API returned %s: %s", resp.status_code, resp.text[:200])
                return None
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            if not parts:
                return None
            return str(parts[0].get("text", "")).strip()
    except Exception as exc:
        logger.warning("Gemini call failed: %s", exc)
        return None


def _fallback_commentary(ball: dict[str, Any]) -> str:
    batsman = ball["batsman"]
    bowler = ball["bowler"]
    runs_bat = ball["runsBatter"]
    extra = ball.get("extraType")
    if ball["isWicket"]:
        wtype = ball.get("wicketType") or "out"
        return f"OUT! {bowler} strikes — {batsman} departs ({wtype})!"
    if extra == "wide":
        return f"Wide down the leg side from {bowler}, {ball['runsExtras']} extra run(s)."
    if extra == "noball":
        return f"No-ball from {bowler}! {batsman} picks up {runs_bat} off the free delivery."
    if runs_bat == 6:
        return f"MAXIMUM! {batsman} launches {bowler} high over the ropes for SIX!"
    if runs_bat == 4:
        return f"CRACKING FOUR! {batsman} threads the gap off {bowler} to the boundary."
    if runs_bat == 0:
        return f"Tight line from {bowler}, {batsman} defends solidly for a dot ball."
    return f"{batsman} works {bowler} into the gap for {runs_bat} run{'s' if runs_bat > 1 else ''}."


async def generate_ball_commentary(ball: dict[str, Any]) -> str:
    """Generate one punchy line of commentary strictly from the ball data."""
    prompt = (
        "Generate ONE crisp, exciting TV-style cricket commentary sentence (max 22 words) "
        "using ONLY these exact ball facts. Do not invent match totals, crowd details, or other stats:\n"
        f"{json.dumps(ball)}"
    )
    text = await _call_gemini(
        prompt,
        system_instruction="You are a live cricket commentator. Output exactly one sentence, no quotes.",
        temperature=0.5,
        max_tokens=70,
        timeout=5.0,
    )
    if text:
        return text.replace("\n", " ").strip()
    return _fallback_commentary(ball)


async def moderate_chat_message(text: str) -> tuple[bool, str]:
    """
    Check fan chat message for abuse, hate speech, harassment, or spam.
    Returns (allowed, reason).
    """
    cleaned = text.strip()
    if not cleaned:
        return False, "Message cannot be empty."

    if _ABUSE_RE.search(cleaned):
        return False, "Message blocked by moderation: abusive or offensive language."

    # Optional Gemini moderation if API key is configured
    prompt = (
        "Classify if the following live sports fan chat message contains hate speech, "
        "slurs, severe profanity, harassment, threats, or spam.\n"
        "Reply ONLY with JSON: {\"allow\": true/false, \"reason\": \"short reason\"}.\n"
        f"Message: {json.dumps(cleaned)}"
    )
    ai_resp = await _call_gemini(
        prompt,
        system_instruction="You are a strict content moderator. Output valid JSON only.",
        temperature=0.0,
        max_tokens=60,
        timeout=4.0,
    )
    if ai_resp:
        try:
            # Strip markdown code fences if present
            raw = ai_resp.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("allow") is False:
                return False, str(parsed.get("reason") or "Blocked by AI moderation.")
        except Exception:
            pass

    return True, "ok"


def _deterministic_ask_fallback(question: str, scorecard: dict[str, Any]) -> str:
    q = question.lower()
    inn = str(scorecard.get("currentInnings", 1))
    batters = scorecard.get("batting", {}).get(inn, [])
    bowlers = scorecard.get("bowling", {}).get(inn, [])

    if "top scorer" in q or "most runs" in q or "highest scorer" in q:
        all_batters = [b for card in scorecard.get("batting", {}).values() for b in card]
        if not all_batters:
            return "No deliveries have been bowled yet, so there is no top scorer yet."
        top = max(all_batters, key=lambda x: x["runs"])
        return f"The top scorer so far is {top['name']} with {top['runs']} runs off {top['balls']} balls (SR {top['strikeRate']})."

    if "best bowler" in q or "most wickets" in q or "top bowler" in q:
        all_bowlers = [b for card in scorecard.get("bowling", {}).values() for b in card]
        if not all_bowlers:
            return "No deliveries have been bowled yet, so there are no bowling figures yet."
        top = max(all_bowlers, key=lambda x: (x["wickets"], -x["economy"]))
        return f"The leading bowler is {top['name']} with {top['wickets']} wicket(s) for {top['runs']} runs in {top['overs']} overs."

    if "score" in q or "run rate" in q or "overs" in q:
        return (
            f"{scorecard['battingTeam']} is {scorecard['runs']}/{scorecard['wickets']} "
            f"in {scorecard['overs']} overs (CRR {scorecard['runRate']})."
        )

    return (
        "I can only answer questions about the recorded match data (scores, batters, bowlers, "
        "overs, wickets, and run rates). That question cannot be answered from the stored match data."
    )


async def ask_match_ai(question: str, scorecard: dict[str, Any]) -> str:
    """
    Grounded Q&A over deterministic scorecard JSON.
    Refuses questions that cannot be answered from stored match data.
    """
    system_prompt = (
        "You are Krikbuzz AI Match Analyst. Answer the user's question STRICTLY using ONLY "
        "the JSON match data provided below.\n"
        "RULES:\n"
        "1. NEVER invent, estimate, or extrapolate any number, player, or event not present in the JSON.\n"
        "2. If the JSON does not contain enough information to answer (e.g., weather, player age, "
        "pitch conditions, future outcomes, or players not in the scorecard), clearly refuse by saying "
        "the stored match data does not contain that information.\n"
        "3. Keep your answer concise (1-3 sentences) and cite exact figures from the JSON."
    )
    prompt = f"MATCH DATA:\n{json.dumps(scorecard)}\n\nQUESTION: {question}"

    text = await _call_gemini(
        prompt,
        system_instruction=system_prompt,
        temperature=0.0,
        max_tokens=200,
        timeout=8.0,
    )
    if text:
        return text
    return _deterministic_ask_fallback(question, scorecard)


async def generate_innings_summary(innings_num: int, scorecard: dict[str, Any]) -> dict[str, Any]:
    """G2: Generate 3 highlights when an innings ends."""
    inn_key = str(innings_num)
    inn_stats = scorecard.get("innings", {}).get(inn_key, {})
    batters = scorecard.get("batting", {}).get(inn_key, [])
    bowlers = scorecard.get("bowling", {}).get(inn_key, [])

    context = {
        "innings": innings_num,
        "summary": inn_stats,
        "batting": batters,
        "bowling": bowlers,
    }
    prompt = (
        "Summarize this completed cricket innings in exactly 3 short bullet highlights "
        "using ONLY the provided JSON stats. Return JSON: {\"highlights\": [\"...\", \"...\", \"...\"]}.\n"
        f"{json.dumps(context)}"
    )
    ai_resp = await _call_gemini(
        prompt,
        system_instruction="Output valid JSON with a 'highlights' array of 3 strings.",
        temperature=0.2,
        max_tokens=220,
        timeout=8.0,
    )
    if ai_resp:
        try:
            raw = ai_resp.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(raw)
            highlights = parsed.get("highlights")
            if isinstance(highlights, list) and len(highlights) >= 1:
                return {"innings": innings_num, "highlights": [str(h) for h in highlights[:3]]}
        except Exception:
            pass

    # Deterministic fallback highlights
    top_bat = max(batters, key=lambda x: x["runs"], default=None)
    top_bowl = max(bowlers, key=lambda x: (x["wickets"], -x["runs"]), default=None)
    highlights = [
        f"{inn_stats.get('battingTeam', 'Team')} posted {inn_stats.get('runs', 0)}/{inn_stats.get('wickets', 0)} in {inn_stats.get('overs', '0.0')} overs (RR {inn_stats.get('runRate', 0.0)})."
    ]
    if top_bat:
        highlights.append(f"Top batter: {top_bat['name']} scored {top_bat['runs']} ({top_bat['balls']}b, {top_bat['fours']}x4, {top_bat['sixes']}x6).")
    if top_bowl:
        highlights.append(f"Top bowler: {top_bowl['name']} took {top_bowl['wickets']}/{top_bowl['runs']} in {top_bowl['overs']} overs.")
    return {"innings": innings_num, "highlights": highlights[:3]}
