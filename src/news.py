"""
Picks a real, recent AI news story for a YouTube Short.

Headlines come from public RSS/Atom feeds (no key needed). Gemini (free text
tier) chooses the story that suits the channel and extracts the facts; if
Gemini is unavailable, the local Ollama model does the same job. Stories that
were already covered are remembered in .mp/news_history.json.
"""
import os
import re
from difflib import SequenceMatcher
import json
import html
import requests
import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

from status import *
from config import ROOT_DIR, get_verbose, get_news_feeds
from llm_provider import generate_text, gemini_generate

ATOM = "{http://www.w3.org/2005/Atom}"
HISTORY_PATH = os.path.join(ROOT_DIR, ".mp", "news_history.json")
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) MoneyPrinterV2-news-reader"


def _text(element, *tags) -> str:
    for tag in tags:
        found = element.find(tag)
        if found is not None:
            value = found.text or found.get("href") or ""
            if value.strip():
                return value.strip()
    return ""


def _parse_date(value: str):
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except Exception:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except Exception:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _clean(value: str, limit: int = 300) -> str:
    value = html.unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return " ".join(value.split())[:limit]


def fetch_headlines(max_age_hours: int = 48) -> list:
    """
    Fetches recent items from the configured feeds, newest first.

    Returns:
        headlines (list): dicts with title, link, summary, source, published
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    headlines, seen = [], set()

    for feed in get_news_feeds():
        try:
            response = requests.get(feed, timeout=20, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            root = ET.fromstring(response.content)
        except Exception as e:
            if get_verbose():
                warning(f"Could not read news feed {feed}: {e}")
            continue

        source = _text(root, "channel/title", f"{ATOM}title") or feed
        items = root.findall(".//item") or root.findall(f".//{ATOM}entry")
        for item in items[:30]:
            title = _clean(_text(item, "title", f"{ATOM}title"), 200)
            link_el = item.find(f"{ATOM}link")
            link = _text(item, "link") or (link_el.get("href") if link_el is not None else "")
            published = _parse_date(
                _text(item, "pubDate", f"{ATOM}published", f"{ATOM}updated")
            )
            if not title or not link or (published and published < cutoff):
                continue
            if title.lower() in seen:
                continue
            seen.add(title.lower())
            headlines.append({
                "title": title,
                "link": link,
                "summary": _clean(_text(item, "description", f"{ATOM}summary", f"{ATOM}content")),
                "source": _clean(source, 60),
                "published": published.isoformat() if published else "",
            })

    headlines.sort(key=lambda h: h["published"], reverse=True)
    return headlines


def _load_history() -> list:
    try:
        with open(HISTORY_PATH, "r") as file:
            return json.load(file)
    except Exception:
        return []


def _save_history(history: list) -> None:
    with open(HISTORY_PATH, "w") as file:
        json.dump(history[-300:], file, indent=2)


def _parse_json(text: str):
    text = (text or "").replace("```json", "").replace("```", "")
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def _distinct(facts: list) -> list:
    """Drops facts that mostly repeat an earlier one in other words."""
    kept = []
    for fact in facts:
        words = re.sub(r"[^a-z0-9 ]", "", fact.lower()).split()
        if all(SequenceMatcher(None, words, k).ratio() < 0.6 for _, k in kept):
            kept.append((fact, words))
    return [f for f, _ in kept]


def pick_news_story():
    """
    Chooses one fresh AI news story that has not been covered yet.

    Returns:
        story (dict | None): topic, facts, url, title, source — or None.
    """
    history = _load_history()
    covered = {h.get("link") for h in history} | {h.get("title", "").lower() for h in history}
    headlines = [
        h for h in fetch_headlines()
        if h["link"] not in covered and h["title"].lower() not in covered
    ][:40]

    if not headlines:
        warning("No new AI headlines found in the configured news feeds.")
        return None

    listing = "\n".join(
        f"{i}. [{h['source']}] {h['title']} :: {h['summary']}"
        for i, h in enumerate(headlines, start=1)
    )
    prompt = f"""
You are the editor of a YouTube Shorts channel about AI for university students
and working tech professionals. From the numbered headlines below, pick the ONE
story that is most useful and interesting for that audience.

Pick a story the viewer can USE: a new AI model, an AI tool or feature for
coding, studying or work, a developer tool or API change, or a practical change
people can try today. It must matter to someone who writes code or uses AI
tools for work, and there must be something concrete to show or try.
Never pick: politics, lawsuits, crime, violence, sexual content, deaths,
layoffs, funding rounds, company drama, stock prices, executives' opinions,
or consumer gadgets, phones and cameras.

Return ONLY a JSON object, no other text:
{{"index": <number of the chosen headline>,
  "topic": "<one-line video idea, under 25 words, naming the company and product>",
  "facts": ["<3 to 5 short facts taken ONLY from that headline and summary>"]}}
Each fact must say something the others do not; never restate the headline in
other words. If no headline has at least 3 different concrete facts in its
summary, return {{"index": 0}} instead.

Headlines:
{listing}
"""

    completion = gemini_generate(prompt)
    if completion is None:
        info(" => Gemini unavailable, choosing the news story with the local model.")
        completion = generate_text(prompt, use_gemini=False)

    choice = _parse_json(completion)
    if isinstance(choice, dict) and str(choice.get("index")) == "0":
        warning("No news story has enough facts for a Short today, skipping news.")
        return None
    try:
        story = headlines[int(choice["index"]) - 1]
        topic = " ".join(str(choice["topic"]).split())
        facts = [" ".join(str(f).split()) for f in choice.get("facts", []) if str(f).strip()]
    except Exception:
        warning("Could not understand the news selection, using the newest headline.")
        story = headlines[0]
        topic = story["title"]
        facts = [story["summary"]] if story["summary"] else []

    facts = _distinct(facts)

    history.append({
        "title": story["title"],
        "link": story["link"],
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    _save_history(history)

    if len(facts) < 2:
        warning(f"Skipping news story with too few facts: {story['title']}")
        return None

    success(f" => News story: {story['title']} ({story['source']})")
    return {
        "topic": topic,
        "facts": facts,
        "url": story["link"],
        "title": story["title"],
        "source": story["source"],
    }
