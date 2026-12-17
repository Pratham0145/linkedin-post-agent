"""Thin wrapper around LinkedIn's official Posts / Images / Comments APIs (member posting)."""
import os
import re
import urllib.parse

import requests

API = "https://api.linkedin.com"
RESERVED = set("\\|{}@[]()<>*_~")  # LinkedIn "little text" reserved characters


def _headers(json_body: bool = True) -> dict:
    h = {
        "Authorization": f"Bearer {os.environ['LINKEDIN_ACCESS_TOKEN']}",
        "Linkedin-Version": os.getenv("LINKEDIN_VERSION", "202609"),
        "X-Restli-Protocol-Version": "2.0.0",
    }
    if json_body:
        h["Content-Type"] = "application/json"
    return h


def author() -> str:
    return f"urn:li:person:{os.environ['LINKEDIN_PERSON_ID']}"


def format_commentary(text: str) -> str:
    """Escape reserved characters and turn #tags into LinkedIn hashtag markup.

    If your first test post shows odd characters, set LINKEDIN_PLAIN_HASHTAGS=1.
    """
    plain = os.getenv("LINKEDIN_PLAIN_HASHTAGS") == "1"
    out = []
    for part in re.split(r"(#\w+)", text):
        if re.fullmatch(r"#\w+", part):
            out.append(part if plain else "{hashtag|\\#|" + part[1:] + "}")
        else:
            out.append("".join("\\" + ch if ch in RESERVED else ch for ch in part))
    return "".join(out)


def upload_image(path: str) -> str:
    r = requests.post(
        f"{API}/rest/images?action=initializeUpload",
        headers=_headers(),
        json={"initializeUploadRequest": {"owner": author()}},
        timeout=30,
    )
    r.raise_for_status()
    value = r.json()["value"]
    with open(path, "rb") as f:
        up = requests.put(
            value["uploadUrl"],
            data=f,
            headers={"Authorization": f"Bearer {os.environ['LINKEDIN_ACCESS_TOKEN']}"},
            timeout=120,
        )
    up.raise_for_status()
    return value["image"]


def create_post(text: str, image_urn: str | None = None, alt_text: str = "") -> str:
    body = {
        "author": author(),
        "commentary": format_commentary(text),
        "visibility": os.getenv("LINKEDIN_VISIBILITY", "CONNECTIONS"),
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    if image_urn:
        body["content"] = {"media": {"id": image_urn, "altText": alt_text}}
    # NEVER retry this call: a second POST would create a duplicate post.
    r = requests.post(f"{API}/rest/posts", headers=_headers(), json=body, timeout=30)
    r.raise_for_status()
    return r.headers["x-restli-id"]



def add_comment(post_urn: str, text: str) -> None:
    """Add source URL as the first LinkedIn comment."""
    url = (
        f"{API}/rest/socialActions/"
        f"{urllib.parse.quote(post_urn, safe='')}/comments"
    )

    response = requests.post(
        url,
        headers=_headers(),
        json={
            "actor": author(),
            "object": post_urn,
            "message": {"text": text},
        },
        timeout=30,
    )

    if not response.ok:
        raise RuntimeError(
            f"LinkedIn comment failed: "
            f"HTTP {response.status_code}: {response.text}"
        )


