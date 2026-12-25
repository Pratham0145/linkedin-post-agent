"""Local Streamlit dashboard for drafts, publication history and manual metrics."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / "queue"
PUBLISHED = ROOT / "data" / "published.json"
ENGAGEMENT = ROOT / "data" / "engagement.csv"


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except (OSError, json.JSONDecodeError):
        return default


def load_engagement():
    if not ENGAGEMENT.exists():
        return []
    with ENGAGEMENT.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


st.set_page_config(page_title="LinkedIn Autopilot", page_icon="📝", layout="wide")
st.title("LinkedIn Autopilot")
st.caption("Local view of generated drafts, quality decisions and published posts.")

published = read_json(PUBLISHED, {})
folders = sorted(
    (p for p in QUEUE.iterdir() if p.is_dir()),
    key=lambda p: p.stat().st_mtime,
    reverse=True,
) if QUEUE.exists() else []
records = []
for folder in folders:
    meta = read_json(folder / "meta.json", {})
    quality = meta.get("quality_review", {})
    records.append({
        "folder": folder,
        "title": meta.get("title", folder.name),
        "published": folder.relative_to(ROOT).as_posix() in published,
        "urn": published.get(folder.relative_to(ROOT).as_posix(), {}).get("post_urn", ""),
        "score": quality.get("score", "Not reviewed"),
        "approved": quality.get("approved", False),
        "meta": meta,
    })

c1, c2, c3 = st.columns(3)
c1.metric("Drafts", len(records))
c2.metric("Published", sum(1 for item in records if item["published"]))
c3.metric("Quality approved", sum(1 for item in records if item["approved"]))

st.subheader("Recent content")
if not records:
    st.info("No local queue drafts found. Run python -m src.pipeline first.")
for item in records:
    with st.expander(f"{item['title']} · {'Published' if item['published'] else 'Draft'}"):
        left, right = st.columns([3, 2])
        with left:
            post_path = item["folder"] / "post.txt"
            post = post_path.read_text(encoding="utf-8") if post_path.exists() else ""
            st.text_area("Post text", post, height=260, key=f"post-{item['folder'].name}")
            st.caption(f"Quality: {item['score']}/100 · Approved: {item['approved']}")
            st.caption(f"Source: {item['meta'].get('source_url', 'Not recorded')}")
            if item["urn"]:
                st.code(item["urn"])
            if post:
                st.download_button(
                    "Download post.txt", post, file_name=f"{item['folder'].name}.txt",
                    key=f"download-{item['folder'].name}",
                )
        with right:
            image_path = item["folder"] / "card.png"
            if image_path.exists():
                st.image(str(image_path), caption="LinkedIn image", use_container_width=True)
            quality = item["meta"].get("quality_review", {})
            if quality:
                st.json(quality)

st.subheader("Engagement tracking")
st.caption(
    "LinkedIn engagement API access is not configured in this repository. "
    "Enter metrics manually from LinkedIn analytics; this dashboard does not fabricate or scrape them."
)
with st.form("engagement_entry"):
    titles = [item["title"] for item in records if item["published"]]
    selected = st.selectbox("Published post", titles) if titles else None
    a, b, c, d = st.columns(4)
    impressions = a.number_input("Impressions", min_value=0, step=1)
    reactions = b.number_input("Reactions", min_value=0, step=1)
    comments = c.number_input("Comments", min_value=0, step=1)
    reposts = d.number_input("Reposts", min_value=0, step=1)
    submitted = st.form_submit_button("Save metrics", disabled=not bool(titles))
    if submitted and selected:
        rows = load_engagement()
        rows.append({
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "title": selected,
            "impressions": int(impressions),
            "reactions": int(reactions),
            "comments": int(comments),
            "reposts": int(reposts),
        })
        ENGAGEMENT.parent.mkdir(parents=True, exist_ok=True)
        with ENGAGEMENT.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        st.success("Metrics saved to data/engagement.csv")

metrics = load_engagement()
if metrics:
    st.dataframe(metrics, use_container_width=True, hide_index=True)
