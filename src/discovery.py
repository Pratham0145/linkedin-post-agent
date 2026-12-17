"""Topic-led web discovery using Groq query expansion and Google News RSS."""
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import requests

from src.llm import ask_llm

GOOGLE_NEWS_RSS = "https://news.google.com/rss/search"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LinkedInResearchBot/1.0)"}


def _json_from_text(raw: str) -> dict:
    start = raw.find("{")
    if start < 0:
        raise ValueError("LLM did not return a JSON object")
    value, _ = json.JSONDecoder().raw_decode(raw[start:])
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def expand_topic(topic: str) -> list[str]:
    """Turn a natural-language topic into several broad, searchable queries."""
    prompt = (
        "Understand the user's topic and create 4 distinct web search queries. "
        "Do not just repeat the exact wording. Include likely official announcement names, "
        "related technical concepts, and credible coverage queries. Keep queries concise. "
        'Return JSON only: {"queries": ["query 1", "query 2", "query 3", "query 4"]}.\n\n'
        f"User topic: {topic}"
    )
    raw = ask_llm(prompt, system="You are an expert research librarian and technology news researcher.")
    data = _json_from_text(raw)
    queries = data.get("queries", [])
    if not isinstance(queries, list):
        raise ValueError("Topic expansion did not return a query list")
    cleaned = []
    for query in queries:
        if isinstance(query, str) and query.strip():
            query = query.strip()
            if query.lower() not in [x.lower() for x in cleaned]:
                cleaned.append(query)
    if not cleaned:
        # Broad fallback: preserve meaning without requiring the full phrase verbatim.
        cleaned = [topic]
    return cleaned[:5]


def search_google_news(query: str, limit: int = 12) -> list[dict]:
    params = {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}
    response = requests.get(GOOGLE_NEWS_RSS, params=params, headers=HEADERS, timeout=25)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    results = []
    for item in root.findall("./channel/item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        source_node = item.find("source")
        source = (source_node.text or "").strip() if source_node is not None else "Google News"
        published = (item.findtext("pubDate") or "").strip()
        if title and link:
            results.append({
                "title": title,
                "url": link,
                "source": source,
                "published_at": published,
                "discovery_source": "Google News RSS",
                "matched_query": query,
            })
    return results


def choose_best_source(topic: str, candidates: list[dict]) -> dict:
    # De-duplicate URLs before ranking.
    unique = {}
    for item in candidates:
        url = item.get("url")
        if url:
            unique.setdefault(url, item)
    candidates = list(unique.values())

    if not candidates:
        raise RuntimeError(
            f"No articles found for topic '{topic}'. Try a broader topic or provide --url."
        )

    # Lightweight local ranking keeps the Groq selection prompt small.
    topic_terms = {
        token.lower() for token in re.findall(r"[a-zA-Z0-9]{3,}", topic)
        if token.lower() not in {"the", "and", "for", "with", "assistant"}
    }

    def shortlist_score(item: dict) -> int:
        title = item.get("title", "").lower()
        query = item.get("matched_query", "").lower()
        score = sum(2 for term in topic_terms if term in title)
        score += sum(1 for term in topic_terms if term in query)
        source = item.get("source", "").lower()
        if any(name in source for name in ("openai", "google", "microsoft", "anthropic")):
            score += 2
        return score

    candidates.sort(key=shortlist_score, reverse=True)
    candidates = candidates[:12]

    rows = [
        f"{i}. {item.get('title', '')[:180]} | "
        f"Source: {item.get('source', 'Unknown')[:60]} | "
        f"Date: {item.get('published_at', '')[:45]} | "
        f"URL: {item.get('url', '')[:220]}"
        for i, item in enumerate(candidates)
    ]
    prompt = (
        "Select the single best source for a factual LinkedIn explainer about the user's topic. "
        "Prioritize direct relevance, primary/official sources, trustworthy reporting, recency, "
        "and enough substance to research. A related technical development can be relevant even "
        "when the exact topic wording is absent. Reject unrelated stories that only share generic "
        "keywords. If none are genuinely relevant, return -1. Return ONLY the candidate number.\n\n"
        f"USER TOPIC: {topic}\n\nCANDIDATES:\n" + "\n".join(rows)
    )
    answer = ask_llm(
        prompt,
        system="You are a strict technology research editor. Never force a match.",
    )
    match = re.search(r"-?\d+", answer)
    if not match:
        raise RuntimeError(f"Source selector returned an invalid choice: {answer!r}")
    index = int(match.group())
    if index == -1:
        raise RuntimeError(f"Search results were not sufficiently relevant to '{topic}'.")
    if index < 0 or index >= len(candidates):
        raise RuntimeError(f"Source selector returned out-of-range candidate: {index}")
    chosen = candidates[index]
    chosen["requested_topic"] = topic
    chosen["discovery_source"] = f"Google News RSS ({chosen.get('source', 'Unknown')})"
    return chosen


def discover_topic(topic: str) -> dict:
    if not topic or not topic.strip():
        raise ValueError("Topic cannot be empty")
    print(f"[discovery] understanding topic: {topic}")
    queries = expand_topic(topic.strip())
    print("[discovery] generated search queries:")
    for query in queries:
        print(f"  - {query}")
    candidates = []
    errors = []
    for query in queries:
        try:
            candidates.extend(search_google_news(query))
        except requests.RequestException as exc:
            errors.append(f"{query}: {exc}")
            print(f"[discovery] search failed for '{query}': {exc}")
    if not candidates and errors:
        raise RuntimeError("All news searches failed. Check internet connectivity. " + "; ".join(errors))
    print(f"[discovery] collected {len(candidates)} candidate articles")
    return choose_best_source(topic.strip(), candidates)
