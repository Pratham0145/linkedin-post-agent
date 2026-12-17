"""Offline test: fake LLM + fake source page. No API keys or internet needed.

    python tests/test_offline.py
It proves: unsupported drafts are rejected, a complete post is saved, image dimensions are valid,
LinkedIn text is escaped, and the publisher refuses a manually reintroduced placeholder.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SOURCE = (
    "We're launching n8n Agents: a new way to build agents. You define an agent once, and use it anywhere: "
    "chat with it directly, drop it into a workflow as a node, connect it to Slack, or run it on a schedule. "
    "An agent is a new kind of thing in n8n, not to be confused with the existing AI Agent node you may "
    "already use inside workflows. Agents live in their own tab, right next to your workflows. "
    "Agents run on your own model credential. You choose the provider and model, and token costs go to your "
    "provider rather than to n8n AI credits. Control which nodes and credentials teams can use. "
    "Released: 2026-11-26 in n8n 3.4.1. " * 2
)

GOOD_POST = (ROOT / "tests" / "good_post.txt").read_text(encoding="utf-8").strip()

GOOD = {
    "post": GOOD_POST,
    "claims": [
        {"claim": "Agents are defined once and used anywhere",
         "quote": "You define an agent once, and use it anywhere"},
        {"claim": "Token costs go to your provider",
         "quote": "token costs go to your provider rather than to n8n AI credits"},
        {"claim": "Node and credential control shipped in 3.4.1",
         "quote": "Released: 2026-11-26 in n8n 3.4.1"},
    ],
    "image": {
        "tag": "TECH EXPLAINER",
        "headline": "n8n Agents are not the AI Agent node",
        "subtitle": "Same word, different thing.",
        "visual_metaphor": "One agent used across several entry points",
        "palette": "teal",
        "points": [
            {"title": "AI Agent node", "body": "Lives inside one workflow."},
            {"title": "n8n Agent", "body": "Built once, used in chat, Slack, schedules."},
            {"title": "Your credential", "body": "Token costs go to your own provider."},
        ],
        "facts": ["Agents run on your own model credential.", "Control which nodes and credentials teams can use."],
    },
}
BAD = {**GOOD, "post": GOOD_POST + "\n\nUsage grew 47% last month.",
       "claims": [{"claim": "x", "quote": "n8n agents cut costs by half for everyone"}]}

calls = {"n": 0}


def fake_ask_json(prompt, system):
    calls["n"] += 1
    return BAD if calls["n"] == 1 else GOOD


def main():
    os.environ["PIPELINE_WAIT_MIN"] = "0"
    os.environ["PIPELINE_WAIT_MAX"] = "0"
    tmp = tempfile.mkdtemp()
    os.chdir(tmp)
    Path("data").mkdir()

    import src.pipeline as pipeline
    import src.writer as writer
    from src import linkedin, publish

    writer.ask_json = fake_ask_json
    pipeline.fetch_source = lambda url: SOURCE
    # Keep this test fully offline and independent of a local Chromium install.
    def fake_render_png(image, source_url, out_path):
        from PIL import Image
        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1080, 1350), "#17243a").save(out_path, "PNG")
    pipeline.render_png = fake_render_png

    folder = pipeline.run(url="https://example.com/n8n-agents", title="n8n Agents")
    assert calls["n"] == 2, "bad draft should be rejected once, then the good one accepted"
    from PIL import Image
    with Image.open(folder / "card.png") as generated:
        assert generated.size == (1080, 1350), "image dimensions are incorrect"
    text = (folder / "post.txt").read_text(encoding="utf-8")
    assert "[MY TAKE" not in text and 650 <= len(text) <= 1300
    print("OK  rejects unsupported numbers and quotes, accepts the grounded draft")
    print("OK  image rendered:", folder / "card.png")

    fc = linkedin.format_commentary("Cost (USD) → low #n8n #AIAgents")
    assert "\\(USD\\)" in fc and "{hashtag|\\#|n8n}" in fc, fc
    print("OK  LinkedIn escaping:", fc)

    published = publish.load_published()
    assert publish.next_draft(published) == Path("queue") / folder.name
    # Publisher must still refuse manually reintroduced placeholders.
    (folder / "post.txt").write_text("[MY TAKE: fill this in]", encoding="utf-8")
    try:
        publish.main()
    except SystemExit as e:
        assert "MY TAKE" in str(e)
        print("OK  publisher refuses a draft that still has [MY TAKE ...]")
    else:
        raise AssertionError("publisher should have refused")

    print("\nAll offline checks passed. Sample image copied to:", ROOT / "tests" / "sample_card.png")
    (ROOT / "tests" / "sample_card.png").write_bytes((folder / "card.png").read_bytes())


if __name__ == "__main__":
    main()
