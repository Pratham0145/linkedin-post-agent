import re
from datetime import date


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50]


def draft_name(title: str) -> str:
    return f"{date.today()}-{slugify(title)}"


def norm(text: str) -> str:
    """Normalise text so a quote can be matched against its source."""
    text = (
        text.replace("’", "'").replace("‘", "'")
        .replace("“", '"').replace("”", '"')
        .replace("–", "-").replace("—", "-")
    )
    return re.sub(r"\s+", " ", text).strip().lower()


def numbers_in(text: str) -> set[str]:
    return {n.strip(".,") for n in re.findall(r"\d[\d.,]*", text)}
