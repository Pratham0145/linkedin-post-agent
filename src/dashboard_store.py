"""Optional Supabase persistence for the hosted LinkedIn dashboard.

The automation remains operational when Supabase credentials are absent.
Never place service-role credentials in source control.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

TIMEOUT = 25


def _config() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    return (url, key) if url and key else None


def _headers(key: str, prefer: str = "return=representation") -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": prefer,
    }


def enabled() -> bool:
    return _config() is not None


def _request(method: str, table: str, *, params=None, payload=None):
    config = _config()
    if not config:
        print("[supabase] not configured; skipping dashboard sync")
        return None
    url, key = config
    # New sb_secret_* keys are not JWTs; send only the apikey header.
    # Legacy service_role keys are JWTs and use the Bearer header too.
    headers = _headers(key, "resolution=merge-duplicates,return=representation" if method.upper() == "POST" and table == "linkedin_posts" else "return=representation")
    if not key.startswith("eyJ"):
        headers.pop("Authorization", None)
    response = requests.request(
        method,
        f"{url}/rest/v1/{table}",
        headers=headers,
        params=params,
        json=payload,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    if response.text:
        return response.json()
    return None


def upload_image(path: Path, slug: str) -> str | None:
    config = _config()
    if not config or not path.is_file():
        return None
    url, key = config
    object_path = f"linkedin-posts/{slug}/{path.name}"
    response = requests.put(
        f"{url}/storage/v1/object/linkedin-assets/{object_path}",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "image/png",
            "x-upsert": "true",
        },
        data=path.read_bytes(),
        timeout=60,
    )
    response.raise_for_status()
    return f"{url}/storage/v1/object/public/linkedin-assets/{object_path}"


def save_draft(folder: Path, meta: dict[str, Any], post: str) -> None:
    config = _config()
    if not config:
        print("[supabase] not configured; dashboard record not synced")
        return
    slug = folder.name
    try:
        image_url = upload_image(folder / "card.png", slug)
    except Exception as exc:
        image_url = None
        print(f"[supabase] WARNING: image upload failed; automation continues: {exc}")
    quality = meta.get("quality_review") or {}
    row = {
        "slug": slug,
        "title": meta.get("title", slug),
        "source_url": meta.get("source_url"),
        "post_text": post,
        "quality_score": quality.get("score"),
        "quality_approved": quality.get("approved") is True,
        "quality_review": quality,
        "image_url": image_url,
        "status": "draft",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _request(
            "POST", "linkedin_posts",
            params={"on_conflict": "slug"},
            payload=row,
        )
        print(f"[supabase] synced draft {slug}")
    except Exception as exc:
        print(f"[supabase] WARNING: draft sync failed; automation continues: {exc}")


def mark_published(folder: Path, post_urn: str) -> None:
    if not _config():
        return
    try:
        _request(
            "PATCH", "linkedin_posts",
            params={"slug": f"eq.{folder.name}"},
            payload={
                "status": "published",
                "post_urn": post_urn,
                "published_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        print(f"[supabase] marked {folder.name} as published")
    except Exception as exc:
        print(f"[supabase] WARNING: publication sync failed; LinkedIn publication remains successful: {exc}")


def fetch_posts(limit: int = 500) -> list[dict[str, Any]]:
    result = _request(
        "GET", "linkedin_posts",
        params={
            "select": "*",
            "order": "updated_at.desc",
            "limit": str(limit),
        },
    )
    return result or []


def fetch_metrics(limit: int = 1000) -> list[dict[str, Any]]:
    result = _request(
        "GET", "linkedin_manual_metrics",
        params={"select": "*", "order": "recorded_at.desc", "limit": str(limit)},
    )
    return result or []


def save_manual_metrics(slug: str, values: dict[str, int], notes: str = "") -> None:
    _request(
        "POST", "linkedin_manual_metrics",
        payload={
            "post_slug": slug,
            "impressions": int(values.get("impressions", 0)),
            "members_reached": int(values.get("members_reached", 0)),
            "reactions": int(values.get("reactions", 0)),
            "comments": int(values.get("comments", 0)),
            "reposts": int(values.get("reposts", 0)),
            "source": "manual_linkedin_analytics_entry",
            "notes": notes,
        },
    )
