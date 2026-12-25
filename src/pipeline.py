"""Generate one complete LinkedIn draft. Publishing is a separate explicit step."""
import argparse
import json
import os
from pathlib import Path
from src.ai_art import render_ai_image
from src.image import render_png
from src.pacing import wait_between_actions
from src.research import fetch_source
from src.research_agent import research_topic
from src.scout import pick_topic
from src.utils import draft_name
from src.writer import write_post
from src.quality import review_post\nfrom src.dashboard_store import save_draft

QUEUE = Path("queue")

def run(url: str | None = None, title: str | None = None) -> Path:
    if url:
        topic = {"title": title or url, "url": url, "discovery_source": "manual"}
        source = fetch_source(url)
        source_meta = []
    else:
        topic = pick_topic()
        research = research_topic(topic["title"])
        # Research agent verifies and extracts readable pages from the selected story.
        source = research["text"]
        if research.get("sources"):
            topic["url"] = research["sources"][0]["url"]
            topic["title"] = research["sources"][0]["title"] or topic["title"]
        source_meta = research.get("sources", [])
        topic["research_source"] = research.get("discovery_source")
    print(f"[scout] {topic['title']}\n        {topic['url']}")
    wait_between_actions("topic selected and researched")

    result = write_post(topic["title"], topic["url"], source)
    post = result["post"].strip()
    placeholders = ["[MY TAKE", "[INSERT", "[YOUR ", "TODO:", "TBD"]
    found = [item for item in placeholders if item in post.upper()]
    if found:
        raise RuntimeError(f"Refusing to continue: unfinished placeholders found: {found}")

    quality = review_post(post, topic["title"], topic["url"], source)
    if not quality["approved"]:
        raise RuntimeError(
            f"Quality gate rejected this draft (score {quality['score']}/100). "
            "See [quality] diagnostics above; refusing to generate/publish it."
        )

    folder = QUEUE / draft_name(topic["title"])
    folder.mkdir(parents=True, exist_ok=True)
    post_file = folder / "post.txt"
    post_file.write_text(post + "\n", encoding="utf-8")
    saved_post = post_file.read_text(encoding="utf-8").strip()
    print(f"[write] post created and validated ({len(post)} characters)")
    wait_between_actions("LinkedIn post completed")

    provider = os.getenv("IMAGE_PROVIDER", "huggingface_space").strip().lower()
    if provider == "huggingface_space":
        try:
            render_ai_image(result["image"], topic["title"], topic["url"],
                            folder / "card.png", post_text=saved_post, source_text=source)
            print("[image] generated artwork from the complete LinkedIn post")
        except Exception as exc:
            if os.getenv("IMAGE_FALLBACK", "error").strip().lower() != "template":
                raise RuntimeError(f"AI image generation failed; no template fallback enabled: {exc}") from exc
            print(f"[image] HF failed ({exc}); explicit template fallback enabled")
            render_png(result["image"], topic["url"], folder / "card.png")
    elif provider == "template":
        render_png(result["image"], topic["url"], folder / "card.png")
    else:
        raise ValueError(f"Unknown IMAGE_PROVIDER={provider!r}; use huggingface_space or template")

    meta = {
        "title": topic["title"], "source_url": topic["url"],
        "source_published": topic.get("source_published"),
        "discovered_at": topic.get("published_at"),
        "discovery_source": topic.get("discovery_source", "manual"),
        "research_source": topic.get("research_source"),
        "sources": source_meta,
        "alt_text": result["image"].get("headline", topic["title"]),
        "quality_review": quality,
        "first_comment": None,
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "claims.json").write_text(json.dumps(result["claims"], indent=2, ensure_ascii=False), encoding="utf-8")\n    save_draft(folder, meta, saved_post)
    (folder / "visual.json").write_text(json.dumps(result["image"], indent=2, ensure_ascii=False), encoding="utf-8")
    wait_between_actions("draft files saved")
    print(f"[save] {folder}")
    return folder

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Write about a specific page instead of discovering a trending story")
    parser.add_argument("--title", help="Optional title to use with --url")
    args = parser.parse_args()
    print(f"\nDone: {run(args.url, args.title)}")
