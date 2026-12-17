"""Fetch and extract the actual source page, including publication metadata when available."""
import requests


def fetch_source_details(url: str, max_chars: int = 16000) -> dict:
    import trafilatura
    from trafilatura.metadata import extract_metadata

    response = requests.get(
        url,
        timeout=30,
        headers={"User-Agent": "Mozilla/5.0 (compatible; linkedin-post-agent/1.0)"},
    )
    response.raise_for_status()
    html = response.text
    extracted = trafilatura.extract(
        html, include_comments=False, include_tables=True, include_links=False
    ) or ""
    if len(extracted) < 500:
        raise RuntimeError(
            f"Could not extract enough text from {url} (got {len(extracted)} chars). "
            "The page may require JavaScript or block automated access."
        )
    metadata = extract_metadata(html)
    return {
        "text": extracted[:max_chars],
        "title": metadata.title if metadata else None,
        "author": metadata.author if metadata else None,
        "published": metadata.date if metadata else None,
        "sitename": metadata.sitename if metadata else None,
    }


def fetch_source(url: str, max_chars: int = 12000) -> str:
    """Backward-compatible text-only function used by existing callers."""
    return fetch_source_details(url, max_chars=max_chars)["text"]
