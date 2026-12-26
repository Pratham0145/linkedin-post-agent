# Simple LinkedIn writer with a targeted placeholder-repair pass.
# Groq writes the post and visual brief in one JSON response. A second call is
# made only if the first response contains an unfinished placeholder.
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from src.llm import ask_json

STORY_BANK = Path("data/story_bank.md")

SYSTEM = (
    "You are a clear, practical LinkedIn technology writer and visual editor. "
    "Write naturally, accurately, and conversationally. "
    "Use only information supported by the supplied source. "
    "Do not invent personal experience, metrics, product capabilities, or quotations. "
    "Return one valid JSON object only. Never leave placeholders or instructions for the author."
)

SCHEMA = '''{
  "post": "A complete, ready-to-review LinkedIn post. Use a strong opening, short readable paragraphs, explain what happened and why it matters, add a practical takeaway, finish naturally, and include a few relevant hashtags.",
  "image": {
    "tag": "short uppercase label",
    "headline": "clear short headline",
    "subtitle": "supporting line",
    "visual_metaphor": "specific visual idea for the artwork",
    "palette": "teal, violet, blue, amber, or midnight",
    "points": [
      {"title": "short takeaway 1", "body": "one concise explanation"},
      {"title": "short takeaway 2", "body": "one concise explanation"},
      {"title": "short takeaway 3", "body": "one concise explanation"}
    ],
    "facts": ["short source-supported fact 1", "short source-supported fact 2"]
  }
}'''


def _sentences(source: str) -> list[str]:
    compact = re.sub(r"\s+", " ", source or "").strip()
    return [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", compact)
        if item.strip()
    ]


def _source_excerpts(source: str, count: int = 5) -> list[str]:
    candidates = [s for s in _sentences(source) if 20 <= len(s) <= 200]
    candidates.sort(key=lambda s: (bool(re.search(r"\d", s)), min(len(s), 160)), reverse=True)
    result: list[str] = []
    for sentence in candidates:
        if sentence not in result:
            result.append(sentence)
        if len(result) >= count:
            break
    compact = re.sub(r"\s+", " ", source or "").strip()
    start = 0
    while len(result) < count and start < len(compact):
        piece = compact[start:start + 150].strip()
        if len(piece) >= 20 and piece not in result:
            result.append(piece)
        start += 150
    return result


