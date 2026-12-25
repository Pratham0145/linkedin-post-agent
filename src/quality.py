"""Independent pre-publication quality gate for generated LinkedIn drafts."""
from __future__ import annotations

import json
import re
from typing import Any

from src.llm import ask_json

MIN_CHARS = 650
MAX_CHARS = 1800
MIN_SCORE = 80
PLACEHOLDER_RE = re.compile(
    r"\[\s*(?:MY\s+TAKE|INSERT|YOUR\s+TAKE|TODO|TBD|PLACEHOLDER)\b|\b(?:TODO|TBD):",
    re.IGNORECASE,
)


def _static_checks(post: str, source_url: str, source_text: str) -> list[str]:
    issues: list[str] = []
    compact = post.strip()
    if not compact:
        issues.append("Post is empty.")
    if not MIN_CHARS <= len(compact) <= MAX_CHARS:
        issues.append(f"Post length must be between {MIN_CHARS} and {MAX_CHARS} characters; got {len(compact)}.")
    if PLACEHOLDER_RE.search(compact):
        issues.append("Post contains an unfinished placeholder.")
    if not re.search(r"https?://", source_url or ""):
        issues.append("A valid source URL is missing.")
    if len(source_text.strip()) < 500:
        issues.append("Research source text is too short for a reliable factual review.")
    if len(compact.split()) < 90:
        issues.append("Post is too short to provide a useful explanation.")
    if len(re.findall(r"(?m)^\s*(?:[-•→]|\d+[.)])\s+", compact)) > 8:
        issues.append("Post is overly list-heavy; rewrite as readable paragraphs.")
    return issues


def review_post(post: str, title: str, source_url: str, source_text: str) -> dict[str, Any]:
    """Run deterministic checks and an independent source-grounded LLM review."""
    static_issues = _static_checks(post, source_url, source_text)
    prompt = f"""Review this proposed LinkedIn post against the supplied source material.
Do not rewrite the post. Treat the source text as the only factual authority.
Flag claims, numbers, dates, quotes, product capabilities or causal statements not supported by the source.
Also assess clarity, usefulness, originality, professional tone and whether the post adds practical insight.
Be strict: a polished but unsupported claim must fail.

TITLE: {title}
SOURCE URL: {source_url}
SOURCE MATERIAL (truncated):
{source_text[:10000]}

LINKEDIN POST:
{post[:5000]}

Return exactly one JSON object:
{{
  "score": 0,
  "approved": false,
  "factual_issues": ["specific unsupported claim, or empty"],
  "quality_issues": ["specific writing issue, or empty"],
  "summary": "one concise sentence"
}}
Score from 0 to 100. Approve only if factual accuracy is strong and the post is useful, clear and professional. Do not infer that a claim is supported merely because it sounds plausible."""
    result = ask_json(
        prompt,
        system=(
            "You are a strict independent editorial and fact-checking reviewer for professional LinkedIn content. "
            "Use only supplied source material. Never invent supporting evidence. Return valid JSON only."
        ),
        retries=1,
    )
    try:
        score = max(0, min(100, int(result.get("score", 0))))
    except (TypeError, ValueError):
        score = 0
    factual = result.get("factual_issues", [])
    quality = result.get("quality_issues", [])
    factual = [str(x)[:300] for x in factual if str(x).strip()] if isinstance(factual, list) else ["Reviewer returned invalid factual_issues."]
    quality = [str(x)[:300] for x in quality if str(x).strip()] if isinstance(quality, list) else ["Reviewer returned invalid quality_issues."]
    model_approved = result.get("approved") is True
    approved = not static_issues and model_approved and score >= MIN_SCORE and not factual
    review = {
        "approved": approved,
        "score": score,
        "minimum_score": MIN_SCORE,
        "static_issues": static_issues,
        "factual_issues": factual,
        "quality_issues": quality,
        "summary": str(result.get("summary", ""))[:500],
    }
    print(f"[quality] score={score}/100 approved={approved}")
    if not approved:
        for issue in static_issues + factual + quality:
            print(f"[quality] issue: {issue}")
        if not static_issues and not factual and not quality:
            print("[quality] reviewer did not approve the draft.")
    return review
