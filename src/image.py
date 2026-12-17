"""Render the post image from an HTML template. The LLM only fills text; it never draws pixels."""
import html
import os
from pathlib import Path
from string import Template
from urllib.parse import urlparse

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "explainer.html"


def build_html(img: dict, source_url: str) -> str:
    e = lambda s: html.escape(str(s))  # noqa: E731
    pts, facts = img["points"], img["facts"]
    values = {
        "layout": e(img.get("layout", "editorial")),
        "palette": e(img.get("palette", "teal")),
        "visual_metaphor": e(img.get("visual_metaphor", "")),
        "tag": e(img.get("tag", "EXPLAINED IN 30 SECONDS")),
        "headline": e(img["headline"]),
        "subtitle": e(img["subtitle"]),
        "fact1": e(facts[0]),
        "fact2": e(facts[1]),
        "author_line": "<strong>" + e(os.getenv("AUTHOR_NAME", "Your Name")) + "</strong>"
        + (" · " + e(os.getenv("AUTHOR_TITLE")) if os.getenv("AUTHOR_TITLE") else ""),
        "source": e(urlparse(source_url).netloc.removeprefix("www.")),
    }
    for i, p in enumerate(pts, start=1):
        values[f"p{i}_title"] = e(p["title"])
        values[f"p{i}_body"] = e(p["body"])
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(values)



def render_png(img: dict, source_url: str, out_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    html_text = build_html(img, source_url)
    tmp = out_path.with_suffix(".html")
    tmp.write_text(html_text, encoding="utf-8")

    compact_css = """
        .wrap { padding: 54px 72px 42px !important; }
        h1 { font-size: 76px !important; margin-top: 26px !important; }
        .sub { font-size: 29px !important; margin-top: 14px !important; }
        .points { margin-top: 32px !important; gap: 18px !important; }
        .point { padding: 27px 30px !important; gap: 24px !important; }
        .num { width: 82px !important; height: 82px !important; }
        .point h2 { font-size: 39px !important; }
        .point p { font-size: 28px !important; }
        .facts { margin-top: 28px !important; gap: 20px !important; }
        .fact { font-size: 25px !important; }
        .foot { padding-top: 16px !important; font-size: 21px !important; }
    """

    with sync_playwright() as p:
        browser = p.chromium.launch()

        try:
            page = browser.new_page(
                viewport={"width": 1080, "height": 1350},
                device_scale_factor=2
            )

            page.goto(f"file://{tmp.resolve()}")
            page.wait_for_timeout(300)

            height = page.evaluate(
                "document.querySelector('.wrap').scrollHeight"
            )

            if height > 1350:
                print(
                    f"[image] Content overflow: {height}px. "
                    "Applying compact layout..."
                )

                page.add_style_tag(content=compact_css)
                page.wait_for_timeout(200)

                height = page.evaluate(
                    "document.querySelector('.wrap').scrollHeight"
                )

            if height > 1350:
                raise RuntimeError(
                    f"Image still overflows after compact layout "
                    f"({height}px > 1350px). Shorten the image content."
                )

            page.screenshot(path=str(out_path))
            print("[image] Rendered 1080x1350 card successfully")

        finally:
            browser.close()
            tmp.unlink(missing_ok=True)

