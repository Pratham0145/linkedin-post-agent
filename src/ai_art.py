"""Topic-specific artwork via a user-owned Hugging Face ZeroGPU Space."""
import os
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from src.image_generator import generate_image
from src.pacing import wait_between_actions
from src.llm import ask_llm


def _font(size: int, bold: bool = False):
    candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold else
        [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def build_art_prompt(
    img: dict | None = None,
    source_title: str = "",
    post_text: str = "",
    source_text: str = "",
) -> str:
    """Ask the configured text LLM to turn ONLY the saved LinkedIn post into an image prompt."""
    post = (post_text or "").strip()
    if not post:
        raise ValueError("Cannot create an image prompt: post.txt content is empty.")

    prompt = (
        "You are an expert creative director and image-prompt engineer for high-quality LinkedIn posts.\n\n"
        "I am giving you the COMPLETE TEXT of my LinkedIn post. Read it carefully, understand its actual "
        "meaning, central subject, technology/product, what it does, how it works, the key action, and "
        "why it matters. Then create ONE excellent, detailed prompt for an AI image-generation model.\n\n"
        "IMPORTANT: Use ONLY the LinkedIn post below as your source of truth. Do not use the article title, "
        "visual brief, takeaways, source excerpts, or assumptions from elsewhere. Do not invent product "
        "features, interfaces, devices, metrics, logos, or capabilities. Resolve product-name ambiguity "
        "from the explanation in the post, not from literal wordplay.\n\n"
        "LINKEDIN POST CONTENT:\n"
        f"{post[:12000]}\n\n"
        "IMAGE PROMPT REQUIREMENTS:\n"
        "- Choose one strong visual concept that communicates the post's main idea instantly.\n"
        "- Describe the main subject, environment, specific visible action, and meaningful supporting objects.\n"
        "- For software/AI posts, show the actual interaction or workflow being described; make the relevant "
        "screen/interface/action visually important instead of defaulting to a generic person-at-laptop photo.\n"
        "- Choose a fitting camera angle, framing, depth, lighting, color palette, and premium visual style.\n"
        "- Be concrete and visually descriptive, like a professional art director briefing an image studio.\n"
        "- Make creative choices based on THIS post. Do not reuse a fixed scene or generic AI imagery.\n"
        "- One cohesive, full-bleed image; vertical 4:5 LinkedIn composition.\n"
        "- No text, letters, numbers, captions, logos, watermarks, infographic layouts, collages, grids, "
        "cards, panels, borders, or fake brand marks. The headline and author handle are added later in Python.\n\n"
        "Return ONLY the final production-ready image prompt, preferably 150-250 words. No explanation, "
        "no JSON, no headings, and do not repeat the LinkedIn post."
    )

    generated = ask_llm(
        prompt,
        system=(
            "You are a senior visual concept designer and expert text-to-image prompt engineer. "
            "Your task is to understand the supplied LinkedIn post and translate its meaning into a "
            "specific, visually compelling scene. Be faithful to the post. Return only the final image prompt."
        ),
        max_tokens=1400,
    ).strip()
    if len(generated) < 100:
        raise RuntimeError("The text model returned an incomplete image-generation prompt.")
    return generated


def _local_image_result(result) -> Path:
    """Normalize common Gradio image output shapes to a local file path."""
    if isinstance(result, (list, tuple)) and result:
        return _local_image_result(result[0])
    if isinstance(result, dict):
        for key in ("path", "name", "image"):
            if result.get(key):
                return _local_image_result(result[key])
    if isinstance(result, str):
        path = Path(result)
        if path.exists():
            return path
    raise RuntimeError(f"Unexpected image result from Hugging Face Space: {type(result).__name__}: {result!r}")


def generate_artwork(prompt: str, output_path: Path) -> Path:
    """Use the project's verified Gradio Space integration."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return Path(generate_image(prompt, str(output_path)))


def _wrap(draw, text, font, max_width):
    words, lines, line = str(text).split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _draw_wrapped(draw, xy, text, font, fill, max_width, line_gap=7, max_lines=None):
    x, y = xy
    lines = _wrap(draw, text, font, max_width)
    if max_lines:
        lines = lines[:max_lines]
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + line_gap
    return y


def compose_linkedin_poster(art_path: Path, img: dict, source_url: str, output_path: Path):
    """Keep the generated artwork full-bleed; add only a subtle topic label and handle."""
    base = ImageOps.fit(
        Image.open(art_path).convert("RGB"),
        (1080, 1350),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )
    canvas = base.convert("RGBA")
    width, height = canvas.size

    # Subtle edge shading only; no cards, banners, panels, or template elements.
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    for i in range(120):
        alpha = int(78 * (1 - i / 120))
        od.line((0, i, width, i), fill=(0, 0, 0, alpha))
        od.line((0, height - 1 - i, width, height - 1 - i), fill=(0, 0, 0, alpha))
    canvas = Image.alpha_composite(canvas, overlay)
    draw = ImageDraw.Draw(canvas, "RGBA")

    def clean(value):
        return str(value or "").replace("‑", "-").replace("–", "-").replace("—", "-").replace("□", "-")

    headline = clean(img.get("headline") or img.get("tag") or "")
    handle = clean(os.getenv("AUTHOR_HANDLE", "@prathamesh-m-patil"))

    if headline:
        font = _font(34, True)
        while draw.textbbox((0, 0), headline, font=font)[2] > 960 and font.size > 22:
            font = _font(font.size - 2, True)
        draw.text((58, 48), headline, font=font, fill=(255, 255, 255, 245),
                  stroke_width=1, stroke_fill=(0, 0, 0, 115))

    draw.text((58, height - 56), handle, font=_font(22, True),
              fill=(255, 255, 255, 235), stroke_width=1,
              stroke_fill=(0, 0, 0, 120))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    return output_path

def render_ai_image(
    img: dict,
    source_title: str,
    source_url: str,
    output_path: Path,
    post_text: str = "",
    source_text: str = "",
):
    """Generate artwork from the post's meaning, then compose the full-bleed image."""
    art_path = output_path.with_name("artwork.png")
    prompt = build_art_prompt(post_text=post_text)
    # Keep the exact prompt beside the draft for inspection and reproducibility.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.with_name("image_prompt.txt").write_text(prompt + "\n", encoding="utf-8")
    print("[image] generated image prompt from post.txt using the text model")
    generate_artwork(prompt, art_path)
    wait_between_actions("Hugging Face artwork generated")
    compose_linkedin_poster(art_path, img, source_url, output_path)
    wait_between_actions("LinkedIn image composition completed")
    return output_path