def _short_fact(excerpt: str, limit: int = 90) -> str:
    value = re.sub(r"\s+", " ", excerpt).strip()
    if len(value) <= limit:
        return value
    shortened = value[:limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return shortened if len(shortened) >= 18 else value[:limit].rstrip()


def _clean_text(value: Any, fallback: str, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        text = fallback
    if limit is not None:
        text = text[:limit].rstrip()
    return text


def _normalize_image(raw: Any, title: str, source: str) -> dict[str, Any]:
    image = raw if isinstance(raw, dict) else {}
    palette = str(image.get("palette", "teal")).strip().lower()
    if palette not in {"teal", "violet", "blue", "amber", "midnight"}:
        palette = "teal"
    fallback_points = [
        {"title": "What changed", "body": "A new approach changes how this task can be done."},
        {"title": "Why it matters", "body": "The change could influence practical workflows."},
        {"title": "What to watch", "body": "Real-world impact depends on reliability and adoption."},
    ]
    supplied = image.get("points") if isinstance(image.get("points"), list) else []
    points: list[dict[str, str]] = []
    for index in range(3):
        item = supplied[index] if index < len(supplied) and isinstance(supplied[index], dict) else {}
        fallback = fallback_points[index]
        points.append({
            "title": _clean_text(item.get("title"), fallback["title"], 28),
            "body": _clean_text(item.get("body"), fallback["body"], 80),
        })
    excerpts = _source_excerpts(source, 5)
    supplied_facts = image.get("facts") if isinstance(image.get("facts"), list) else []
    facts: list[str] = []
    for fact in supplied_facts:
        value = _clean_text(fact, "", 90)
        if value and value not in facts:
            facts.append(value)
        if len(facts) == 2:
            break
    for excerpt in excerpts:
        fact = _short_fact(excerpt)
        if fact and fact not in facts:
            facts.append(fact)
        if len(facts) == 2:
            break
    while len(facts) < 2:
        facts.append(_clean_text(title, "Source overview", 90))
    return {
        "tag": _clean_text(image.get("tag"), "TECH EXPLAINED", 24).upper(),
        "headline": _clean_text(image.get("headline"), title or "Technology explained", 48),
        "subtitle": _clean_text(image.get("subtitle"), "What changed and why it matters", 70),
        "visual_metaphor": _clean_text(image.get("visual_metaphor"), "A connected system transforming information into useful outcomes", 70),
        "palette": palette,
        "points": points,
        "facts": facts[:2],
    }


def _has_placeholder(post: str) -> bool:
    return bool(re.search(
        r"\[\s*(?:MY\s+TAKE|INSERT|YOUR\s+TAKE|TODO|TBD|PLACEHOLDER)\b|\b(?:TODO|TBD):",
        post,
        re.IGNORECASE,
    ))


def _repair_post(title: str, url: str, source: str, post: str, story: str) -> str:
    repair_prompt = f'''The LinkedIn post below contains an unfinished placeholder. Rewrite ONLY the post text into a complete, ready-to-review LinkedIn post.

ARTICLE TITLE: {title}
ARTICLE URL: {url}
SOURCE TEXT:
{source[:8000]}

OPTIONAL AUTHOR STORY BANK:
{story or "No personal story supplied. Do not invent personal experience."}

PREVIOUS POST:
{post}

Rules:
- Preserve useful accurate content and the original natural tone.
- Replace the placeholder with a complete practical implication supported by the source.
- You may write "My take:" followed by a complete sentence, but never output square-bracket placeholders.
- Do not invent personal experience, facts, metrics, features, dates, or quotations.
- Do not leave TODO, TBD, ellipses used as missing content, or instructions to the author.
- Return exactly one JSON object matching this schema:
{SCHEMA}
'''
    repaired = ask_json(repair_prompt, SYSTEM, retries=2)
    value = repaired.get("post", "") if isinstance(repaired, dict) else ""
    return str(value or "").strip()


def write_post(title: str, url: str, source: str, attempts: int = 1) -> dict:
    story = STORY_BANK.read_text(encoding="utf-8") if STORY_BANK.exists() else ""
    prompt = f'''Create a ready-to-review LinkedIn post and a matching visual brief from this article.

ARTICLE TITLE: {title}
ARTICLE URL: {url}

SOURCE TEXT:
{source[:8000]}

OPTIONAL AUTHOR STORY BANK:
{story or "No personal story supplied. Do not invent a personal story."}

WRITING GUIDANCE:
- Write a useful, engaging post for a technology/AI audience.
- Target 1,400-1,600 characters, including spaces and hashtags. HARD LIMIT: never exceed 1,650 characters. Count the final post before returning it; if it is too long, shorten it while preserving the hook, core explanation, practical takeaway, and hashtags. The downstream quality gate rejects posts above 1,800 characters, so leave a safe buffer.
- Start with a strong, specific hook.
- Use short paragraphs and clear language. A few arrow bullets are okay.
- Explain what happened, why it matters, and a practical implication.
- Include the practical implication as a complete sentence. You may introduce it with "My take:", but write the actual takeaway yourself.
- ABSOLUTELY NEVER output [MY TAKE], [MY TAKE: ...], [INSERT], [YOUR TAKE], TODO, TBD, ellipses as missing content, or any bracketed instruction/placeholder.
- Do not ask the reader or author to fill in any missing text.
- If no personal experience is supplied, write an objective takeaway based on the source; do not invent a first-person story.
- Preserve every source statistic exactly as written. If the source says 51%, write 51% (never round it to “half”, “about half”, or another approximation). Do not change units, qualifiers, comparisons, or timeframes.\n- Separate reported facts from interpretation. Do not predict adoption, call something a future standard, or make market-impact claims unless the source explicitly supports them.\n- Avoid speculative phrases such as “could become the new standard”, “will transform the industry”, or similar predictions unless directly attributed to the source.\n- Stay faithful to the source. Do not invent facts, quotes, statistics, dates, benchmarks, or first-person experiences.
- Avoid hype and generic promotional language.
- Finish with a natural question or takeaway and a few relevant hashtags.
- Do not force an exact hashtag count or rigid hashtag placement.
- The image brief should summarize the same story, with three useful takeaways.
- Keep image text concise because it will be placed on a graphic.
- If a detail is unavailable, provide a sensible concise description rather than leaving a field empty.

Return exactly one JSON object matching this schema:
{SCHEMA}
'''
    result = ask_json(prompt, SYSTEM, retries=2)
    post = result.get("post", "") if isinstance(result, dict) else ""
    post = str(post or "").strip()
    if not post:
        raise RuntimeError("The writer returned an empty post. No draft was saved.")

    if _has_placeholder(post):
        print("[write] unfinished placeholder detected; requesting one targeted repair")
        post = _repair_post(title, url, source, post, story)
        if not post or _has_placeholder(post):
            raise RuntimeError("The writer still returned an unfinished placeholder after repair. No draft was saved.")
        print("[write] placeholder repaired")

    image = _normalize_image(result.get("image"), title, source)
    excerpts = _source_excerpts(source, 5)
    claims = [{"claim": item, "quote": item} for item in excerpts]
    print(f"[write] generated post ({len(post)} characters)")
    print("[write] visual brief normalized")
    return {"post": post, "claims": claims, "image": image}
