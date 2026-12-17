"""Discover trending AI/ML and adjacent engineering stories from multiple feeds."""
from __future__ import annotations
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from difflib import SequenceMatcher
from urllib.parse import urlencode
import requests
from src.llm import ask_llm

TOPICS_FILE = Path("data/topics.json")
HN_SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LinkedInDailyResearch/1.0)"}
NEWS_QUERIES = [
    '"artificial intelligence" OR "AI model" OR "AI agent"',
    '"generative AI" OR LLM OR multimodal',
    '"machine learning" OR deep learning OR data science',
    '"AI coding" OR developer tools OR software engineering AI',
    '"open source AI" OR model release OR inference',
    '"data engineering" OR vector database OR cloud AI',
]
PROMO = re.compile(r"\b(webinar|sponsored|coupon|discount code|hiring now)\b", re.I)

def load_covered() -> list[dict]:
    if not TOPICS_FILE.exists():
        return []
    try:
        data = json.loads(TOPICS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []

def mark_covered(title: str, url: str) -> None:
    covered = load_covered()
    covered.append({"topic": title, "url": url, "date": str(date.today())})
    TOPICS_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOPICS_FILE.write_text(json.dumps(covered[-500:], indent=2, ensure_ascii=False), encoding="utf-8")

def _is_similar(title: str, covered: list[dict]) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    for item in covered[-100:]:
        old = re.sub(r"[^a-z0-9]+", " ", str(item.get("topic", "")).lower()).strip()
        if old and SequenceMatcher(None, normalized, old).ratio() >= 0.78:
            return True
    return False

def _age_hours(published: str | None) -> float | None:
    if not published:
        return None
    try:
        dt = parsedate_to_datetime(published)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds()/3600)
    except Exception:
        return None

def _google_news_candidates(days: int = 5, per_query: int = 15) -> list[dict]:
    """Fetch Google News RSS conservatively; stop querying when rate-limited."""
    items, seen = [], set()
    delay_seconds = max(0.0, float(os.getenv("GOOGLE_NEWS_QUERY_DELAY_SECONDS", "2")))
    for query_index, query in enumerate(NEWS_QUERIES):
        try:
            response = requests.get(
                GOOGLE_NEWS_RSS, params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"},
                headers=HEADERS, timeout=25,
            )
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                print(
                    "[scout] Google News rate-limited (429); stopping remaining RSS queries "
                    f"for this run. Retry-After={retry_after or 'not supplied'}"
                )
                break
            response.raise_for_status()
            root = ET.fromstring(response.content)
            for node in root.findall("./channel/item")[:per_query]:
                title = (node.findtext("title") or "").strip()
                url = (node.findtext("link") or "").strip()
                published = (node.findtext("pubDate") or "").strip()
                source_node = node.find("source")
                source = (source_node.text or "").strip() if source_node is not None else "Google News"
                age = _age_hours(published)
                if not title or not url or url in seen or PROMO.search(title):
                    continue
                if age is not None and age > days * 24:
                    continue
                seen.add(url)
                items.append({"title": title, "url": url, "published_at": published,
                              "age_hours": age, "source": source, "points": 0,
                              "comments": 0, "discovery_source": "Google News RSS"})
        except Exception as exc:
            print(f"[scout] Google News query failed ({query[:45]}): {exc}")
        if query_index < len(NEWS_QUERIES) - 1 and delay_seconds:
            time.sleep(delay_seconds)
    return items

def _hacker_news_candidates(days: int = 5, min_points: int = 5, limit: int = 100) -> list[dict]:
    since = int(time.time()) - days * 86400
    response = requests.get(HN_SEARCH_URL, params={
        "tags": "story", "numericFilters": f"created_at_i>{since},points>={min_points}",
        "hitsPerPage": min(limit, 100),
    }, timeout=25)
    response.raise_for_status()
    items = []
    for hit in response.json().get("hits", []):
        title = (hit.get("title") or "").strip()
        url = hit.get("url") or hit.get("story_url")
        if not title or not url or PROMO.search(title):
            continue
        created = hit.get("created_at_i")
        age = max(0.0, (time.time() - created)/3600) if created else None
        items.append({"title": title, "url": url, "published_at": hit.get("created_at", ""),
                      "age_hours": age, "source": "Hacker News",
                      "points": int(hit.get("points") or 0),
                      "comments": int(hit.get("num_comments") or 0),
                      "discovery_source": "Hacker News"})
    return items

def fetch_candidates() -> list[dict]:
    """Merge recent news and developer-community signals, then deduplicate."""
    candidates = []
    try:
        candidates.extend(_google_news_candidates())
    except Exception as exc:
        print(f"[scout] Google News discovery unavailable: {exc}")
    try:
        candidates.extend(_hacker_news_candidates())
    except Exception as exc:
        print(f"[scout] Hacker News discovery unavailable: {exc}")
    covered = load_covered()
    covered_urls = {x.get("url") for x in covered}
    unique, seen = [], set()
    for item in candidates:
        url = item["url"]
        if url in seen or url in covered_urls or _is_similar(item["title"], covered):
            continue
        seen.add(url)
        unique.append(item)
    # Prioritize recency and meaningful community interest, but leave editorial choice to the LLM.
    unique.sort(key=lambda x: (
        0 if x.get("age_hours") is None else max(0, 120-x["age_hours"]),
        min(x.get("points", 0), 500) * 0.15 + min(x.get("comments", 0), 200) * 0.25
    ), reverse=True)
    return unique

def pick_topic() -> dict:
    candidates = fetch_candidates()
    if not candidates:
        raise RuntimeError("No fresh trending AI/ML/technology stories were found. Nothing will be published.")
    candidates = candidates[:30]
    covered_titles = [x.get("topic", "") for x in load_covered()[-40:]]
    rows = []
    for i, item in enumerate(candidates):
        age = f"{item['age_hours']:.1f} hours old" if item.get("age_hours") is not None else "publication age unknown"
        rows.append(f"{i}. {item['title'][:220]} | {item.get('source','')} | {age} | "
                    f"{item.get('points',0)} HN points | {item['url'][:260]}")
    prompt = (
        "Choose ONE story for today's LinkedIn post for an AI/ML engineer and data scientist. "
        "The niche includes AI, GenAI, LLMs, AI agents, ML research, data science, developer tools, "
        "Python, data engineering, model infrastructure, cloud and practical software engineering. "
        "Choose a genuinely interesting, current, technically meaningful story with a credible source "
        "and a clear practical angle. Prefer primary announcements or substantive reporting. "
        "Balance freshness, relevance, significance and audience usefulness; do not simply choose "
        "the highest engagement. Avoid rumours, low-substance opinion, promotions and duplicates. "
        "Never invent a candidate. Return ONLY its zero-based number.\n\n"
        f"Already posted topics (avoid these): {covered_titles or 'none'}\n\n"
        "CANDIDATES:\n" + "\n".join(rows)
    )
    answer = ask_llm(prompt, system="You are a discerning technology-news editor for a technical LinkedIn audience.")
    match = re.search(r"\b\d+\b", answer)
    if not match:
        raise RuntimeError(f"Topic selector returned invalid choice: {answer!r}")
    idx = int(match.group())
    if idx >= len(candidates):
        raise RuntimeError(f"Topic selector returned out-of-range candidate: {idx}")
    chosen = candidates[idx]
    chosen["discovery_source"] = chosen.get("discovery_source", "Technology news")
    print(f"[scout] selected: {chosen['title']} ({chosen.get('source','')}, {chosen.get('age_hours')}h old)")
    return chosen
