"""Generate artwork through the configured Hugging Face Gradio Space."""
import os
import shutil
import time
from pathlib import Path

import httpx
from gradio_client import Client


def generate_image(prompt: str, output_path: str) -> str:
    if not prompt or len(prompt.strip()) < 30:
        raise ValueError("Image prompt is empty or too short.")
    space = os.getenv("HF_IMAGE_SPACE", "").strip()
    if not space:
        raise RuntimeError("HF_IMAGE_SPACE is missing (example: username/space-name).")
    token = os.getenv("HF_TOKEN", "").strip() or None
    timeout_seconds = max(120, int(os.getenv("HF_IMAGE_TIMEOUT_SECONDS", "600")))
    retries = max(0, int(os.getenv("HF_IMAGE_RETRIES", "1")))

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    print(
        f"[image] Connecting to Hugging Face Space: {space} "
        f"(HTTP timeout: {timeout_seconds}s, retries: {retries})"
    )

    result = None
    for attempt in range(retries + 1):
        try:
            # Gradio uses httpx for Space metadata, queue submission and file
            # downloads. A long read timeout is important for cold ZeroGPU starts.
            client = Client(
                space,
                token=token,
                httpx_kwargs={"timeout": timeout_seconds},
                analytics_enabled=False,
            )
            result = client.predict(prompt)
            break
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt >= retries:
                raise
            delay = min(30 * (attempt + 1), 90)
            print(
                f"[image] Temporary Hugging Face network/timeout error "
                f"({type(exc).__name__}); retrying in {delay}s "
                f"({attempt + 1}/{retries})"
            )
            time.sleep(delay)

    # Gradio image outputs can be a path, a file-data dict, or a tuple/list.
    while isinstance(result, (list, tuple)) and result:
        result = result[0]
    if isinstance(result, dict):
        result = result.get("path") or result.get("name") or result.get("image")
    if not isinstance(result, str) or not Path(result).is_file():
        raise RuntimeError(f"Hugging Face returned an unexpected image result: {result!r}")
    shutil.copyfile(result, target)
    if target.stat().st_size < 1024:
        raise RuntimeError("Hugging Face returned an image file that is unexpectedly small.")
    print(f"[image] Hugging Face artwork saved: {target}")
    return str(target)
