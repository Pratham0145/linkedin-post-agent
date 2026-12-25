"""Publish a specific newly generated draft exactly once."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv
from src import linkedin
from src.scout import mark_covered\nfrom src.dashboard_store import mark_published

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue"
PUBLISHED = ROOT / "data" / "published.json"
load_dotenv(ROOT / ".env")

def load_published() -> dict:
    if not PUBLISHED.exists():
        return {}
    try:
        return json.loads(PUBLISHED.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{PUBLISHED} is invalid JSON; refusing to publish.") from exc

def latest_unpublished(published: dict) -> Path | None:
    folders = sorted((p for p in QUEUE.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    for folder in folders:
        if folder.as_posix() not in published and (folder / "post.txt").is_file():
            return folder
    return None

def publish_folder(folder: Path) -> str:
    folder = folder.resolve()
    if not folder.is_dir() or not (folder / "post.txt").is_file():
        raise RuntimeError(f"Draft folder is missing post.txt: {folder}")
    try:
        folder.relative_to(QUEUE.resolve())
    except ValueError:
        raise RuntimeError("Refusing to publish a folder outside queue/.")
    published = load_published()
    key = folder.relative_to(ROOT).as_posix()
    if key in published:
        print(f"Already published; skipping: {key}")
        return published[key].get("post_urn", "")
    text = (folder / "post.txt").read_text(encoding="utf-8").strip()
    if not text or re.search(r"\[\s*(?:MY\s+TAKE|INSERT|YOUR\s+TAKE|TODO|TBD|PLACEHOLDER)\b", text, re.I):
        raise RuntimeError(f"{key}: empty post or unfinished placeholder; refusing to publish.")
    image = folder / "card.png"
    if not image.is_file():
        raise RuntimeError(f"{key}: card.png is missing; refusing to publish without the image.")
    meta_path = folder / "meta.json"
    if not meta_path.is_file():
        raise RuntimeError(f"{key}: meta.json is missing; refusing to publish without a quality record.")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    quality = meta.get("quality_review")
    if not isinstance(quality, dict) or quality.get("approved") is not True:
        raise RuntimeError(f"{key}: missing or failed quality review; refusing to publish.")
    try:
        quality_score = int(quality.get("score", 0))
    except (TypeError, ValueError):
        quality_score = 0
    if quality_score < int(quality.get("minimum_score", 80)):
        raise RuntimeError(f"{key}: quality score {quality_score} is below the required threshold.")
    print(f"[quality] publish gate passed: {quality_score}/100")
    # Do not retry create_post: LinkedIn may have accepted the request even if the
    # client lost the response, and retrying could create a duplicate.
    image_urn = linkedin.upload_image(str(image))
    post_urn = linkedin.create_post(text, image_urn, meta.get("alt_text", ""))
    print(f"[publish] LinkedIn accepted post: {post_urn}")
    published[key] = {"post_urn": post_urn, "title": meta.get("title", folder.name)}
    PUBLISHED.parent.mkdir(parents=True, exist_ok=True)
    tmp = PUBLISHED.with_suffix(".tmp")
    tmp.write_text(json.dumps(published, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PUBLISHED)
    mark_covered(meta.get("title", folder.name), meta.get("source_url", ""))\n    mark_published(folder, post_urn)
    return post_urn

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", help="Exact queue folder to publish")
    parser.add_argument("--latest", action="store_true", help="Publish latest unpublished queue folder")
    args = parser.parse_args()
    if args.folder:
        folder = Path(args.folder)
        if not folder.is_absolute():
            folder = ROOT / folder
    else:
        folder = latest_unpublished(load_published())
    if not folder:
        print("Nothing to publish.")
        return
    publish_folder(folder)

if __name__ == "__main__":
    main()
