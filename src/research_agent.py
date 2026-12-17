"""Reliable LangGraph research workflow for topic-led LinkedIn drafts.

This graph deliberately does not call an LLM to choose tools. It uses Tavily
as the web-search tool, then reads candidate pages one by one. This avoids
provider-specific tool-call/JSON-mode errors during research planning.
"""
from __future__ import annotations

import os
from typing import Any, TypedDict
from urllib.parse import urlparse

import requests
import trafilatura
from langgraph.graph import StateGraph, START, END

TAVILY_URL = "https://api.tavily.com/search"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; LinkedInResearchAgent/1.0)"}
MAX_SOURCES = max(1, int(os.getenv("RESEARCH_MAX_SOURCES", "4")))
MAX_READ_ATTEMPTS = max(MAX_SOURCES, int(os.getenv("RESEARCH_MAX_READ_ATTEMPTS", "8")))


class ResearchState(TypedDict, total=False):
    topic: str
    candidates: list[dict[str, Any]]
    next_index: int
    read_attempts: int
    sources: list[dict[str, Any]]
    errors: list[str]
    current_result: str
    research_text: str


def _allowed_domains() -> list[str]:
    raw = os.getenv("RESEARCH_ALLOWED_DOMAINS", "").strip()
    return [part.strip().lower() for part in raw.split(",") if part.strip()]


def search_web(query: str) -> list[dict[str, str]]:
    """Search the public web using Tavily."""
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is missing. Add it to your .env file.")

    payload: dict[str, Any] = {
        "api_key": api_key,
        "query": query,
        "topic": "general",
        "search_depth": "advanced",
        "max_results": 10,
        "include_answer": False,
        "include_raw_content": False,
    }
    domains = _allowed_domains()
    if domains:
        payload["include_domains"] = domains

    response = requests.post(TAVILY_URL, json=payload, timeout=40)
    response.raise_for_status()
    data = response.json()

    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in data.get("results", []):
        url = (item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        if not url or not title or url in seen:
            continue
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        seen.add(url)
        results.append({
            "title": title,
            "url": url,
            "snippet": (item.get("content") or "")[:1600],
            "source": parsed.netloc,
            "published_at": item.get("published_date") or "",
        })
    return results


def read_webpage(url: str) -> dict[str, str]:
    """Fetch a search result URL and extract its actual readable page text."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Only valid http/https URLs can be read.")

    response = requests.get(url, headers=HEADERS, timeout=35, allow_redirects=True)
    response.raise_for_status()
    final_url = response.url
    html = response.text
    page_text = trafilatura.extract(
        html, include_comments=False, include_tables=True, include_links=False
    ) or ""
    if len(page_text.strip()) < 350:
        raise RuntimeError(
            f"Not enough readable article text ({len(page_text)} chars) from {final_url}"
        )

    metadata = trafilatura.metadata.extract_metadata(html)
    final_host = urlparse(final_url).netloc
    return {
        "title": (metadata.title if metadata and metadata.title else "") or final_url,
        "url": final_url,
        "text": page_text[:14000],
        "published_at": (metadata.date if metadata and metadata.date else "") or "",
        "source": (metadata.sitename if metadata and metadata.sitename else "") or final_host,
    }


def _search_node(state: ResearchState) -> dict[str, Any]:
    topic = state["topic"]
    print(f"[research-agent] searching the web for: {topic}")
    results = search_web(topic)
    print(f"[research-agent] search returned {len(results)} candidate pages")
    return {
        "candidates": results,
        "next_index": 0,
        "read_attempts": 0,
        "sources": [],
        "errors": [],
    }


def _read_next_node(state: ResearchState) -> dict[str, Any]:
    candidates = state.get("candidates", [])
    index = state.get("next_index", 0)
    attempts = state.get("read_attempts", 0) + 1
    sources = list(state.get("sources", []))
    errors = list(state.get("errors", []))

    if index >= len(candidates):
        return {"next_index": index, "read_attempts": attempts, "current_result": "No more search results."}

    candidate = candidates[index]
    print(f"[research-agent] reading ({attempts}/{MAX_READ_ATTEMPTS}): {candidate['title']}")
    try:
        page = read_webpage(candidate["url"])
        if not any(s.get("url") == page["url"] for s in sources):
            sources.append(page)
        message = f"Read successfully: {page['title']} ({len(page['text'])} characters)."
    except Exception as exc:
        message = f"Could not read {candidate.get('url')}: {type(exc).__name__}: {exc}"
        errors.append(message[:700])
        print(f"[research-agent] skipped source: {exc}")

    return {
        "next_index": index + 1,
        "read_attempts": attempts,
        "sources": sources[:MAX_SOURCES],
        "errors": errors[-10:],
        "current_result": message,
    }


def _continue_or_finish(state: ResearchState) -> str:
    if len(state.get("sources", [])) >= MAX_SOURCES:
        return "finish"
    if state.get("read_attempts", 0) >= MAX_READ_ATTEMPTS:
        return "finish"
    if state.get("next_index", 0) >= len(state.get("candidates", [])):
        return "finish"
    return "read_next"


def _finish_node(state: ResearchState) -> dict[str, Any]:
    sources = state.get("sources", [])
    if not sources:
        details = "; ".join(state.get("errors", [])[-3:])
        raise RuntimeError(
            "Research could not extract readable source pages. "
            "Check Tavily access, network access, or try a broader topic. " + details
        )

    blocks = []
    for index, source in enumerate(sources, 1):
        blocks.append(
            f"SOURCE {index}: {source['title']}\n"
            f"URL: {source['url']}\n"
            f"PUBLISHED: {source.get('published_at', '')}\n"
            f"CONTENT:\n{source['text']}"
        )
    return {"research_text": "\n\n".join(blocks)}


def build_research_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("search", _search_node)
    graph.add_node("read_next", _read_next_node)
    graph.add_node("finish", _finish_node)
    graph.add_edge(START, "search")
    graph.add_edge("search", "read_next")
    graph.add_conditional_edges(
        "read_next",
        _continue_or_finish,
        {"read_next": "read_next", "finish": "finish"},
    )
    graph.add_edge("finish", END)
    return graph.compile()


def research_topic(topic: str) -> dict[str, Any]:
    """Run the graph and return the source structure expected by the writer."""
    if not topic or not topic.strip():
        raise ValueError("Topic cannot be empty")

    print(f"[research-agent] starting LangGraph research for: {topic}")
    result = build_research_graph().invoke({"topic": topic.strip()})
    sources = result["sources"]
    print(f"[research-agent] extracted {len(sources)} source pages")
    for source in sources:
        print(f"  - {source['title']} | {source['url']}")

    return {
        "title": sources[0]["title"],
        "url": sources[0]["url"],
        "text": result["research_text"],
        "sources": [
            {
                "title": source["title"],
                "url": source["url"],
                "source": source.get("source"),
                "published_at": source.get("published_at"),
            }
            for source in sources
        ],
        "discovery_source": "LangGraph Tavily research workflow",
    }
